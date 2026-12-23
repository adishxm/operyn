#!/usr/bin/env python3
"""P008 candidate lightweight scoped sandbox prototype (CPU-only, Windows-first).

NOTE: This spike provides application-level scoped directory enforcement,
process timeouts, and cleanup for benign/semi-trusted dev tools. It is NOT
a kernel-grade VM/hypervisor security boundary (tracked for P073-P082).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path


class SandboxPolicyError(PermissionError):
    """Raised when an operation attempts to escape the scoped sandbox root."""


@dataclass
class SandboxResult:
    exit_code: int
    stdout: str
    stderr: str
    elapsed_ms: float
    timed_out: bool
    cleaned_up: bool


class ScopedProcessSandbox:
    """Lightweight isolated workspace runner with CPU-only fallback."""

    def __init__(self, max_timeout_s: float = 30.0, max_output_bytes: int = 65536):
        self.max_timeout_s = max_timeout_s
        self.max_output_bytes = max_output_bytes
        self._root: Path | None = None
        self._active_proc: subprocess.Popen | None = None

    def __enter__(self) -> "ScopedProcessSandbox":
        self._root = Path(tempfile.mkdtemp(prefix="operyn_sbx_")).resolve()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.stop_and_cleanup()

    @property
    def root(self) -> Path:
        if self._root is None:
            raise RuntimeError("Sandbox not started")
        return self._root

    def resolve_scoped_path(self, rel_or_abs: str | Path) -> Path:
        raw = Path(rel_or_abs)
        candidate = (self.root / raw).resolve() if not raw.is_absolute() else raw.resolve()
        if not candidate.is_relative_to(self.root):
            raise SandboxPolicyError(f"Denied out-of-scope host path: {raw}")
        return candidate

    def write_scoped_file(self, rel_path: str, content: str) -> Path:
        target = self.resolve_scoped_path(rel_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def read_scoped_file(self, rel_or_abs: str | Path) -> str:
        target = self.resolve_scoped_path(rel_or_abs)
        return target.read_text(encoding="utf-8")

    def run(self, argv: list[str], timeout_s: float | None = None) -> SandboxResult:
        if not argv or not isinstance(argv, list):
            raise ValueError("argv must be a non-empty list")
        bound = min(timeout_s or self.max_timeout_s, self.max_timeout_s)
        safe_env = {
            k: v for k, v in os.environ.items()
            if k.upper() in {"PATH", "SYSTEMROOT", "TEMP", "TMP", "PATHEXT", "WINDIR"}
        }
        safe_env["OPERYN_SANDBOX_ROOT"] = str(self.root)
        safe_env["TMP"] = str(self.root)
        safe_env["TEMP"] = str(self.root)
        start = time.perf_counter()
        timed_out = False
        self._active_proc = subprocess.Popen(
            argv,
            cwd=str(self.root),
            env=safe_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
        )
        try:
            out_b, err_b = self._active_proc.communicate(timeout=bound)
            code = self._active_proc.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            self._active_proc.kill()
            out_b, err_b = self._active_proc.communicate(timeout=5)
            code = -9
        finally:
            self._active_proc = None
        elapsed = (time.perf_counter() - start) * 1000.0
        return SandboxResult(
            exit_code=code,
            stdout=out_b[: self.max_output_bytes].decode("utf-8", errors="replace"),
            stderr=err_b[: self.max_output_bytes].decode("utf-8", errors="replace"),
            elapsed_ms=round(elapsed, 2),
            timed_out=timed_out,
            cleaned_up=False,
        )

    def stop_and_cleanup(self) -> bool:
        if self._active_proc is not None and self._active_proc.poll() is None:
            self._active_proc.kill()
            self._active_proc.wait(timeout=5)
            self._active_proc = None
        if self._root is not None and self._root.exists():
            shutil.rmtree(self._root, ignore_errors=False)
            existed = self._root.exists()
            self._root = None
            return not existed
        return True


def check_live_admission(min_free_disk_gb: float = 5.0) -> dict:
    """Live disk preflight check (does not fabricate RAM/VM availability)."""
    total, _used, free = shutil.disk_usage(Path.cwd())
    free_gb = round(free / (1024 ** 3), 2)
    total_gb = round(total / (1024 ** 3), 2)
    return {
        "total_disk_gb": total_gb,
        "free_disk_gb": free_gb,
        "min_free_disk_gb": min_free_disk_gb,
        "disk_admitted": free_gb >= min_free_disk_gb,
        "wsl_available": shutil.which("wsl") is not None,
        "docker_available": shutil.which("docker") is not None,
    }


def main() -> int:
    with ScopedProcessSandbox(max_timeout_s=10.0) as sbx:
        sbx.write_scoped_file("hello.txt", "operyn-p008-ok\n")
        res = sbx.run([sys.executable, "-c", "print(open('hello.txt').read().strip())"])
        print(f"benign_exit={res.exit_code} elapsed_ms={res.elapsed_ms} out={res.stdout.strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

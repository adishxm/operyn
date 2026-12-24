"""P048 controlled terminal execution, build/test logs & SHA-256 artifact delivery."""
from __future__ import annotations
import hashlib, subprocess
from pathlib import Path

DISALLOWED_FIRST = {"rm", "del", "format", "shutdown", "curl", "wget"}

def run_controlled_command(argv: list[str], cwd: Path, timeout_s: int = 30) -> dict:
    if not argv or not isinstance(argv, list):
        raise ValueError("argv must be a non-empty list")
    head = Path(argv[0]).name.lower().removesuffix(".exe")
    if head in DISALLOWED_FIRST:
        raise PermissionError(f"Command blocked by runner policy: {argv[0]}")
    proc = subprocess.run(argv, cwd=Path(cwd).resolve(), capture_output=True, timeout=timeout_s, shell=False)
    return {
        "exit_code": proc.returncode,
        "stdout": proc.stdout.decode("utf-8", errors="replace"),
        "stderr": proc.stderr.decode("utf-8", errors="replace"),
        "stdout_sha256": hashlib.sha256(proc.stdout).hexdigest(),
        "stderr_sha256": hashlib.sha256(proc.stderr).hexdigest(),
    }

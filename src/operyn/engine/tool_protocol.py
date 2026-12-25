#!/usr/bin/env python3
"""Safe, ownership-enforced worker tool protocol inside an isolated worktree.

Tools exposed to model-driven workers:
  - list_files(subdir=".")
  - read_file(path)
  - search_text(pattern)
  - write_file(path, content)      [requires path in task's exclusive owned_files]
  - edit_file(path, target, replacement) [requires path in task's exclusive owned_files]
  - run_command(argv, timeout_s=30) [uses P048 controlled runner policy]

All paths are resolved strictly inside worktree_root (blocks ../, absolute escapes, .git/).
All outputs are secret-redacted before returning to any model.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from operyn.builder.runner import run_controlled_command
from operyn.engine.evidence import IGNORE_DIRS
from operyn.identity.win_vault import redact_secrets

TOOL_SCHEMAS_OPENAI: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files inside the worker's isolated workspace.",
            "parameters": {
                "type": "object",
                "properties": {"subdir": {"type": "string", "description": "Relative subdirectory (default '.')"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a text file inside the isolated workspace.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string", "description": "Relative file path"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_text",
            "description": "Search for a literal substring or regex inside project files.",
            "parameters": {
                "type": "object",
                "properties": {"pattern": {"type": "string"}},
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a file owned by this task inside the isolated workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Replace exact target text with replacement inside a file owned by this task.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "target": {"type": "string"},
                    "replacement": {"type": "string"},
                },
                "required": ["path", "target", "replacement"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Run a policy-checked command (e.g. ['python', '-m', 'unittest']) inside the isolated workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "argv": {"type": "array", "items": {"type": "string"}},
                    "timeout_s": {"type": "integer", "default": 30},
                },
                "required": ["argv"],
            },
        },
    },
]


def _normalize_rel(rel_path: str) -> str:
    clean = rel_path.replace("\\", "/").strip()
    while clean.startswith("./"):
        clean = clean[2:]
    return clean


class ScopedToolExecutor:
    """Executes model tool calls strictly confined to one worker's worktree & owned files."""

    def __init__(
        self,
        worktree_root: Path,
        owned_files: list[str],
        *,
        python_executable: str | None = None,
        known_secrets: list[str] | None = None,
        allow_create_in_owned_dirs: bool = False,
    ):
        self.root = Path(worktree_root).resolve()
        self.owned_files = {_normalize_rel(f) for f in owned_files if f and not f.startswith("__")}
        self.python_executable = python_executable
        self.known_secrets = list(known_secrets or [])
        self.allow_create_in_owned_dirs = allow_create_in_owned_dirs
        self.modified_files: set[str] = set()
        self.last_cmd_result: dict[str, Any] | None = None

    def _resolve_safe(self, rel_path: str) -> tuple[Path, str]:
        if not rel_path or "\x00" in rel_path:
            raise ValueError("Invalid file path.")
        norm = _normalize_rel(rel_path)
        if Path(norm).is_absolute() or norm.startswith("..") or ".." in Path(norm).parts:
            raise PermissionError(f"Path traversal blocked: {rel_path}")
        if norm.startswith(".git/") or norm == ".git":
            raise PermissionError("Access to .git metadata is forbidden.")
        target = (self.root / norm).resolve()
        if not target.is_relative_to(self.root):
            raise PermissionError(f"Path escapes workspace root: {rel_path}")
        return target, norm

    def _check_write_ownership(self, norm: str) -> None:
        if norm in self.owned_files:
            return
        if self.allow_create_in_owned_dirs:
            for owned in self.owned_files:
                if owned.endswith("/") and norm.startswith(owned):
                    return
        raise PermissionError(
            f"Exclusive ownership violation: worker does not own '{norm}'. Owned: {sorted(self.owned_files)}"
        )

    def _redact(self, text: str) -> str:
        return redact_secrets(text, self.known_secrets)

    def execute(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Dispatch one tool call safely and return a structured, secret-redacted dict."""
        try:
            if name == "list_files":
                sub = str(args.get("subdir", ".") or ".")
                base, _ = self._resolve_safe(sub) if sub not in {".", "./"} else (self.root, ".")
                if not base.exists():
                    return {"ok": False, "error": f"Directory not found: {sub}"}
                out: list[str] = []
                for p in sorted(base.rglob("*")):
                    if not p.is_file():
                        continue
                    rel_parts = p.relative_to(self.root).parts
                    if any(part in IGNORE_DIRS for part in rel_parts):
                        continue
                    out.append(p.relative_to(self.root).as_posix())
                    if len(out) >= 200:
                        break
                return {"ok": True, "files": out}

            if name == "read_file":
                target, norm = self._resolve_safe(str(args["path"]))
                if not target.is_file():
                    return {"ok": False, "error": f"File not found: {norm}"}
                txt = target.read_text(encoding="utf-8", errors="replace")
                return {"ok": True, "path": norm, "content": self._redact(txt[:16000])}

            if name == "search_text":
                pat = str(args["pattern"])
                try:
                    rx = re.compile(pat, re.IGNORECASE)
                except re.error:
                    rx = re.compile(re.escape(pat), re.IGNORECASE)
                hits: list[dict[str, Any]] = []
                for p in sorted(self.root.rglob("*")):
                    if not p.is_file():
                        continue
                    if any(part in IGNORE_DIRS for part in p.relative_to(self.root).parts):
                        continue
                    if p.stat().st_size > 128_000:
                        continue
                    try:
                        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
                    except OSError:
                        continue
                    for idx, line in enumerate(lines, 1):
                        if rx.search(line):
                            hits.append({
                                "path": p.relative_to(self.root).as_posix(),
                                "line": idx,
                                "text": self._redact(line[:200]),
                            })
                            if len(hits) >= 40:
                                return {"ok": True, "matches": hits}
                return {"ok": True, "matches": hits}

            if name == "write_file":
                target, norm = self._resolve_safe(str(args["path"]))
                self._check_write_ownership(norm)
                content = str(args["content"])
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
                self.modified_files.add(norm)
                return {
                    "ok": True,
                    "path": norm,
                    "bytes": len(content.encode("utf-8")),
                    "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest()[:16],
                }

            if name == "edit_file":
                target, norm = self._resolve_safe(str(args["path"]))
                self._check_write_ownership(norm)
                if not target.is_file():
                    return {"ok": False, "error": f"File not found: {norm}"}
                old_text = target.read_text(encoding="utf-8")
                needle = str(args["target"])
                if needle not in old_text:
                    return {"ok": False, "error": f"Target snippet not found in {norm}"}
                new_text = old_text.replace(needle, str(args["replacement"]), 1)
                target.write_text(new_text, encoding="utf-8")
                self.modified_files.add(norm)
                return {
                    "ok": True,
                    "path": norm,
                    "sha256": hashlib.sha256(new_text.encode("utf-8")).hexdigest()[:16],
                }

            if name == "run_command":
                argv = [str(x) for x in list(args.get("argv", []))]
                if not argv:
                    return {"ok": False, "error": "argv must be non-empty"}
                if argv[0] in {"python", "python3"} and self.python_executable:
                    argv[0] = self.python_executable
                timeout_s = max(1, min(120, int(args.get("timeout_s", 30))))
                res = run_controlled_command(argv, cwd=self.root, timeout_s=timeout_s)
                res["stdout"] = self._redact(res["stdout"])
                res["stderr"] = self._redact(res["stderr"])
                res["argv"] = argv
                self.last_cmd_result = res
                return {
                    "ok": res["exit_code"] == 0,
                    "exit_code": res["exit_code"],
                    "stdout": res["stdout"][-3000:],
                    "stderr": res["stderr"][-3000:],
                    "stdout_sha256": res["stdout_sha256"],
                    "stderr_sha256": res["stderr_sha256"],
                }

            return {"ok": False, "error": f"Unknown tool: {name!r}"}
        except PermissionError as exc:
            return {"ok": False, "error": f"PERMISSION_DENIED: {exc}"}
        except Exception as exc:
            return {"ok": False, "error": self._redact(f"{type(exc).__name__}: {exc}")}

#!/usr/bin/env python3
"""P016 scoped project explorer, safe file viewer, bounded build logs, and artifact panel."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

SECRET_RE = re.compile(r"(?i)(?:^|/)(?:\.env(?:\..*)?|credentials(?:\..*)?|secrets?(?:\..*)?|.*\.(?:pem|key|pfx|p12|jks|keystore|kdbx))$")


class ExplorerSecurityError(PermissionError):
    """Raised when explorer attempts out-of-root or secret file access."""


class ProjectExplorer:
    def __init__(self, root: Path, max_view_bytes: int = 131072):
        self.root = Path(root).resolve()
        self.max_view_bytes = max_view_bytes
        self.logs: list[str] = []

    def _safe_resolve(self, rel_path: str) -> Path:
        p = (self.root / rel_path).resolve()
        if not p.is_relative_to(self.root):
            raise ExplorerSecurityError(f"Path escapes workspace root: {rel_path}")
        rel = p.relative_to(self.root).as_posix()
        if SECRET_RE.search(rel):
            raise ExplorerSecurityError(f"Secret file blocked from viewer: {rel}")
        return p

    def list_files(self) -> list[str]:
        out = []
        for p in sorted(self.root.rglob("*")):
            if p.is_file():
                rel = p.relative_to(self.root).as_posix()
                if not SECRET_RE.search(rel):
                    out.append(rel)
        return out

    def read_file_safe(self, rel_path: str) -> str:
        p = self._safe_resolve(rel_path)
        data = p.read_bytes()[: self.max_view_bytes]
        return data.decode("utf-8", errors="replace")

    def artifact_record(self, rel_path: str) -> dict:
        p = self._safe_resolve(rel_path)
        data = p.read_bytes()
        return {"path": p.relative_to(self.root).as_posix(), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}

    def append_log(self, line: str, max_lines: int = 200) -> None:
        self.logs.append(line)
        if len(self.logs) > max_lines:
            self.logs = self.logs[-max_lines:]

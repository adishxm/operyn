#!/usr/bin/env python3
"""P021 per-user workspace root & data isolation enforcement."""
from __future__ import annotations

from pathlib import Path


class IsolationError(PermissionError):
    """Raised when a user attempts cross-tenant or out-of-root access."""


class UserWorkspaceManager:
    def __init__(self, base_dir: Path):
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def user_root(self, user_id: str) -> Path:
        if not user_id or not user_id.replace("-", "").replace("_", "").isalnum():
            raise ValueError(f"Invalid user_id: {user_id!r}")
        root = (self.base_dir / user_id).resolve()
        if not root.is_relative_to(self.base_dir):
            raise IsolationError("User root escapes base dir")
        root.mkdir(parents=True, exist_ok=True)
        return root

    def resolve_user_file(self, user_id: str, rel_path: str) -> Path:
        root = self.user_root(user_id)
        target = (root / rel_path).resolve()
        if not target.is_relative_to(root):
            raise IsolationError(f"Cross-tenant or out-of-root access denied for {user_id!r}: {rel_path}")
        return target

    def write(self, user_id: str, rel_path: str, content: str) -> Path:
        p = self.resolve_user_file(user_id, rel_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8", newline="\n")
        return p

    def read(self, user_id: str, rel_path: str) -> str:
        return self.resolve_user_file(user_id, rel_path).read_text(encoding="utf-8")

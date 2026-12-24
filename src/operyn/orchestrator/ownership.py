"""P056 scoped worker context & exclusive file/branch ownership."""
from __future__ import annotations

class OwnershipConflictError(RuntimeError):
    """Raised when two workers claim overlapping files or branches."""

class OwnershipRegistry:
    def __init__(self) -> None:
        self.file_owner: dict[str, str] = {}
        self.branch_owner: dict[str, str] = {}
    def claim(self, worker: str, branch: str, files: list[str]) -> None:
        if branch in {"main", "master"}:
            raise OwnershipConflictError(f"Direct write to protected branch {branch!r} denied")
        if branch in self.branch_owner and self.branch_owner[branch] != worker:
            raise OwnershipConflictError(f"Branch {branch!r} already owned by {self.branch_owner[branch]}")
        for f in files:
            if f in self.file_owner and self.file_owner[f] != worker:
                raise OwnershipConflictError(f"File {f!r} already owned by {self.file_owner[f]}")
        self.branch_owner[branch] = worker
        for f in files:
            self.file_owner[f] = worker
    def release_worker(self, worker: str) -> None:
        self.file_owner = {k: v for k, v in self.file_owner.items() if v != worker}
        self.branch_owner = {k: v for k, v in self.branch_owner.items() if v != worker}

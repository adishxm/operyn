"""P075 workspace provisioning with isolated directories & process runner (non-VM caveat documented)."""
from __future__ import annotations
import shutil, tempfile
from pathlib import Path
from dataclasses import dataclass, field

@dataclass
class WorkspaceManager:
    kernel_vm_isolated: bool = False
    workspaces: dict[str, Path] = field(default_factory=dict)
    def create(self, ws_id: str) -> Path:
        if ws_id in self.workspaces: raise ValueError(f"Duplicate workspace {ws_id}")
        p = Path(tempfile.mkdtemp(prefix=f"operyn_ws_{ws_id}_")).resolve()
        self.workspaces[ws_id] = p
        return p
    def destroy(self, ws_id: str) -> None:
        p = self.workspaces.pop(ws_id, None)
        if p and p.exists(): shutil.rmtree(p)
    def resolve(self, ws_id: str, rel: str) -> Path:
        root = self.workspaces[ws_id]
        target = (root / rel).resolve()
        if not target.is_relative_to(root):
            raise PermissionError(f"Workspace escape denied: {rel}")
        return target

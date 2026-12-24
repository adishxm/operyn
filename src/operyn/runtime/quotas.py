"""P077 per-workspace CPU/RAM/disk/runtime quota enforcement."""
from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True)
class WorkspaceQuota:
    max_cpu_cores: int = 2
    max_ram_mib: int = 512
    max_disk_mib: int = 256
    max_runtime_s: int = 120

    def enforce(self, cpu: int, ram_mib: int, disk_mib: int, runtime_s: int) -> None:
        if cpu > self.max_cpu_cores or ram_mib > self.max_ram_mib or disk_mib > self.max_disk_mib or runtime_s > self.max_runtime_s:
            raise PermissionError("Workspace resource quota exceeded")

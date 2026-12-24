"""P078 adaptive workspace count, concurrency & owner resource reservation."""
from __future__ import annotations

def compute_max_workspaces(avail_ram_mib: float, free_disk_gb: float, per_ws_ram_mib: float = 512.0,
                           per_ws_disk_gb: float = 1.0, owner_ram_reserve_mib: float = 2048.0,
                           owner_disk_reserve_gb: float = 15.0) -> int:
    usable_ram = max(0.0, avail_ram_mib - owner_ram_reserve_mib)
    usable_disk = max(0.0, free_disk_gb - owner_disk_reserve_gb)
    return int(min(usable_ram // per_ws_ram_mib, usable_disk // per_ws_disk_gb))

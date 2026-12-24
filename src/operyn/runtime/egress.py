"""P076 network egress, tool permissions & host filesystem protection policy."""
from __future__ import annotations

def check_egress(host: str, allowlist: set[str], offline_mode: bool = True) -> bool:
    if offline_mode:
        raise PermissionError(f"Egress denied in offline mode: {host}")
    if host not in allowlist:
        raise PermissionError(f"Host {host!r} not in egress allowlist")
    return True

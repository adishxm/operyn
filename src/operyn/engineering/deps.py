"""P064 dependency claim verification & controlled package installation policy."""
from __future__ import annotations

def verify_dependency_allowlist(requested: list[str], allowlist: set[str]) -> dict:
    approved = [d for d in requested if d in allowlist]
    blocked = [d for d in requested if d not in allowlist]
    if blocked:
        raise PermissionError(f"Unapproved package(s) blocked pending review: {sorted(blocked)}")
    return {"approved": approved, "blocked": []}

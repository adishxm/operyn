"""P089 general task planning & multi-step tool execution."""
from __future__ import annotations
def run_steps(steps: list[dict]) -> list[dict]:
    out = []
    for s in steps:
        if not s.get("tool") or not s.get("approved", False):
            raise PermissionError(f"Unapproved or invalid step: {s.get('id')}")
        out.append({"id": s["id"], "tool": s["tool"], "status": "DONE"})
    return out

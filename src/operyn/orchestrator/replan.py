"""P058 mid-task spec change impact analysis & replanning."""
from __future__ import annotations

def impacted_tasks(tasks: list[dict], changed_task_id: str) -> list[str]:
    dependents: dict[str, set[str]] = {}
    for t in tasks:
        for d in t.get("deps", []):
            dependents.setdefault(d, set()).add(t["id"])
    seen = {changed_task_id}
    stack = [changed_task_id]
    while stack:
        cur = stack.pop()
        for nxt in dependents.get(cur, set()):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return sorted(seen)

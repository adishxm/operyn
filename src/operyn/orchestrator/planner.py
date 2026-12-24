"""P051 Master Planner & dependency-aware DAG task decomposition."""
from __future__ import annotations

def topological_waves(tasks: list[dict]) -> list[list[str]]:
    by_id = {t["id"]: set(t.get("deps", [])) for t in tasks}
    for tid, deps in by_id.items():
        unknown = deps - set(by_id)
        if unknown:
            raise ValueError(f"Task {tid} has unknown dependencies: {sorted(unknown)}")
    remaining = dict(by_id)
    done: set[str] = set()
    waves: list[list[str]] = []
    while remaining:
        ready = sorted(tid for tid, deps in remaining.items() if deps <= done)
        if not ready:
            raise ValueError(f"Dependency cycle detected among: {sorted(remaining)}")
        waves.append(ready)
        for tid in ready:
            done.add(tid)
            del remaining[tid]
    return waves

"""P055 adaptive model-to-task assignment & parallel worker scheduling."""
from __future__ import annotations

def schedule_parallel_wave(tasks: list[dict], workers: list[dict]) -> list[dict]:
    if not workers: raise ValueError("No workers available")
    assignments = []
    for idx, t in enumerate(tasks):
        need = t.get("capability", "general")
        eligible = [w for w in workers if need in w.get("capabilities", ["general"])]
        if not eligible:
            raise RuntimeError(f"No worker supports capability {need!r} for {t['id']}")
        chosen = eligible[idx % len(eligible)]
        assignments.append({"task_id": t["id"], "worker_id": chosen["id"], "model": chosen.get("model", "default")})
    return assignments

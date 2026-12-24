"""P059 worker failure, reassignment, bounded retry & checkpoint recovery."""
from __future__ import annotations

def reassign_failed_task(task: dict, available_workers: list[str], max_retries: int = 3) -> dict:
    retries = int(task.get("retries", 0))
    if retries >= max_retries:
        return {**task, "status": "BLOCKED_RETRY_CEILING", "worker": None}
    failed = set(task.get("failed_workers", []))
    if task.get("worker"):
        failed.add(task["worker"])
    candidates = [w for w in available_workers if w not in failed]
    if not candidates:
        return {**task, "status": "PAUSED_NO_WORKER", "failed_workers": sorted(failed)}
    return {
        **task,
        "status": "REASSIGNED",
        "worker": candidates[0],
        "retries": retries + 1,
        "failed_workers": sorted(failed),
        "resume_checkpoint": task.get("last_checkpoint"),
    }

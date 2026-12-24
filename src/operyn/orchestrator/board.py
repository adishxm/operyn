"""P057 shared progress board, heartbeats & blocker management."""
from __future__ import annotations

class ProgressBoard:
    def __init__(self) -> None:
        self.tasks: dict[str, dict] = {}
    def update(self, task_id: str, worker: str, state: str, ts: float, blocker: str | None = None) -> None:
        self.tasks[task_id] = {"worker": worker, "state": state, "heartbeat_ts": ts, "blocker": blocker}
    def stale_tasks(self, now_ts: float, timeout_s: float = 60.0) -> list[str]:
        return sorted(tid for tid, t in self.tasks.items() if t["state"] == "RUNNING" and (now_ts - t["heartbeat_ts"]) > timeout_s)
    def blocked_tasks(self) -> list[str]:
        return sorted(tid for tid, t in self.tasks.items() if t["state"] == "BLOCKED")

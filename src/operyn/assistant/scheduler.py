"""P092 scheduled tasks, reminders & cancellation."""
from __future__ import annotations
from dataclasses import dataclass, field
@dataclass
class TaskScheduler:
    jobs: dict[str, dict] = field(default_factory=dict)
    def schedule(self, job_id: str, run_at_ts: float, label: str) -> None:
        self.jobs[job_id] = {"run_at": run_at_ts, "label": label, "status": "SCHEDULED"}
    def due(self, now_ts: float) -> list[str]:
        return sorted(k for k, v in self.jobs.items() if v["status"] == "SCHEDULED" and v["run_at"] <= now_ts)
    def cancel(self, job_id: str) -> None:
        if job_id in self.jobs: self.jobs[job_id]["status"] = "CANCELLED"

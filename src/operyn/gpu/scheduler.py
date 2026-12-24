"""P086 GPU scheduling, contention limits & CPU-only fallback."""
from __future__ import annotations

class GpuSlotScheduler:
    def __init__(self, max_slots: int = 1):
        self.max_slots = max_slots
        self.active: set[str] = set()
    def acquire(self, job_id: str) -> str:
        if len(self.active) < self.max_slots:
            self.active.add(job_id)
            return "GPU"
        return "CPU_ONLY_FALLBACK"
    def release(self, job_id: str) -> None:
        self.active.discard(job_id)

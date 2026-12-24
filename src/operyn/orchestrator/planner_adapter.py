"""P053 replaceable planner integration (local + external Manus-like fixture interface)."""
from __future__ import annotations
from typing import Protocol

class PlannerProvider(Protocol):
    name: str
    def decompose(self, goal: str) -> list[dict]: ...

class LocalDeterministicPlanner:
    name = "local_deterministic"
    def decompose(self, goal: str) -> list[dict]:
        if not goal.strip(): raise ValueError("Empty goal")
        return [
            {"id": "T1", "title": f"Design {goal}", "deps": []},
            {"id": "T2", "title": f"Implement {goal}", "deps": ["T1"]},
            {"id": "T3", "title": f"Verify {goal}", "deps": ["T2"]},
        ]

def run_planner(provider: PlannerProvider, goal: str) -> dict:
    tasks = provider.decompose(goal)
    return {"provider": provider.name, "tasks": tasks, "schema_version": 1}

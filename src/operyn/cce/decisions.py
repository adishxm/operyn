#!/usr/bin/env python3
"""P030 decision ledger and explicit user preference memory."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DecisionLedger:
    decisions: list[dict] = field(default_factory=list)
    preferences: dict[str, dict] = field(default_factory=dict)

    def record_decision(self, decision_id: str, statement: str, rationale: str, source: str, supersedes: str | None = None) -> dict:
        if any(d["decision_id"] == decision_id for d in self.decisions):
            raise ValueError(f"Duplicate decision_id: {decision_id}")
        rec = {
            "decision_id": decision_id,
            "statement": statement,
            "rationale": rationale,
            "source": source,
            "supersedes": supersedes,
            "active": True,
        }
        if supersedes:
            for d in self.decisions:
                if d["decision_id"] == supersedes:
                    d["active"] = False
        self.decisions.append(rec)
        return rec

    def active_decisions(self) -> list[dict]:
        return [dict(d) for d in self.decisions if d["active"]]

    def set_preference(self, key: str, value: str, explicit_user_source: bool = True) -> dict:
        if not explicit_user_source:
            raise PermissionError("Preferences require explicit user source")
        rec = {"key": key, "value": value, "source": "explicit_user"}
        self.preferences[key] = rec
        return rec

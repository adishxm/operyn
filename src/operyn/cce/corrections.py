#!/usr/bin/env python3
"""P035 memory conflict, staleness detection, and explicit user corrections."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class MemoryFactStore:
    facts: dict[str, dict] = field(default_factory=dict)
    history: list[dict] = field(default_factory=list)

    def put(self, key: str, value: str, version: int, source: str = "model_inference") -> dict:
        prev = self.facts.get(key)
        if prev is not None and version < prev["version"]:
            raise ValueError(f"Stale write rejected for {key!r}: v{version} < v{prev['version']}")
        conflict = prev is not None and prev["value"] != value and source != "explicit_user_correction"
        rec = {
            "key": key,
            "value": value,
            "version": version,
            "source": source,
            "stale": False,
            "conflict_with": prev["value"] if conflict else None,
        }
        if prev is not None:
            self.history.append(dict(prev))
        self.facts[key] = rec
        return rec

    def correct_by_user(self, key: str, corrected_value: str) -> dict:
        prev = self.facts.get(key)
        new_ver = (prev["version"] + 1) if prev else 1
        return self.put(key, corrected_value, new_ver, source="explicit_user_correction")

    def mark_stale(self, key: str) -> None:
        if key in self.facts:
            self.facts[key]["stale"] = True

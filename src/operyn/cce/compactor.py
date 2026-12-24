#!/usr/bin/env python3
"""P034 context compaction with provenance and critical-fact retention."""
from __future__ import annotations


def compact_history(records: list[dict], max_recent: int = 3) -> dict:
    """Preserve all critical decisions/constraints verbatim + latest max_recent entries."""
    critical = []
    regular = []
    for r in records:
        if r.get("critical") is True:
            critical.append({
                "id": r["id"],
                "content": r["content"],
                "provenance": r.get("provenance", "canonical"),
                "retained": "CRITICAL_VERBATIM",
            })
        else:
            regular.append(r)
    dropped_regular = regular[:-max_recent] if max_recent > 0 else regular
    kept_recent = regular[-max_recent:] if max_recent > 0 else []
    summary = (
        f"Compacted {len(dropped_regular)} older non-critical message(s); "
        f"preserved {len(critical)} critical fact(s) verbatim."
    )
    return {
        "critical_facts": critical,
        "recent": kept_recent,
        "summary": summary,
        "compacted_count": len(dropped_regular),
        "dropped_provenance": [r.get("id") for r in dropped_regular],
    }

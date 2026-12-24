"""P069 Finalizer integration branch & conflict detection."""
from __future__ import annotations

def detect_merge_conflicts(worker_diffs: dict[str, set[str]]) -> list[dict]:
    owners: dict[str, list[str]] = {}
    for worker, files in worker_diffs.items():
        for f in files:
            owners.setdefault(f, []).append(worker)
    return [{"file": f, "workers": sorted(ws)} for f, ws in sorted(owners.items()) if len(ws) > 1]

def integrate_disjoint(worker_diffs: dict[str, set[str]]) -> dict:
    conflicts = detect_merge_conflicts(worker_diffs)
    if conflicts:
        return {"status": "CONFLICT_BLOCKED", "conflicts": conflicts, "merged_files": []}
    merged = sorted({f for fs in worker_diffs.values() for f in fs})
    return {"status": "INTEGRATED", "conflicts": [], "merged_files": merged}

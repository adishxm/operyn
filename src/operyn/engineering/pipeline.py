"""P070 pipeline, interface & full-system verification aggregator."""
from __future__ import annotations

def evaluate_pipeline_gate(results: list[dict]) -> dict:
    if not results:
        raise ValueError("Empty pipeline results cannot pass")
    failed = [r["id"] for r in results if r.get("exit_code") != 0 or r.get("skipped", 0) > 0]
    return {"status": "PASS" if not failed else "FAIL", "failed_or_skipped": failed, "total": len(results)}

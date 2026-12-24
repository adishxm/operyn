"""P071 protected main, release approvals, rollback & provenance guard."""
from __future__ import annotations

def authorize_main_merge(tests_passed: bool, review_approved: bool, owner_authorized: bool, rollback_plan: str) -> dict:
    missing = []
    if not tests_passed: missing.append("tests_passed")
    if not review_approved: missing.append("review_approved")
    if not owner_authorized: missing.append("owner_authorized")
    if not rollback_plan or len(rollback_plan.strip()) < 10: missing.append("rollback_plan")
    if missing:
        raise PermissionError(f"Protected main merge denied; missing: {missing}")
    return {"status": "MERGE_AUTHORIZED", "rollback_plan": rollback_plan}

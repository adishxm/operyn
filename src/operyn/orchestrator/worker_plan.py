"""P052 structured worker planning files with acceptance & interface contracts."""
from __future__ import annotations

def build_worker_plan(task_id: str, owner: str, owned_files: list[str], acceptance: list[str], contract_ref: str) -> dict:
    if not task_id or not owner or not owned_files or not acceptance or not contract_ref:
        raise ValueError("Worker plan requires task_id, owner, owned_files, acceptance, and contract_ref")
    return {
        "schema_version": 1,
        "task_id": task_id,
        "owner": owner,
        "owned_files": sorted(set(owned_files)),
        "acceptance": list(acceptance),
        "contract_ref": contract_ref,
        "direct_main_write_allowed": False,
    }

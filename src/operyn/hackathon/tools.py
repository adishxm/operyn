"""P135-P138 critical path radar, judge rubric mapping, adversarial Q&A & demo bundle."""
from __future__ import annotations
import hashlib, json

def compute_critical_path(tasks: list[dict]) -> dict:
    by_id = {t["id"]: t for t in tasks}
    memo: dict[str, tuple[float, list[str]]] = {}
    def dfs(tid: str) -> tuple[float, list[str]]:
        if tid in memo: return memo[tid]
        t = by_id[tid]; dur = float(t.get("hours", 1.0)); deps = t.get("deps", [])
        if not deps:
            memo[tid] = (dur, [tid]); return memo[tid]
        best = max((dfs(d) for d in deps), key=lambda x: x[0])
        memo[tid] = (best[0] + dur, best[1] + [tid]); return memo[tid]
    best_all = max((dfs(tid) for tid in by_id), key=lambda x: x[0])
    return {"total_hours": best_all[0], "critical_path": best_all[1]}

def verify_rubric_coverage(rubric_items: list[str], evidence_map: dict[str, str]) -> dict:
    missing = [r for r in rubric_items if not evidence_map.get(r)]
    return {"complete": len(missing) == 0, "missing": missing, "mapped": len(rubric_items) - len(missing)}

def build_demo_bundle(artifacts: dict[str, str]) -> dict:
    if not artifacts: raise ValueError("Demo bundle cannot be empty")
    canonical = json.dumps(artifacts, sort_keys=True, separators=(",", ":"))
    return {"artifact_count": len(artifacts), "bundle_sha256": hashlib.sha256(canonical.encode()).hexdigest()}

def adversarial_qa_check(question: str, evidence_refs: list[str]) -> dict:
    if not evidence_refs:
        return {"answered": False, "reason": "NO_EVIDENCE_REF_HONEST_GAP"}
    return {"answered": True, "question": question, "evidence_refs": list(evidence_refs)}

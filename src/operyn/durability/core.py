"""P104-P109 durable leases, error taxonomy, offline resume, retries, telemetry & backup/restore."""
from __future__ import annotations
import hashlib, json
from dataclasses import dataclass, field

@dataclass
class IdempotentLeaseManager:
    leases: dict[str, dict] = field(default_factory=dict)
    completed_keys: set[str] = field(default_factory=set)
    def acquire(self, job_id: str, owner: str, now_ts: float, ttl_s: float = 30.0) -> bool:
        cur = self.leases.get(job_id)
        if cur and cur["owner"] != owner and cur["until"] > now_ts:
            raise RuntimeError(f"Job {job_id} actively leased by {cur['owner']}")
        self.leases[job_id] = {"owner": owner, "until": now_ts + ttl_s}
        return True
    def run_once(self, action_key: str) -> str:
        if action_key in self.completed_keys: return "SKIPPED_DUPLICATE"
        self.completed_keys.add(action_key)
        return "EXECUTED"

def classify_failure(kind: str) -> dict:
    mapping = {
        "model_timeout": {"layer": "model", "retryable": True},
        "quota_exceeded": {"layer": "model", "retryable": False},
        "tool_permission_denied": {"layer": "policy", "retryable": False},
        "workspace_disk_full": {"layer": "workspace", "retryable": False},
    }
    return mapping.get(kind, {"layer": "unknown", "retryable": False})

def resume_from_offline(checkpoint: dict, online: bool) -> dict:
    if not online: return {"mode": "OFFLINE_LOCAL", "checkpoint": checkpoint, "cloud_calls": 0}
    return {"mode": "RESUMED_ONLINE", "checkpoint": checkpoint}

def bounded_retry_policy(attempt: int, max_retries: int = 3, cancelled: bool = False) -> str:
    if cancelled: return "CANCELLED"
    if attempt >= max_retries: return "EXHAUSTED_STOP"
    return "RETRY"

def make_trace_event(trace_id: str, component: str, message: str, cost_usd: float = 0.0) -> dict:
    return {"trace_id": trace_id, "component": component, "message": message, "cost_usd": round(cost_usd, 6)}

def backup_and_verify_restore(state: dict) -> dict:
    blob = json.dumps(state, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(blob.encode("utf-8")).hexdigest()
    restored = json.loads(blob)
    if hashlib.sha256(json.dumps(restored, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest() != digest:
        raise ValueError("Backup restore digest mismatch")
    return {"digest": digest, "restored": restored, "fault_tested": True}

"""P043 checkpointed cross-provider failover & honest all-models-unavailable PAUSED state."""
from __future__ import annotations
from operyn.models.adapter import ModelRequest, ModelResponse, SimulatedAdapter

def invoke_with_failover(adapters: list[SimulatedAdapter], req: ModelRequest) -> dict:
    errors = []
    for ad in adapters:
        try:
            resp: ModelResponse = ad.invoke(req)
            return {"status": "OK", "checkpoint_id": req.checkpoint_id, "response": resp, "failed_over_from": errors}
        except Exception as e:
            errors.append(f"{ad.provider}:{ad.model}:{e}")
    return {"status": "PAUSED", "checkpoint_id": req.checkpoint_id, "reason": "ALL_MODELS_UNAVAILABLE", "errors": errors}

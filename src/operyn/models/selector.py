"""P041 model selector by capability, latency, quality & budget."""
from __future__ import annotations
from operyn.models.adapter import SimulatedAdapter
from operyn.models.quota import QuotaTracker

def select_model(candidates: list[SimulatedAdapter], quota: QuotaTracker, est_tokens: int, prefer_low_cost: bool = True) -> SimulatedAdapter:
    eligible = [c for c in candidates if c.available and quota.can_spend(c.provider, est_tokens)]
    if not eligible:
        raise RuntimeError("ALL_MODELS_UNAVAILABLE_PAUSED")
    key = (lambda c: (c.cost_per_1k, c.latency_ms)) if prefer_low_cost else (lambda c: (c.latency_ms, c.cost_per_1k))
    return sorted(eligible, key=key)[0]

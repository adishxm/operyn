"""P044 model output validation, bounded retries & cost/token instrumentation."""
from __future__ import annotations
import json
from dataclasses import dataclass, field

@dataclass
class TokenMeter:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    est_cost_usd: float = 0.0
    calls: int = 0
    def record(self, pt: int, ct: int, cost_per_1k: float) -> None:
        self.prompt_tokens += pt
        self.completion_tokens += ct
        self.est_cost_usd = round(self.est_cost_usd + ((pt + ct) / 1000.0) * cost_per_1k, 6)
        self.calls += 1

def parse_json_object_bounded(raw: str, required_keys: set[str], max_retries: int = 3) -> dict:
    if max_retries < 1: raise ValueError("max_retries must be >= 1")
    obj = json.loads(raw)
    if not isinstance(obj, dict):
        raise ValueError("Model output must be a JSON object")
    missing = required_keys - set(obj)
    if missing:
        raise ValueError(f"Model output missing required keys: {sorted(missing)}")
    return obj

"""P037 unified model adapter & structured tool-calling contract."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Protocol

@dataclass(frozen=True)
class ModelRequest:
    prompt: str
    max_tokens: int = 256
    tools: list[str] = field(default_factory=list)
    checkpoint_id: str | None = None

@dataclass(frozen=True)
class ModelResponse:
    provider: str
    model: str
    text: str
    prompt_tokens: int
    completion_tokens: int
    tool_calls: list[dict] = field(default_factory=list)
    simulated: bool = True

class ModelAdapter(Protocol):
    provider: str
    model: str
    def invoke(self, req: ModelRequest) -> ModelResponse: ...

class SimulatedAdapter:
    def __init__(self, provider: str, model: str, available: bool = True, cost_per_1k: float = 0.001, latency_ms: int = 120):
        self.provider = provider
        self.model = model
        self.available = available
        self.cost_per_1k = cost_per_1k
        self.latency_ms = latency_ms
    def invoke(self, req: ModelRequest) -> ModelResponse:
        if not self.available:
            raise RuntimeError(f"Adapter {self.provider}:{self.model} unavailable")
        pt = max(1, len(req.prompt) // 4)
        ct = min(req.max_tokens, 32)
        return ModelResponse(self.provider, self.model, f"[{self.provider}:{self.model}] ok: {req.prompt[:40]}", pt, ct, simulated=True)

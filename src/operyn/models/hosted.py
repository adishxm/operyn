"""P038 hosted provider adapters (Nemotron & additional hosted stubs — NO live keys used)."""
from __future__ import annotations
from operyn.models.adapter import ModelRequest, ModelResponse, SimulatedAdapter

class HostedProviderAdapter(SimulatedAdapter):
    def __init__(self, provider: str, model: str, vault_ref: str, available: bool = True):
        if not vault_ref.startswith("vault://"):
            raise ValueError("Hosted providers require vault:// credential reference, never plaintext key")
        super().__init__(provider, model, available=available, cost_per_1k=0.002, latency_ms=250)
        self.vault_ref = vault_ref
        self.live_api_connected = False
    def invoke(self, req: ModelRequest) -> ModelResponse:
        return super().invoke(req)

def make_nemotron_fixture() -> HostedProviderAdapter:
    return HostedProviderAdapter("nvidia_nemotron", "nemotron-fixture", "vault://model_router/nemotron")

"""P040 API credential reference isolation & provider-aware quota accounting."""
from __future__ import annotations
from dataclasses import dataclass, field

@dataclass
class QuotaTracker:
    limits: dict[str, int] = field(default_factory=dict)
    used: dict[str, int] = field(default_factory=dict)
    def set_limit(self, provider: str, max_tokens: int) -> None:
        if max_tokens < 0: raise ValueError("max_tokens must be >= 0")
        self.limits[provider] = max_tokens
    def can_spend(self, provider: str, tokens: int) -> bool:
        lim = self.limits.get(provider)
        return True if lim is None else (self.used.get(provider, 0) + tokens <= lim)
    def charge(self, provider: str, tokens: int) -> int:
        if not self.can_spend(provider, tokens):
            raise RuntimeError(f"Quota exceeded for {provider} (no quota evasion allowed)")
        self.used[provider] = self.used.get(provider, 0) + tokens
        return self.used[provider]
    def verify_ref_only(self, cred: str) -> None:
        if not cred.startswith("vault://"):
            raise PermissionError("Plaintext API credentials forbidden; use vault:// ref")

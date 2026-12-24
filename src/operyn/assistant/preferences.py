"""P093 personal preferences & explicit user memory controls."""
from __future__ import annotations
from dataclasses import dataclass, field
@dataclass
class PreferenceStore:
    prefs: dict[str, str] = field(default_factory=dict)
    def set(self, k: str, v: str, user_initiated: bool = True) -> None:
        if not user_initiated: raise PermissionError("Memory update requires explicit user intent")
        self.prefs[k] = v
    def forget(self, k: str) -> bool:
        return self.prefs.pop(k, None) is not None

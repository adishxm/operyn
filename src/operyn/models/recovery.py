"""P042 context/output limit recovery & bounded rate-limit backoff."""
from __future__ import annotations

def compute_backoff_ms(attempt: int, base_ms: int = 100, cap_ms: int = 2000) -> int:
    if attempt < 0: raise ValueError("attempt must be >= 0")
    return min(cap_ms, base_ms * (2 ** attempt))

def shrink_prompt_to_budget(prompt: str, max_chars: int) -> str:
    if max_chars <= 0: raise ValueError("max_chars must be positive")
    if len(prompt) <= max_chars:
        return prompt
    keep = max(1, max_chars - 24)
    return prompt[:keep] + "\n...[TRIMMED_FOR_LIMIT]"

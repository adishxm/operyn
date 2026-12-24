#!/usr/bin/env python3
"""P033 task-scoped context packing and conservative token budget estimation."""
from __future__ import annotations

import math
import re

SECRET_INLINE_RE = re.compile(r"(?i)(sk-[a-z0-9]{12,}|AIza[0-9A-Za-z\-_]{16,}|Bearer\s+\S+)")


def estimate_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / 4)) if text else 0


def pack_context(items: list[dict], max_tokens: int) -> dict:
    """Pack highest-priority scoped items while excluding secrets and respecting max_tokens."""
    if max_tokens <= 0:
        raise ValueError("max_tokens must be positive")
    ordered = sorted(items, key=lambda x: (-int(x.get("priority", 0)), str(x.get("id", ""))))
    packed, dropped = [], []
    used = 0
    for it in ordered:
        text = str(it.get("content", ""))
        if SECRET_INLINE_RE.search(text):
            dropped.append({"id": it.get("id"), "reason": "SECRET_FILTERED"})
            continue
        cost = estimate_tokens(text)
        if used + cost <= max_tokens:
            packed.append({"id": it.get("id"), "tokens": cost, "content": text, "provenance": it.get("provenance", "unknown")})
            used += cost
        else:
            dropped.append({"id": it.get("id"), "reason": "BUDGET_EXCEEDED"})
    return {"packed": packed, "dropped": dropped, "used_tokens": used, "max_tokens": max_tokens}

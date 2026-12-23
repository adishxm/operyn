#!/usr/bin/env python3
"""P010 provider-independent normalized tool-calling adapter spike (fixture/simulation only).

No live API keys or external network calls are used here; live hosted/local probes
require explicit authorized credentials/local runtime (e.g., Ollama).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

KEY_LEAK_RE = re.compile(r"(?i)(sk-[a-z0-9]{12,}|AIza[0-9A-Za-z\-_]{16,}|Bearer\s+\S+)")


class ToolCallError(ValueError):
    """Raised on malformed, unsupported, or unsafe tool-call payloads."""


@dataclass(frozen=True)
class NormalizedToolCall:
    provider: str
    call_id: str
    tool_name: str
    arguments: dict[str, Any]


HARMLESS_SCHEMA = {
    "echo_summary": {
        "required": {"text": str},
        "optional": {"max_len": int},
    }
}


def redact_secrets(text: str) -> str:
    return KEY_LEAK_RE.sub("[REDACTED]", text)


def normalize_tool_call(provider: str, payload: dict[str, Any], schema: dict = HARMLESS_SCHEMA) -> NormalizedToolCall:
    p = provider.lower()
    if p == "openai_compat":
        fn = payload.get("function", {})
        call_id = str(payload.get("id", ""))
        name = str(fn.get("name", ""))
        args = fn.get("arguments")
    elif p == "anthropic_compat":
        call_id = str(payload.get("id", ""))
        name = str(payload.get("name", ""))
        args = payload.get("input")
    elif p == "gemini_compat":
        call_id = str(payload.get("call_id", "gemini-call"))
        name = str(payload.get("name", ""))
        args = payload.get("args")
    elif p == "ollama_local":
        fn = payload.get("function", {})
        call_id = str(payload.get("id", "local-call"))
        name = str(fn.get("name", ""))
        args = fn.get("arguments")
    else:
        raise ToolCallError(f"Unsupported provider adapter: {provider}")

    if not name or name not in schema:
        raise ToolCallError(f"Unsupported or unknown tool: {name!r}")
    if not isinstance(args, dict):
        raise ToolCallError("Tool arguments must be a JSON object/dict")
    spec = schema[name]
    for req_k, req_t in spec["required"].items():
        if req_k not in args or not isinstance(args[req_k], req_t):
            raise ToolCallError(f"Missing or invalid required argument {req_k!r}")
    allowed = set(spec["required"]) | set(spec["optional"])
    extra = set(args) - allowed
    if extra:
        raise ToolCallError(f"Unexpected argument(s): {sorted(extra)}")
    for opt_k, opt_t in spec["optional"].items():
        if opt_k in args and not isinstance(args[opt_k], opt_t):
            raise ToolCallError(f"Invalid optional argument type for {opt_k!r}")
    return NormalizedToolCall(provider=p, call_id=call_id or "unnamed", tool_name=name, arguments=dict(args))

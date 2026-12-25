#!/usr/bin/env python3
"""Real provider profiles, strict endpoint validation, HTTP/SSE adapters, and multi-role routing.

Uses Python stdlib urllib only (zero extra dependencies).
Supports:
  - OpenAI (HTTPS, OpenAI-compatible chat/completions)
  - Anthropic (HTTPS, /v1/messages)
  - Gemini (HTTPS, /v1beta/models/{model}:generateContent, key in x-goog-api-key header)
  - NVIDIA NIM (HTTPS, OpenAI-compatible integrate.api.nvidia.com/v1)
  - Ollama (loopback HTTP allowed, /api/tags & /v1/chat/completions)
  - Custom OpenAI-compatible endpoint (HTTPS required remotely; loopback HTTP allowed)

Never hardcodes API keys, never logs secret values, never silently issues paid requests.
"""
from __future__ import annotations

import ipaddress
import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

from operyn.identity.win_vault import SecretVault, redact_secrets

ROLES: tuple[str, ...] = ("chat", "planner", "orchestrator", "worker", "finalizer")

PROVIDER_TEMPLATES: dict[str, dict[str, Any]] = {
    "openai": {
        "display_name": "OpenAI",
        "default_endpoint": "https://api.openai.com/v1",
        "auth_mode": "bearer",
        "models": ["gpt-4o-mini", "gpt-4o", "o3-mini", "gpt-4.1-mini"],
        "requires_key": True,
        "supports_streaming": True,
        "cost_per_1k_est": 0.0015,
    },
    "anthropic": {
        "display_name": "Anthropic",
        "default_endpoint": "https://api.anthropic.com",
        "auth_mode": "x-api-key",
        "models": ["claude-3-5-sonnet-20241022", "claude-3-5-haiku-20241022", "claude-sonnet-4-20250514"],
        "requires_key": True,
        "supports_streaming": True,
        "cost_per_1k_est": 0.003,
    },
    "gemini": {
        "display_name": "Google Gemini",
        "default_endpoint": "https://generativelanguage.googleapis.com",
        "auth_mode": "x-goog-api-key",
        "models": ["gemini-2.0-flash", "gemini-2.5-flash", "gemini-2.5-pro"],
        "requires_key": True,
        "supports_streaming": True,
        "cost_per_1k_est": 0.0005,
    },
    "nvidia": {
        "display_name": "NVIDIA NIM",
        "default_endpoint": "https://integrate.api.nvidia.com/v1",
        "auth_mode": "bearer",
        "models": ["nvidia/llama-3.1-nemotron-70b-instruct", "meta/llama-3.1-8b-instruct", "qwen/qwen2.5-coder-32b-instruct"],
        "requires_key": True,
        "supports_streaming": True,
        "cost_per_1k_est": 0.001,
    },
    "ollama": {
        "display_name": "Ollama (Local Loopback)",
        "default_endpoint": "http://127.0.0.1:11434/v1",
        "auth_mode": "none",
        "models": ["qwen2.5-coder:7b", "llama3.2:3b", "deepseek-r1:7b"],
        "requires_key": False,
        "supports_streaming": True,
        "cost_per_1k_est": 0.0,
    },
    "custom": {
        "display_name": "Custom OpenAI-Compatible",
        "default_endpoint": "https://",
        "auth_mode": "bearer",
        "models": [],
        "requires_key": True,
        "supports_streaming": True,
        "cost_per_1k_est": 0.002,
    },
}

_BLOCKED_METADATA_HOSTS = {
    "169.254.169.254",
    "metadata.google.internal",
    "metadata.azure.com",
}


def is_loopback_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if host in {"localhost", "127.0.0.1", "::1"}:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate_endpoint(endpoint: str) -> str:
    """Validate provider endpoint: HTTPS remotely, HTTP allowed ONLY for loopback local servers."""
    clean = (endpoint or "").strip().rstrip("/")
    if not clean:
        raise ValueError("Endpoint URL cannot be empty.")
    parsed = urllib.parse.urlparse(clean)
    if parsed.scheme not in {"https", "http"}:
        raise ValueError(f"Unsupported URL scheme {parsed.scheme!r}. Use https:// (or http:// for loopback only).")
    if not parsed.hostname:
        raise ValueError("Endpoint URL is missing a valid hostname.")
    if parsed.username or parsed.password:
        raise ValueError("Embedded credentials in endpoint URL are forbidden. Use secure vault storage.")
    host = parsed.hostname.lower()
    if host in _BLOCKED_METADATA_HOSTS:
        raise PermissionError(f"Blocked metadata/link-local endpoint: {host}")
    if parsed.scheme == "http" and not is_loopback_url(clean):
        raise ValueError("Insecure remote HTTP endpoints are blocked. Use https:// for non-local providers.")
    return clean


@dataclass
class ProviderProfile:
    profile_id: str
    name: str
    provider_type: str  # openai | anthropic | gemini | nvidia | ollama | custom
    endpoint: str
    model_id: str
    auth_mode: str = "bearer"  # bearer | x-api-key | x-goog-api-key | none
    credential_ref: str = ""   # opaque credman:// / dpapi:// / memvault:// ref ONLY
    enabled: bool = True
    timeout_s: int = 20
    rate_limit_rpm: int = 30
    max_tokens_per_call: int = 1024
    spending_cap_usd: float = 1.0
    allow_private_context: bool = False
    cost_per_1k_est: float = 0.001

    def validate(self) -> None:
        if self.provider_type not in PROVIDER_TEMPLATES:
            raise ValueError(f"Unknown provider_type: {self.provider_type!r}")
        self.endpoint = validate_endpoint(self.endpoint)
        if not self.name.strip():
            raise ValueError("Profile name cannot be empty.")
        if not self.model_id.strip():
            raise ValueError("Model ID cannot be empty.")
        if self.timeout_s < 1 or self.timeout_s > 180:
            raise ValueError("timeout_s must be between 1 and 180.")
        if self.rate_limit_rpm < 1 or self.rate_limit_rpm > 6000:
            raise ValueError("rate_limit_rpm must be between 1 and 6000.")
        if self.max_tokens_per_call < 16 or self.max_tokens_per_call > 32768:
            raise ValueError("max_tokens_per_call must be between 16 and 32768.")
        if self.spending_cap_usd < 0.0:
            raise ValueError("spending_cap_usd cannot be negative.")
        if self.credential_ref and not self.credential_ref.startswith(("credman://", "dpapi://", "memvault://")):
            raise ValueError("credential_ref must be an opaque vault reference, never a plaintext API key.")

    def is_local(self) -> bool:
        return is_loopback_url(self.endpoint)

    def to_safe_dict(self) -> dict[str, Any]:
        """Serialize ONLY non-secret metadata + opaque credential reference."""
        return asdict(self)


@dataclass
class LiveModelResult:
    ok: bool
    provider_id: str
    provider_type: str
    model_id: str
    text: str
    latency_ms: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    est_cost_usd: float = 0.0
    http_status: int | None = None
    error_kind: str | None = None   # INVALID_CREDENTIALS | RATE_LIMITED | TIMEOUT | MODEL_INCOMPATIBLE | OFFLINE_OR_UNREACHABLE | HTTP_ERROR
    error_detail: str = ""
    simulated: bool = False         # ALWAYS False for real HTTP responses
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


def _classify_http_error(code: int, body: str) -> str:
    low = body.lower()
    if code in {401, 403}:
        return "INVALID_CREDENTIALS"
    if code == 429:
        return "RATE_LIMITED"
    if code in {400, 404} and any(k in low for k in ("model", "not found", "unsupported", "invalid_model")):
        return "MODEL_INCOMPATIBLE"
    if code in {408, 504}:
        return "TIMEOUT"
    return "HTTP_ERROR"


def _build_request(profile: ProviderProfile, api_key: str | None, prompt: str, max_tokens: int, stream: bool = False) -> tuple[str, dict[str, str], dict[str, Any]]:
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream" if stream else "application/json"}
    if profile.provider_type == "anthropic":
        url = f"{profile.endpoint}/v1/messages"
        if api_key:
            headers["x-api-key"] = api_key
        headers["anthropic-version"] = "2023-06-01"
        payload = {
            "model": profile.model_id,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
            "stream": stream,
        }
        return url, headers, payload

    if profile.provider_type == "gemini":
        action = "streamGenerateContent?alt=sse" if stream else "generateContent"
        url = f"{profile.endpoint}/v1beta/models/{urllib.parse.quote(profile.model_id, safe='-_.:')}:{action}"
        if api_key:
            headers["x-goog-api-key"] = api_key
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": max_tokens},
        }
        return url, headers, payload

    # OpenAI, NVIDIA NIM, Ollama (/v1), Custom OpenAI-compatible
    url = f"{profile.endpoint}/chat/completions"
    if api_key and profile.auth_mode == "bearer":
        headers["Authorization"] = f"Bearer {api_key}"
    elif api_key and profile.auth_mode == "x-api-key":
        headers["x-api-key"] = api_key
    elif api_key and profile.auth_mode == "x-goog-api-key":
        headers["x-goog-api-key"] = api_key
    payload = {
        "model": profile.model_id,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "stream": stream,
    }
    return url, headers, payload


def _parse_json_response(provider_type: str, data: dict[str, Any]) -> tuple[str, int, int]:
    if provider_type == "anthropic":
        blocks = data.get("content", [])
        text = "".join(b.get("text", "") for b in blocks if isinstance(b, dict))
        usage = data.get("usage", {})
        return text, int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))

    if provider_type == "gemini":
        cands = data.get("candidates", [])
        text = ""
        if cands:
            parts = cands[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
        meta = data.get("usageMetadata", {})
        return text, int(meta.get("promptTokenCount", 0)), int(meta.get("candidatesTokenCount", 0))

    # OpenAI-compatible
    choices = data.get("choices", [])
    text = ""
    if choices:
        msg = choices[0].get("message", {})
        text = msg.get("content", "") or ""
    usage = data.get("usage", {})
    return text, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))


def invoke_live_provider(
    profile: ProviderProfile,
    vault: SecretVault,
    prompt: str,
    *,
    max_tokens: int | None = None,
    stream_callback: Callable[[str], None] | None = None,
) -> LiveModelResult:
    """Execute one real HTTP/SSE request against an authorized provider profile."""
    profile.validate()
    if not profile.enabled:
        return LiveModelResult(
            ok=False, provider_id=profile.profile_id, provider_type=profile.provider_type,
            model_id=profile.model_id, text="", latency_ms=0.0,
            error_kind="PROVIDER_DISABLED", error_detail="Profile is disabled in Settings.",
        )

    api_key = vault.retrieve(profile.credential_ref) if profile.credential_ref else None
    tpl = PROVIDER_TEMPLATES[profile.provider_type]
    if tpl["requires_key"] and not api_key and not profile.is_local():
        return LiveModelResult(
            ok=False, provider_id=profile.profile_id, provider_type=profile.provider_type,
            model_id=profile.model_id, text="", latency_ms=0.0,
            error_kind="INVALID_CREDENTIALS",
            error_detail="No API key stored in OS credential vault for this profile.",
        )

    known = [api_key] if api_key else []
    eff_max = min(max_tokens or profile.max_tokens_per_call, profile.max_tokens_per_call)
    use_stream = stream_callback is not None
    url, headers, payload = _build_request(profile, api_key, prompt, eff_max, stream=use_stream)
    body_bytes = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body_bytes, headers=headers, method="POST")

    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=profile.timeout_s) as resp:
            status = getattr(resp, "status", 200)
            if use_stream:
                chunks: list[str] = []
                pt, ct = 0, 0
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if not data_str or data_str == "[DONE]":
                        continue
                    try:
                        evt = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    delta_text = ""
                    if profile.provider_type == "anthropic":
                        if evt.get("type") == "content_block_delta":
                            delta_text = evt.get("delta", {}).get("text", "")
                        elif evt.get("type") == "message_delta":
                            ct = int(evt.get("usage", {}).get("output_tokens", ct))
                    elif profile.provider_type == "gemini":
                        delta_text, p2, c2 = _parse_json_response("gemini", evt)
                        pt, ct = max(pt, p2), max(ct, c2)
                    else:
                        choices = evt.get("choices", [])
                        if choices:
                            delta_text = choices[0].get("delta", {}).get("content", "") or ""
                        usage = evt.get("usage") or {}
                        if usage:
                            pt = int(usage.get("prompt_tokens", pt))
                            ct = int(usage.get("completion_tokens", ct))
                    if delta_text:
                        safe_delta = redact_secrets(delta_text, known)
                        chunks.append(safe_delta)
                        if stream_callback:
                            stream_callback(safe_delta)
                full_text = "".join(chunks)
            else:
                raw_body = resp.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw_body)
                full_text, pt, ct = _parse_json_response(profile.provider_type, parsed)
                full_text = redact_secrets(full_text, known)

            latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            est_cost = round(((pt + ct) / 1000.0) * profile.cost_per_1k_est, 6)
            return LiveModelResult(
                ok=True, provider_id=profile.profile_id, provider_type=profile.provider_type,
                model_id=profile.model_id, text=full_text, latency_ms=latency_ms,
                prompt_tokens=pt, completion_tokens=ct, est_cost_usd=est_cost,
                http_status=status, simulated=False,
            )

    except urllib.error.HTTPError as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        err_body = ""
        try:
            err_body = exc.read(1024).decode("utf-8", errors="replace")
        except Exception:
            pass
        safe_detail = redact_secrets(f"HTTP {exc.code}: {err_body[:240]}", known)
        return LiveModelResult(
            ok=False, provider_id=profile.profile_id, provider_type=profile.provider_type,
            model_id=profile.model_id, text="", latency_ms=latency_ms,
            http_status=exc.code, error_kind=_classify_http_error(exc.code, err_body),
            error_detail=safe_detail, simulated=False,
        )
    except (TimeoutError, socket.timeout):
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return LiveModelResult(
            ok=False, provider_id=profile.profile_id, provider_type=profile.provider_type,
            model_id=profile.model_id, text="", latency_ms=latency_ms,
            error_kind="TIMEOUT", error_detail=f"Request timed out after {profile.timeout_s}s.",
            simulated=False,
        )
    except urllib.error.URLError as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return LiveModelResult(
            ok=False, provider_id=profile.profile_id, provider_type=profile.provider_type,
            model_id=profile.model_id, text="", latency_ms=latency_ms,
            error_kind="OFFLINE_OR_UNREACHABLE",
            error_detail=redact_secrets(f"Could not reach endpoint: {exc.reason}", known),
            simulated=False,
        )
    except Exception as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return LiveModelResult(
            ok=False, provider_id=profile.profile_id, provider_type=profile.provider_type,
            model_id=profile.model_id, text="", latency_ms=latency_ms,
            error_kind="HTTP_ERROR", error_detail=redact_secrets(str(exc), known),
            simulated=False,
        )


def test_provider_connection(
    profile: ProviderProfile,
    vault: SecretVault,
    *,
    confirmed_may_bill: bool = False,
) -> LiveModelResult:
    """Perform one minimal authorized API request after explicit owner billing consent."""
    if not profile.is_local() and not confirmed_may_bill:
        raise PermissionError("Explicit owner confirmation required before sending a potentially billable API call.")
    return invoke_live_provider(
        profile,
        vault,
        "Reply with exactly: OK",
        max_tokens=16,
    )


def fetch_ollama_models(endpoint: str = "http://127.0.0.1:11434", timeout_s: float = 2.0) -> list[str]:
    """Read-only loopback check for locally installed Ollama models."""
    clean = validate_endpoint(endpoint)
    if not is_loopback_url(clean):
        return []
    # Strip trailing /v1 if present
    base = clean[:-3] if clean.endswith("/v1") else clean
    try:
        with urllib.request.urlopen(f"{base}/api/tags", timeout=timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return [m["name"] for m in data.get("models", []) if isinstance(m, dict) and "name" in m]
    except Exception:
        return []


def _parse_tool_calls_openai(data: dict[str, Any]) -> tuple[str, list[dict[str, Any]], int, int]:
    choices = data.get("choices", [])
    text = ""
    tcs: list[dict[str, Any]] = []
    if choices:
        msg = choices[0].get("message", {}) or {}
        text = msg.get("content", "") or ""
        for idx, tc in enumerate(msg.get("tool_calls") or []):
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments", "{}")
            if isinstance(raw_args, str):
                try:
                    parsed_args = json.loads(raw_args) if raw_args.strip() else {}
                except json.JSONDecodeError:
                    parsed_args = {}
            elif isinstance(raw_args, dict):
                parsed_args = raw_args
            else:
                parsed_args = {}
            tcs.append({
                "id": str(tc.get("id") or f"call_{idx}"),
                "name": str(fn.get("name", "")),
                "arguments": parsed_args,
            })
    usage = data.get("usage", {}) or {}
    return text, tcs, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))


def _parse_tool_calls_anthropic(data: dict[str, Any]) -> tuple[str, list[dict[str, Any]], int, int]:
    texts: list[str] = []
    tcs: list[dict[str, Any]] = []
    for idx, b in enumerate(data.get("content") or []):
        if not isinstance(b, dict):
            continue
        if b.get("type") == "text":
            texts.append(b.get("text", ""))
        elif b.get("type") == "tool_use":
            tcs.append({
                "id": str(b.get("id") or f"call_{idx}"),
                "name": str(b.get("name", "")),
                "arguments": dict(b.get("input") or {}),
            })
    usage = data.get("usage", {}) or {}
    return "".join(texts), tcs, int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))


def _parse_tool_calls_gemini(data: dict[str, Any]) -> tuple[str, list[dict[str, Any]], int, int]:
    texts: list[str] = []
    tcs: list[dict[str, Any]] = []
    cands = data.get("candidates") or []
    if cands:
        for idx, p in enumerate((cands[0].get("content") or {}).get("parts") or []):
            if not isinstance(p, dict):
                continue
            if "text" in p:
                texts.append(p.get("text", ""))
            elif "functionCall" in p:
                fc = p["functionCall"] or {}
                tcs.append({
                    "id": str(fc.get("id") or f"call_{idx}"),
                    "name": str(fc.get("name", "")),
                    "arguments": dict(fc.get("args") or {}),
                })
    meta = data.get("usageMetadata", {}) or {}
    return "".join(texts), tcs, int(meta.get("promptTokenCount", 0)), int(meta.get("candidatesTokenCount", 0))


def invoke_live_messages(
    profile: ProviderProfile,
    vault: SecretVault,
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    system_prompt: str = "",
    max_tokens: int | None = None,
) -> LiveModelResult:
    """Multi-turn HTTP call supporting normalized tool_calls across OpenAI, Anthropic, and Gemini."""
    profile.validate()
    if not profile.enabled:
        return LiveModelResult(
            ok=False, provider_id=profile.profile_id, provider_type=profile.provider_type,
            model_id=profile.model_id, text="", latency_ms=0.0,
            error_kind="PROVIDER_DISABLED", error_detail="Profile is disabled.",
        )

    api_key = vault.retrieve(profile.credential_ref) if profile.credential_ref else None
    tpl = PROVIDER_TEMPLATES[profile.provider_type]
    if tpl["requires_key"] and not api_key and not profile.is_local():
        return LiveModelResult(
            ok=False, provider_id=profile.profile_id, provider_type=profile.provider_type,
            model_id=profile.model_id, text="", latency_ms=0.0,
            error_kind="INVALID_CREDENTIALS", error_detail="No API key stored in OS vault.",
        )

    known = [api_key] if api_key else []
    eff_max = min(max_tokens or profile.max_tokens_per_call, profile.max_tokens_per_call)
    headers = {"Content-Type": "application/json", "Accept": "application/json"}

    if profile.provider_type == "anthropic":
        url = f"{profile.endpoint}/v1/messages"
        if api_key:
            headers["x-api-key"] = api_key
        headers["anthropic-version"] = "2023-06-01"
        anth_msgs: list[dict[str, Any]] = []
        for m in messages:
            role = m.get("role", "user")
            if role == "tool":
                anth_msgs.append({
                    "role": "user",
                    "content": [{"type": "tool_result", "tool_use_id": m.get("tool_call_id", "call_0"), "content": str(m.get("content", ""))}],
                })
            elif role == "assistant" and m.get("tool_calls"):
                blocks: list[dict[str, Any]] = []
                if m.get("content"):
                    blocks.append({"type": "text", "text": str(m["content"])})
                for tc in m["tool_calls"]:
                    blocks.append({"type": "tool_use", "id": tc["id"], "name": tc["name"], "input": tc.get("arguments", {})})
                anth_msgs.append({"role": "assistant", "content": blocks})
            else:
                anth_msgs.append({"role": "assistant" if role == "assistant" else "user", "content": str(m.get("content", ""))})
        payload: dict[str, Any] = {"model": profile.model_id, "max_tokens": eff_max, "messages": anth_msgs}
        if system_prompt:
            payload["system"] = system_prompt
        if tools:
            payload["tools"] = [
                {
                    "name": t["function"]["name"],
                    "description": t["function"].get("description", ""),
                    "input_schema": t["function"].get("parameters", {"type": "object", "properties": {}}),
                }
                for t in tools
                if t.get("type") == "function"
            ]
    elif profile.provider_type == "gemini":
        url = f"{profile.endpoint}/v1beta/models/{urllib.parse.quote(profile.model_id, safe='-_.:')}:generateContent"
        if api_key:
            headers["x-goog-api-key"] = api_key
        contents: list[dict[str, Any]] = []
        for m in messages:
            role = m.get("role", "user")
            if role == "tool":
                contents.append({
                    "role": "user",
                    "parts": [{"functionResponse": {"name": m.get("name", "tool"), "response": {"result": str(m.get("content", ""))}}}],
                })
            elif role == "assistant" and m.get("tool_calls"):
                parts: list[dict[str, Any]] = []
                if m.get("content"):
                    parts.append({"text": str(m["content"])})
                for tc in m["tool_calls"]:
                    parts.append({"functionCall": {"name": tc["name"], "args": tc.get("arguments", {})}})
                contents.append({"role": "model", "parts": parts})
            else:
                contents.append({"role": "model" if role == "assistant" else "user", "parts": [{"text": str(m.get("content", ""))}]})
        payload = {"contents": contents, "generationConfig": {"maxOutputTokens": eff_max}}
        if system_prompt:
            payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}
        if tools:
            payload["tools"] = [{
                "functionDeclarations": [
                    {
                        "name": t["function"]["name"],
                        "description": t["function"].get("description", ""),
                        "parameters": t["function"].get("parameters", {"type": "object", "properties": {}}),
                    }
                    for t in tools
                    if t.get("type") == "function"
                ]
            }]
    else:
        url = f"{profile.endpoint}/chat/completions"
        if api_key and profile.auth_mode == "bearer":
            headers["Authorization"] = f"Bearer {api_key}"
        elif api_key and profile.auth_mode == "x-api-key":
            headers["x-api-key"] = api_key
        elif api_key and profile.auth_mode == "x-goog-api-key":
            headers["x-goog-api-key"] = api_key
        oai_msgs: list[dict[str, Any]] = []
        if system_prompt:
            oai_msgs.append({"role": "system", "content": system_prompt})
        for m in messages:
            if m.get("role") == "assistant" and m.get("tool_calls"):
                oai_msgs.append({
                    "role": "assistant",
                    "content": m.get("content") or "",
                    "tool_calls": [
                        {"id": tc["id"], "type": "function", "function": {"name": tc["name"], "arguments": json.dumps(tc.get("arguments", {}))}}
                        for tc in m["tool_calls"]
                    ],
                })
            elif m.get("role") == "tool":
                oai_msgs.append({
                    "role": "tool",
                    "tool_call_id": m.get("tool_call_id", "call_0"),
                    "name": m.get("name", "tool"),
                    "content": str(m.get("content", "")),
                })
            else:
                oai_msgs.append({"role": m.get("role", "user"), "content": str(m.get("content", ""))})
        payload = {"model": profile.model_id, "messages": oai_msgs, "max_tokens": eff_max}
        if tools:
            payload["tools"] = tools

    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=profile.timeout_s) as resp:
            status = getattr(resp, "status", 200)
            raw_body = resp.read().decode("utf-8", errors="replace")
            parsed = json.loads(raw_body)
            if profile.provider_type == "anthropic":
                text, tcs, pt, ct = _parse_tool_calls_anthropic(parsed)
            elif profile.provider_type == "gemini":
                text, tcs, pt, ct = _parse_tool_calls_gemini(parsed)
            else:
                text, tcs, pt, ct = _parse_tool_calls_openai(parsed)
            text = redact_secrets(text, known)
            lat = round((time.perf_counter() - t0) * 1000.0, 1)
            est_cost = round(((pt + ct) / 1000.0) * profile.cost_per_1k_est, 6)
            return LiveModelResult(
                ok=True, provider_id=profile.profile_id, provider_type=profile.provider_type,
                model_id=profile.model_id, text=text, latency_ms=lat,
                prompt_tokens=pt, completion_tokens=ct, est_cost_usd=est_cost,
                http_status=status, simulated=False, tool_calls=tcs,
            )
    except urllib.error.HTTPError as exc:
        lat = round((time.perf_counter() - t0) * 1000.0, 1)
        err_body = ""
        try:
            err_body = exc.read(1024).decode("utf-8", errors="replace")
        except Exception:
            pass
        return LiveModelResult(
            ok=False, provider_id=profile.profile_id, provider_type=profile.provider_type,
            model_id=profile.model_id, text="", latency_ms=lat,
            http_status=exc.code, error_kind=_classify_http_error(exc.code, err_body),
            error_detail=redact_secrets(f"HTTP {exc.code}: {err_body[:240]}", known),
            simulated=False,
        )
    except (TimeoutError, socket.timeout):
        lat = round((time.perf_counter() - t0) * 1000.0, 1)
        return LiveModelResult(
            ok=False, provider_id=profile.profile_id, provider_type=profile.provider_type,
            model_id=profile.model_id, text="", latency_ms=lat,
            error_kind="TIMEOUT", error_detail=f"Request timed out after {profile.timeout_s}s.",
            simulated=False,
        )
    except urllib.error.URLError as exc:
        lat = round((time.perf_counter() - t0) * 1000.0, 1)
        return LiveModelResult(
            ok=False, provider_id=profile.profile_id, provider_type=profile.provider_type,
            model_id=profile.model_id, text="", latency_ms=lat,
            error_kind="OFFLINE_OR_UNREACHABLE",
            error_detail=redact_secrets(f"Could not reach endpoint: {exc.reason}", known),
            simulated=False,
        )
    except Exception as exc:
        lat = round((time.perf_counter() - t0) * 1000.0, 1)
        return LiveModelResult(
            ok=False, provider_id=profile.profile_id, provider_type=profile.provider_type,
            model_id=profile.model_id, text="", latency_ms=lat,
            error_kind="HTTP_ERROR", error_detail=redact_secrets(str(exc), known),
            simulated=False,
        )

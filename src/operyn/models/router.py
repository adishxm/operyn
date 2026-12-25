#!/usr/bin/env python3
"""Multi-role model router with fallback priority, budgets, RPM caps, retries, and privacy guard.

Explicitly distinguishes LIVE responses (simulated=False) from FIXTURE responses (simulated=True).
Never silently replaces a failed LIVE call with a fake response unless fallback explicitly names FIXTURE.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from operyn.identity.win_vault import SecretVault, redact_secrets
from operyn.models.adapter import ModelRequest, SimulatedAdapter
from operyn.models.providers import (
    ROLES,
    LiveModelResult,
    ProviderProfile,
    invoke_live_messages,
    invoke_live_provider,
)

FIXTURE_ID = "fixture:local-deterministic"


@dataclass
class RoleAssignment:
    role: str
    primary_id: str = FIXTURE_ID
    fallback_ids: list[str] = field(default_factory=list)


@dataclass
class RoleUsageStats:
    calls: int = 0
    live_calls: int = 0
    fixture_calls: int = 0
    errors: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    est_cost_usd: float = 0.0
    last_mode: str = "NONE"
    last_error: str = ""
    last_latency_ms: float = 0.0


@dataclass
class RouteResponse:
    ok: bool
    role: str
    provider_id: str
    provider_label: str
    model_id: str
    mode: str                  # "LIVE" | "FIXTURE" | "FAILED" | "PAUSED"
    simulated: bool
    text: str
    latency_ms: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    est_cost_usd: float = 0.0
    failed_over_from: list[str] = field(default_factory=list)
    error_kind: str | None = None
    error_detail: str = ""
    checkpoint_id: str | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


class MultiRoleModelRouter:
    """Routes chat, planner, orchestrator, worker, and finalizer calls safely."""

    def __init__(self, vault: SecretVault):
        self.vault = vault
        self.profiles: dict[str, ProviderProfile] = {}
        self.assignments: dict[str, RoleAssignment] = {r: RoleAssignment(role=r) for r in ROLES}
        self.usage: dict[str, RoleUsageStats] = {r: RoleUsageStats() for r in ROLES}
        self.profile_spend_usd: dict[str, float] = {}
        self._profile_call_ts: dict[str, list[float]] = {}
        # Circuit breaker state: {profile_id: {"failures": int, "open_until": float}}
        self.circuit_failure_threshold: int = 3
        self.circuit_cooldown_s: float = 30.0
        self._circuit: dict[str, dict[str, float]] = {}
        self._fixture = SimulatedAdapter(provider="fixture", model="local-deterministic", available=True, cost_per_1k=0.0)

    def _is_circuit_open(self, profile_id: str, now_ts: float) -> bool:
        st = self._circuit.get(profile_id)
        if not st:
            return False
        if st.get("open_until", 0.0) > now_ts:
            return True
        if st.get("open_until", 0.0) > 0.0:
            # Half-open reset
            st["open_until"] = 0.0
            st["failures"] = 0
        return False

    def _record_circuit_result(self, profile_id: str, ok: bool, now_ts: float) -> None:
        if ok:
            self._circuit[profile_id] = {"failures": 0, "open_until": 0.0}
            return
        st = self._circuit.setdefault(profile_id, {"failures": 0, "open_until": 0.0})
        st["failures"] = st.get("failures", 0) + 1
        if st["failures"] >= self.circuit_failure_threshold:
            st["open_until"] = now_ts + self.circuit_cooldown_s

    def _check_rate_limit(self, profile: ProviderProfile, now_ts: float) -> bool:
        hist = [t for t in self._profile_call_ts.get(profile.profile_id, []) if (now_ts - t) < 60.0]
        self._profile_call_ts[profile.profile_id] = hist
        return len(hist) < profile.rate_limit_rpm

    def _check_spending_cap(self, profile: ProviderProfile) -> bool:
        if profile.is_local() or profile.cost_per_1k_est == 0.0:
            return True
        spent = self.profile_spend_usd.get(profile.profile_id, 0.0)
        return spent < profile.spending_cap_usd

    def route(
        self,
        role: str,
        prompt: str,
        *,
        contains_private_context: bool = False,
        offline_mode: bool = True,
        max_tokens: int | None = None,
        max_retries: int = 1,
        checkpoint_id: str | None = None,
        cancelled_fn: Callable[[], bool] | None = None,
        stream_callback: Callable[[str], None] | None = None,
    ) -> RouteResponse:
        if role not in ROLES:
            raise ValueError(f"Unknown role: {role!r}")
        assign = self.assignments[role]
        chain = [assign.primary_id, *[fid for fid in assign.fallback_ids if fid and fid != assign.primary_id]]
        stats = self.usage[role]
        stats.calls += 1
        errors: list[str] = []

        for pid in chain:
            if cancelled_fn and cancelled_fn():
                stats.errors += 1
                stats.last_mode = "CANCELLED"
                stats.last_error = "Cancelled by owner"
                return RouteResponse(
                    ok=False, role=role, provider_id=pid, provider_label=pid, model_id="",
                    mode="FAILED", simulated=False, text="", error_kind="CANCELLED",
                    error_detail="Cancelled by owner before provider call.",
                    failed_over_from=errors, checkpoint_id=checkpoint_id,
                )

            if pid == FIXTURE_ID:
                t0 = time.perf_counter()
                resp = self._fixture.invoke(ModelRequest(prompt=prompt, max_tokens=max_tokens or 256, checkpoint_id=checkpoint_id))
                lat = round((time.perf_counter() - t0) * 1000.0, 1)
                stats.fixture_calls += 1
                stats.prompt_tokens += resp.prompt_tokens
                stats.completion_tokens += resp.completion_tokens
                stats.last_mode = "FIXTURE"
                stats.last_latency_ms = lat
                if stream_callback:
                    stream_callback(resp.text)
                return RouteResponse(
                    ok=True, role=role, provider_id=FIXTURE_ID,
                    provider_label="Local Deterministic (FIXTURE)",
                    model_id="local-deterministic", mode="FIXTURE", simulated=True,
                    text=resp.text, latency_ms=lat,
                    prompt_tokens=resp.prompt_tokens, completion_tokens=resp.completion_tokens,
                    est_cost_usd=0.0, failed_over_from=errors, checkpoint_id=checkpoint_id,
                )

            profile = self.profiles.get(pid)
            if not profile:
                errors.append(f"{pid}:UNKNOWN_PROFILE")
                continue
            if not profile.enabled:
                errors.append(f"{pid}:PROVIDER_DISABLED")
                continue
            if offline_mode and not profile.is_local():
                errors.append(f"{pid}:OFFLINE_MODE_ACTIVE")
                continue
            if contains_private_context and not profile.is_local() and not profile.allow_private_context:
                errors.append(f"{pid}:SECRET_CONTEXT_BLOCKED")
                continue
            now_ts = time.time()
            if self._is_circuit_open(profile.profile_id, now_ts):
                errors.append(f"{pid}:CIRCUIT_OPEN")
                continue
            if not self._check_rate_limit(profile, now_ts):
                errors.append(f"{pid}:RATE_LIMIT_RPM_EXCEEDED")
                continue
            if not self._check_spending_cap(profile):
                errors.append(f"{pid}:QUOTA_EXCEEDED")
                continue

            # Bounded retry on transient RATE_LIMITED / TIMEOUT errors
            last_res: LiveModelResult | None = None
            for attempt in range(max(1, max_retries)):
                if cancelled_fn and cancelled_fn():
                    break
                self._profile_call_ts.setdefault(profile.profile_id, []).append(time.time())
                last_res = invoke_live_provider(
                    profile, self.vault, prompt, max_tokens=max_tokens, stream_callback=stream_callback
                )
                if last_res.ok:
                    break
                if last_res.error_kind not in {"RATE_LIMITED", "TIMEOUT"}:
                    break
                if attempt + 1 < max_retries:
                    time.sleep(0.35 * (2 ** attempt))

            self._record_circuit_result(profile.profile_id, bool(last_res and last_res.ok), time.time())

            if last_res and last_res.ok:
                stats.live_calls += 1
                stats.prompt_tokens += last_res.prompt_tokens
                stats.completion_tokens += last_res.completion_tokens
                stats.est_cost_usd = round(stats.est_cost_usd + last_res.est_cost_usd, 6)
                stats.last_mode = "LIVE"
                stats.last_latency_ms = last_res.latency_ms
                stats.last_error = ""
                self.profile_spend_usd[profile.profile_id] = round(
                    self.profile_spend_usd.get(profile.profile_id, 0.0) + last_res.est_cost_usd, 6
                )
                return RouteResponse(
                    ok=True, role=role, provider_id=profile.profile_id,
                    provider_label=f"{profile.name} (LIVE)", model_id=profile.model_id,
                    mode="LIVE", simulated=False, text=last_res.text,
                    latency_ms=last_res.latency_ms,
                    prompt_tokens=last_res.prompt_tokens, completion_tokens=last_res.completion_tokens,
                    est_cost_usd=last_res.est_cost_usd, failed_over_from=errors,
                    checkpoint_id=checkpoint_id,
                )

            if last_res:
                errors.append(f"{profile.name}:{last_res.error_kind}:{redact_secrets(last_res.error_detail)[:100]}")

        stats.errors += 1
        stats.last_mode = "PAUSED"
        stats.last_error = "; ".join(errors)
        return RouteResponse(
            ok=False, role=role, provider_id=assign.primary_id, provider_label=assign.primary_id,
            model_id="", mode="PAUSED", simulated=False, text="",
            error_kind="ALL_MODELS_UNAVAILABLE",
            error_detail="No eligible provider succeeded: " + "; ".join(errors),
            failed_over_from=errors, checkpoint_id=checkpoint_id,
        )

    def route_messages(
        self,
        role: str,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        system_prompt: str = "",
        contains_private_context: bool = False,
        offline_mode: bool = True,
        max_tokens: int | None = None,
        max_retries: int = 1,
        checkpoint_id: str | None = None,
        cancelled_fn: Callable[[], bool] | None = None,
    ) -> RouteResponse:
        """Multi-turn tool-calling routing with failover, circuit breakers, budgets, and privacy guard."""
        if role not in ROLES:
            raise ValueError(f"Unknown role: {role!r}")
        assign = self.assignments[role]
        chain = [assign.primary_id, *[fid for fid in assign.fallback_ids if fid and fid != assign.primary_id]]
        stats = self.usage[role]
        stats.calls += 1
        errors: list[str] = []

        for pid in chain:
            if cancelled_fn and cancelled_fn():
                stats.errors += 1
                stats.last_mode = "CANCELLED"
                return RouteResponse(
                    ok=False, role=role, provider_id=pid, provider_label=pid, model_id="",
                    mode="FAILED", simulated=False, text="", error_kind="CANCELLED",
                    error_detail="Cancelled before model call.", failed_over_from=errors,
                    checkpoint_id=checkpoint_id,
                )

            if pid == FIXTURE_ID:
                joined = "\n".join(str(m.get("content", "")) for m in messages[-3:])
                resp = self._fixture.invoke(ModelRequest(prompt=joined, max_tokens=max_tokens or 256, checkpoint_id=checkpoint_id))
                stats.fixture_calls += 1
                stats.prompt_tokens += resp.prompt_tokens
                stats.completion_tokens += resp.completion_tokens
                stats.last_mode = "FIXTURE"
                return RouteResponse(
                    ok=True, role=role, provider_id=FIXTURE_ID,
                    provider_label="Local Deterministic (FIXTURE)",
                    model_id="local-deterministic", mode="FIXTURE", simulated=True,
                    text=resp.text, prompt_tokens=resp.prompt_tokens,
                    completion_tokens=resp.completion_tokens, est_cost_usd=0.0,
                    failed_over_from=errors, checkpoint_id=checkpoint_id,
                )

            profile = self.profiles.get(pid)
            if not profile:
                errors.append(f"{pid}:UNKNOWN_PROFILE")
                continue
            if not profile.enabled:
                errors.append(f"{pid}:PROVIDER_DISABLED")
                continue
            if offline_mode and not profile.is_local():
                errors.append(f"{pid}:OFFLINE_MODE_ACTIVE")
                continue
            if contains_private_context and not profile.is_local() and not profile.allow_private_context:
                errors.append(f"{pid}:SECRET_CONTEXT_BLOCKED")
                continue
            now_ts = time.time()
            if self._is_circuit_open(profile.profile_id, now_ts):
                errors.append(f"{pid}:CIRCUIT_OPEN")
                continue
            if not self._check_rate_limit(profile, now_ts):
                errors.append(f"{pid}:RATE_LIMIT_RPM_EXCEEDED")
                continue
            if not self._check_spending_cap(profile):
                errors.append(f"{pid}:QUOTA_EXCEEDED")
                continue

            last_res: LiveModelResult | None = None
            for attempt in range(max(1, max_retries)):
                if cancelled_fn and cancelled_fn():
                    break
                self._profile_call_ts.setdefault(profile.profile_id, []).append(time.time())
                last_res = invoke_live_messages(
                    profile, self.vault, messages,
                    tools=tools, system_prompt=system_prompt, max_tokens=max_tokens,
                )
                if last_res.ok:
                    break
                if last_res.error_kind not in {"RATE_LIMITED", "TIMEOUT"}:
                    break
                if attempt + 1 < max_retries:
                    time.sleep(0.25 * (2 ** attempt))

            self._record_circuit_result(profile.profile_id, bool(last_res and last_res.ok), time.time())
            if last_res and last_res.ok:
                stats.live_calls += 1
                stats.prompt_tokens += last_res.prompt_tokens
                stats.completion_tokens += last_res.completion_tokens
                stats.est_cost_usd = round(stats.est_cost_usd + last_res.est_cost_usd, 6)
                stats.last_mode = "LIVE"
                stats.last_latency_ms = last_res.latency_ms
                stats.last_error = ""
                self.profile_spend_usd[profile.profile_id] = round(
                    self.profile_spend_usd.get(profile.profile_id, 0.0) + last_res.est_cost_usd, 6
                )
                return RouteResponse(
                    ok=True, role=role, provider_id=profile.profile_id,
                    provider_label=f"{profile.name} (LIVE)", model_id=profile.model_id,
                    mode="LIVE", simulated=False, text=last_res.text,
                    latency_ms=last_res.latency_ms,
                    prompt_tokens=last_res.prompt_tokens,
                    completion_tokens=last_res.completion_tokens,
                    est_cost_usd=last_res.est_cost_usd,
                    failed_over_from=errors, checkpoint_id=checkpoint_id,
                    tool_calls=list(last_res.tool_calls),
                )
            if last_res:
                errors.append(f"{profile.name}:{last_res.error_kind}:{redact_secrets(last_res.error_detail)[:100]}")

        stats.errors += 1
        stats.last_mode = "PAUSED"
        stats.last_error = "; ".join(errors)
        return RouteResponse(
            ok=False, role=role, provider_id=assign.primary_id, provider_label=assign.primary_id,
            model_id="", mode="PAUSED", simulated=False, text="",
            error_kind="ALL_MODELS_UNAVAILABLE",
            error_detail="No eligible provider succeeded: " + "; ".join(errors),
            failed_over_from=errors, checkpoint_id=checkpoint_id,
        )

    def role_summary(self) -> list[dict[str, Any]]:
        out = []
        now_ts = time.time()
        for r in ROLES:
            a = self.assignments[r]
            s = self.usage[r]
            primary_label = "Local Deterministic (FIXTURE)" if a.primary_id == FIXTURE_ID else (
                f"{self.profiles[a.primary_id].name} ({self.profiles[a.primary_id].model_id})"
                if a.primary_id in self.profiles else f"{a.primary_id} (missing)"
            )
            cb = self._circuit.get(a.primary_id, {})
            out.append({
                "role": r,
                "primary_id": a.primary_id,
                "primary_label": primary_label,
                "fallback_ids": list(a.fallback_ids),
                "calls": s.calls,
                "live_calls": s.live_calls,
                "fixture_calls": s.fixture_calls,
                "errors": s.errors,
                "tokens": s.prompt_tokens + s.completion_tokens,
                "est_cost_usd": s.est_cost_usd,
                "last_mode": s.last_mode,
                "last_latency_ms": s.last_latency_ms,
                "last_error": s.last_error,
                "circuit_open": cb.get("open_until", 0.0) > now_ts,
            })
        return out

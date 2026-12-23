#!/usr/bin/env python3
"""P024 deterministic permission center, action scopes, and explicit approval records."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

HIGH_IMPACT_ACTIONS = {
    "external_email_send",
    "git_push",
    "financial_action",
    "account_creation",
    "device_share_enable",
    "public_release",
}


class PolicyDeniedError(PermissionError):
    """Raised when deterministic policy denies an action."""


@dataclass
class PermissionCenter:
    grants: dict[str, set[str]] = field(default_factory=dict)
    approvals: list[dict] = field(default_factory=list)
    emergency_halted: bool = False

    def grant(self, actor: str, scope: str) -> None:
        self.grants.setdefault(actor, set()).add(scope)

    def revoke(self, actor: str, scope: str) -> None:
        if actor in self.grants:
            self.grants[actor].discard(scope)

    def record_approval(self, actor: str, action: str, approver: str, note: str, now_ts: float | None = None) -> dict:
        if not approver or not note:
            raise ValueError("Approval requires explicit approver and note")
        rec = {"actor": actor, "action": action, "approver": approver, "note": note, "ts": time.time() if now_ts is None else now_ts, "consumed": False}
        self.approvals.append(rec)
        return rec

    def authorize(self, actor: str, action: str, from_untrusted_data: bool = False) -> bool:
        if self.emergency_halted:
            raise PolicyDeniedError("Emergency stop active: all actions halted")
        if from_untrusted_data:
            raise PolicyDeniedError("Untrusted external data cannot authorize tool actions")
        if action not in self.grants.get(actor, set()):
            raise PolicyDeniedError(f"Actor {actor!r} lacks scope for {action!r}")
        if action in HIGH_IMPACT_ACTIONS:
            for rec in self.approvals:
                if rec["actor"] == actor and rec["action"] == action and not rec["consumed"]:
                    rec["consumed"] = True
                    return True
            raise PolicyDeniedError(f"High-impact action {action!r} requires explicit one-shot approval")
        return True

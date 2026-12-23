#!/usr/bin/env python3
"""P025 hash-chained tamper-evident audit log, revocation, export, and deletion."""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field


@dataclass
class AuditLog:
    events: list[dict] = field(default_factory=list)

    def append(self, actor: str, action: str, detail: str = "", ts: float | None = None) -> dict:
        prev = self.events[-1]["event_hash"] if self.events else "0" * 64
        payload = {"seq": len(self.events) + 1, "actor": actor, "action": action, "detail": detail, "ts": time.time() if ts is None else ts, "prev_hash": prev}
        payload["event_hash"] = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        self.events.append(payload)
        return payload

    def verify_chain(self) -> bool:
        expected_prev = "0" * 64
        for ev in self.events:
            if ev["prev_hash"] != expected_prev:
                return False
            check = {k: v for k, v in ev.items() if k != "event_hash"}
            digest = hashlib.sha256(json.dumps(check, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
            if digest != ev["event_hash"]:
                return False
            expected_prev = ev["event_hash"]
        return True

    def export_user_data(self, actor: str) -> list[dict]:
        return [dict(ev) for ev in self.events if ev["actor"] == actor]

    def delete_user_records(self, actor: str) -> int:
        # Redact user payload fields while preserving hash-chain integrity metadata
        count = 0
        for ev in self.events:
            if ev["actor"] == actor and ev["detail"] != "[DELETED]":
                ev["detail"] = "[DELETED]"
                count += 1
        return count

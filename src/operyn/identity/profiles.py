#!/usr/bin/env python3
"""P020 user/device identity, assistant profiles, and expiring session lifecycle."""
from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field


@dataclass
class IdentityStore:
    users: dict[str, dict] = field(default_factory=dict)
    devices: dict[str, dict] = field(default_factory=dict)
    sessions: dict[str, dict] = field(default_factory=dict)

    def create_user(self, user_id: str, display_name: str, assistant_name: str = "Operyn") -> dict:
        if not user_id or user_id in self.users:
            raise ValueError(f"Invalid or duplicate user_id: {user_id!r}")
        rec = {"user_id": user_id, "display_name": display_name, "assistant_name": assistant_name}
        self.users[user_id] = rec
        return rec

    def register_device(self, device_id: str, owner_user_id: str) -> dict:
        if owner_user_id not in self.users:
            raise KeyError(f"Unknown owner user_id: {owner_user_id!r}")
        if device_id in self.devices:
            raise ValueError(f"Duplicate device_id: {device_id!r}")
        rec = {"device_id": device_id, "owner_user_id": owner_user_id, "revoked": False}
        self.devices[device_id] = rec
        return rec

    def open_session(self, user_id: str, device_id: str, ttl_s: float = 3600.0, now_ts: float | None = None) -> str:
        dev = self.devices.get(device_id)
        if user_id not in self.users or dev is None or dev["owner_user_id"] != user_id or dev["revoked"]:
            raise PermissionError("Unauthorized user/device session request")
        now = time.time() if now_ts is None else now_ts
        tok = secrets.token_urlsafe(24)
        self.sessions[tok] = {"user_id": user_id, "device_id": device_id, "expires_at": now + ttl_s, "active": True}
        return tok

    def validate_session(self, token: str, now_ts: float | None = None) -> dict:
        s = self.sessions.get(token)
        now = time.time() if now_ts is None else now_ts
        if s is None or not s["active"] or now >= s["expires_at"]:
            raise PermissionError("Session invalid or expired")
        if self.devices[s["device_id"]]["revoked"]:
            raise PermissionError("Device revoked")
        return dict(s)

    def revoke_session(self, token: str) -> None:
        if token in self.sessions:
            self.sessions[token]["active"] = False

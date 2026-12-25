"""P080 manual takeover, agent pause & race-safe exclusive control lease.

Preserves backwards compatibility with `ControlHandoff` (P080) while adding
`ExclusiveControlLease` for real authenticated guest display/input arbitration:
  - Atomic threading.Lock state transitions (AGENT <-> HUMAN)
  - Short-lived per-viewer cryptographic tokens & lease IDs
  - Monotonic input sequence enforcement (rejects stale/replayed inputs)
  - Heartbeat expiry + fail-closed disconnect (releases held keys)
  - Emergency stop blocks BOTH agent and human input until explicit owner reset
  - Explicit owner confirmation required to return control from HUMAN -> AGENT
"""
from __future__ import annotations

import hmac
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any


@dataclass
class ControlHandoff:
    controller: str = "AGENT"
    agent_paused: bool = False

    def manual_takeover(self) -> None:
        self.controller = "HUMAN"
        self.agent_paused = True

    def assert_agent_may_act(self) -> None:
        if self.controller != "AGENT" or self.agent_paused:
            raise PermissionError("Agent action blocked: human holds manual control")

    def return_control_to_agent(self, owner_confirmed: bool = False) -> None:
        if not owner_confirmed:
            raise PermissionError("Explicit owner confirmation required to resume agent control")
        self.controller = "AGENT"
        self.agent_paused = False


class ExclusiveControlLease(ControlHandoff):
    """Race-safe exclusive server-side lease governing guest input & agent dispatch."""

    def __init__(self, workspace_id: str, default_ttl_s: float = 45.0):
        super().__init__(controller="AGENT", agent_paused=False)
        self.workspace_id = workspace_id
        self.default_ttl_s = float(default_ttl_s)
        self._lock = threading.Lock()
        self.epoch: int = 1
        self.lease_id: str = f"lease-{secrets.token_hex(8)}"
        self.viewer_token: str = ""
        self.holder: str = "agent"
        self.expires_at: float = 0.0
        self.last_input_seq: int = 0
        self.emergency_halted: bool = False
        self.held_keys: set[str] = set()
        self.rejected_agent_actions: int = 0
        self.rejected_human_inputs: int = 0
        self.last_disconnect_released_keys: list[str] = []

    def issue_viewer_token(self, ttl_s: float | None = None) -> dict[str, Any]:
        """Issue a short-lived read/observe viewer token for this exact workspace."""
        with self._lock:
            self.viewer_token = secrets.token_urlsafe(24)
            ttl = float(ttl_s or self.default_ttl_s)
            self.expires_at = time.monotonic() + ttl
            return {
                "workspace_id": self.workspace_id,
                "viewer_token": self.viewer_token,
                "lease_id": self.lease_id,
                "epoch": self.epoch,
                "controller": self.controller,
                "agent_paused": self.agent_paused,
                "ttl_s": ttl,
            }

    def verify_viewer_token(self, token: str) -> bool:
        with self._lock:
            if not self.viewer_token or not token:
                return False
            if self.expires_at > 0 and time.monotonic() > self.expires_at:
                return False
            return hmac.compare_digest(self.viewer_token, token)

    def manual_takeover(self, owner_id: str = "owner:local", ttl_s: float | None = None) -> dict[str, Any]:  # type: ignore[override]
        """Atomically revoke agent lease and grant exclusive HUMAN control."""
        with self._lock:
            if self.emergency_halted:
                raise PermissionError("Emergency stop active: takeover blocked until reset.")
            self.epoch += 1
            self.controller = "HUMAN"
            self.agent_paused = True
            self.holder = owner_id
            self.lease_id = f"lease-h-{self.epoch}-{secrets.token_hex(6)}"
            if not self.viewer_token:
                self.viewer_token = secrets.token_urlsafe(24)
            self.expires_at = time.monotonic() + float(ttl_s or self.default_ttl_s)
            self.last_input_seq = 0
            return {
                "workspace_id": self.workspace_id,
                "controller": self.controller,
                "lease_id": self.lease_id,
                "viewer_token": self.viewer_token,
                "epoch": self.epoch,
                "expires_in_s": round(max(0.0, self.expires_at - time.monotonic()), 1),
            }

    def return_control_to_agent(self, owner_confirmed: bool = False) -> dict[str, Any]:  # type: ignore[override]
        """Revoke HUMAN lease and return exclusive control to AGENT only after owner confirmation."""
        with self._lock:
            if not owner_confirmed:
                raise PermissionError("Explicit owner confirmation required to resume agent control")
            if self.emergency_halted:
                raise PermissionError("Emergency stop active: cannot return control until reset.")
            self.last_disconnect_released_keys = sorted(self.held_keys)
            self.held_keys.clear()
            self.epoch += 1
            self.controller = "AGENT"
            self.agent_paused = False
            self.holder = "agent"
            self.lease_id = f"lease-a-{self.epoch}-{secrets.token_hex(6)}"
            self.last_input_seq = 0
            return {
                "workspace_id": self.workspace_id,
                "controller": self.controller,
                "lease_id": self.lease_id,
                "epoch": self.epoch,
                "released_keys": list(self.last_disconnect_released_keys),
            }

    def assert_agent_may_act(self, expected_lease_id: str | None = None) -> None:
        with self._lock:
            if self.emergency_halted:
                self.rejected_agent_actions += 1
                raise PermissionError("Agent action blocked: emergency stop active")
            if self.controller != "AGENT" or self.agent_paused:
                self.rejected_agent_actions += 1
                raise PermissionError("Agent action blocked: human holds manual control")
            if expected_lease_id is not None and expected_lease_id != self.lease_id:
                self.rejected_agent_actions += 1
                raise PermissionError("Agent action blocked: stale agent lease")

    def validate_human_input(
        self,
        *,
        workspace_id: str,
        viewer_token: str,
        lease_id: str,
        seq: int,
        event_type: str = "",
        key: str = "",
    ) -> None:
        """Strictly validate every human keyboard/mouse/paste event before injecting into guest."""
        with self._lock:
            if workspace_id != self.workspace_id:
                self.rejected_human_inputs += 1
                raise PermissionError("Cross-workspace input rejected.")
            if self.emergency_halted:
                self.rejected_human_inputs += 1
                raise PermissionError("Input rejected: emergency stop active.")
            if not self.viewer_token or not viewer_token or not hmac.compare_digest(self.viewer_token, viewer_token):
                self.rejected_human_inputs += 1
                raise PermissionError("Input rejected: invalid viewer token.")
            if self.expires_at > 0 and time.monotonic() > self.expires_at:
                self.rejected_human_inputs += 1
                raise PermissionError("Input rejected: viewer lease expired.")
            if self.controller != "HUMAN":
                self.rejected_human_inputs += 1
                raise PermissionError("Input rejected: human does not hold control lease (click Take over).")
            if lease_id != self.lease_id:
                self.rejected_human_inputs += 1
                raise PermissionError("Input rejected: stale or mismatched lease_id.")
            if seq <= self.last_input_seq:
                self.rejected_human_inputs += 1
                raise PermissionError(f"Input rejected: stale sequence {seq} <= {self.last_input_seq}.")
            self.last_input_seq = seq
            # Track held keys so disconnect/emergency stop can release them fail-closed
            if event_type == "keyDown" and key:
                self.held_keys.add(key)
            elif event_type == "keyUp" and key:
                self.held_keys.discard(key)

    def heartbeat(self, viewer_token: str, ttl_s: float | None = None) -> dict[str, Any]:
        with self._lock:
            if not self.viewer_token or not hmac.compare_digest(self.viewer_token, viewer_token):
                raise PermissionError("Heartbeat rejected: invalid viewer token.")
            self.expires_at = time.monotonic() + float(ttl_s or self.default_ttl_s)
            return {
                "workspace_id": self.workspace_id,
                "controller": self.controller,
                "lease_id": self.lease_id,
                "expires_in_s": round(self.default_ttl_s, 1),
            }

    def fail_closed_disconnect(self) -> list[str]:
        """Release held keys and invalidate active viewer token on disconnect/timeout."""
        with self._lock:
            released = sorted(self.held_keys)
            self.held_keys.clear()
            self.last_disconnect_released_keys = released
            self.viewer_token = ""
            self.expires_at = 0.0
            self.last_input_seq = 0
            # Keep HUMAN paused if human held control — never silently let agent jump back in!
            if self.controller == "HUMAN":
                self.agent_paused = True
            return released

    def set_emergency_stop(self, halted: bool) -> None:
        with self._lock:
            self.emergency_halted = bool(halted)
            if halted:
                self.agent_paused = True
                self.last_disconnect_released_keys = sorted(self.held_keys)
                self.held_keys.clear()

    def status_dict(self) -> dict[str, Any]:
        with self._lock:
            now = time.monotonic()
            expired = self.expires_at > 0 and now > self.expires_at
            return {
                "workspace_id": self.workspace_id,
                "controller": self.controller,
                "agent_paused": self.agent_paused,
                "emergency_halted": self.emergency_halted,
                "epoch": self.epoch,
                "lease_id": self.lease_id,
                "viewer_active": bool(self.viewer_token) and not expired,
                "expires_in_s": round(max(0.0, self.expires_at - now), 1) if self.expires_at > 0 else 0.0,
                "last_input_seq": self.last_input_seq,
                "held_keys": sorted(self.held_keys),
                "rejected_agent_actions": self.rejected_agent_actions,
                "rejected_human_inputs": self.rejected_human_inputs,
            }

#!/usr/bin/env python3
"""P012 LAN/cross-network pairing and consent feasibility spike (local simulation only).

No public network listeners, port forwarding, or external relays are opened.
Real multi-device NAT traversal and 5-device pilot are deferred to P118-P134.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass, field


class PairingError(PermissionError):
    """Raised when pairing, consent, revocation, or task type checks fail."""


ALLOWED_TASK_TYPES = {"build_fixture", "run_tests", "probe_capacity"}


@dataclass
class PeerRecord:
    peer_id: str
    secret_key: bytes
    team_member: bool = False
    device_consent: bool = False
    revoked: bool = False
    owner_reserve_pct: int = 30


@dataclass
class PairingRegistry:
    peers: dict[str, PeerRecord] = field(default_factory=dict)

    def register(self, peer_id: str, team_member: bool = True, device_consent: bool = False) -> PeerRecord:
        rec = PeerRecord(peer_id=peer_id, secret_key=secrets.token_bytes(32), team_member=team_member, device_consent=device_consent)
        self.peers[peer_id] = rec
        return rec

    def revoke(self, peer_id: str) -> None:
        if peer_id in self.peers:
            self.peers[peer_id].revoked = True
            self.peers[peer_id].device_consent = False

    def verify_handshake(self, peer_id: str, nonce: bytes, signature: str, task_type: str) -> bool:
        rec = self.peers.get(peer_id)
        if rec is None or rec.revoked:
            raise PairingError(f"Peer {peer_id!r} unknown or revoked")
        if not rec.team_member:
            raise PairingError(f"Peer {peer_id!r} is not an approved team member")
        if not rec.device_consent:
            raise PairingError(f"Peer {peer_id!r} lacks separate device-owner consent")
        if task_type not in ALLOWED_TASK_TYPES:
            raise PairingError(f"Rejected disallowed task type {task_type!r} (no arbitrary remote shell)")
        expected = hmac.new(rec.secret_key, nonce, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise PairingError("Invalid handshake authentication signature")
        return True

    def classify_connectivity(self, same_lan: bool, direct_reachable: bool, relay_configured: bool) -> str:
        if same_lan:
            return "DIRECT_LAN_ENCRYPTED"
        if direct_reachable:
            return "DIRECT_OVERLAY_ENCRYPTED"
        if relay_configured:
            return "RELAY_FALLBACK_ENCRYPTED"
        return "UNREACHABLE_LOCAL_FALLBACK"

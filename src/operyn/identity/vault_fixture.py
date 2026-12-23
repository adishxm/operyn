#!/usr/bin/env python3
"""P023 credential vault interface, opaque references, and key rotation (FIXTURE ONLY).

IMPORTANT: Real secret storage requires OS-backed encryption (Windows DPAPI /
Credential Manager) and independent security review (P026/P142). This module
implements the reference/rotation contract using synthetic fixture keys only.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass, field


class VaultError(PermissionError):
    """Raised on unauthorized, missing, or tampered vault access."""


@dataclass
class FixtureVault:
    mode: str = "FIXTURE_SIMULATION_ONLY"
    keys: dict[str, bytes] = field(default_factory=dict)
    active_key_id: str = ""
    entries: dict[str, dict] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.active_key_id:
            self.rotate_key()

    def rotate_key(self) -> str:
        kid = f"k-{len(self.keys) + 1:03d}-{secrets.token_hex(3)}"
        self.keys[kid] = secrets.token_bytes(32)
        self.active_key_id = kid
        # Re-wrap existing entries under new key
        for ref, rec in list(self.entries.items()):
            plain = self._unwrap(rec)
            self.entries[ref] = self._wrap(plain, rec["scope"])
        return kid

    def _mask(self, key: bytes, nonce: bytes, length: int) -> bytes:
        out = bytearray()
        ctr = 0
        while len(out) < length:
            out.extend(hashlib.sha256(key + nonce + ctr.to_bytes(4, "big")).digest())
            ctr += 1
        return bytes(out[:length])

    def _wrap(self, plaintext: str, scope: str) -> dict:
        key = self.keys[self.active_key_id]
        nonce = secrets.token_bytes(16)
        raw = plaintext.encode("utf-8")
        ct = bytes(a ^ b for a, b in zip(raw, self._mask(key, nonce, len(raw))))
        tag = hmac.new(key, nonce + scope.encode("utf-8") + ct, hashlib.sha256).hexdigest()
        return {"key_id": self.active_key_id, "scope": scope, "nonce": base64.b64encode(nonce).decode(), "ct": base64.b64encode(ct).decode(), "tag": tag}

    def _unwrap(self, rec: dict) -> str:
        key = self.keys.get(rec["key_id"])
        if key is None:
            raise VaultError("Unknown vault key_id")
        nonce = base64.b64decode(rec["nonce"])
        ct = base64.b64decode(rec["ct"])
        expected = hmac.new(key, nonce + rec["scope"].encode("utf-8") + ct, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, rec["tag"]):
            raise VaultError("Vault entry integrity check failed")
        return bytes(a ^ b for a, b in zip(ct, self._mask(key, nonce, len(ct)))).decode("utf-8")

    def store(self, name: str, synthetic_secret: str, scope: str) -> str:
        ref = f"vault://{scope}/{name}"
        self.entries[ref] = self._wrap(synthetic_secret, scope)
        return ref

    def resolve(self, ref: str, caller_scope: str) -> str:
        rec = self.entries.get(ref)
        if rec is None:
            raise VaultError(f"Unknown vault ref: {ref}")
        if rec["scope"] != caller_scope:
            raise VaultError(f"Scope denied for {ref}")
        return self._unwrap(rec)

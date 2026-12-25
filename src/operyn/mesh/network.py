"""P118-P123 LAN/overlay pairing, authenticated keys, bandwidth & artifact sync (SIMULATION)."""
from __future__ import annotations
import hashlib, hmac, secrets
from dataclasses import dataclass, field

@dataclass
class MeshNetworkSim:
    devices: dict[str, dict] = field(default_factory=dict)
    def pair(self, device_id: str, consented: bool, transport: str = "lan") -> bytes:
        if not consented: raise PermissionError("Pairing requires explicit owner consent")
        if transport not in {"lan", "wired", "wifi", "overlay", "relay"}: raise ValueError("Invalid transport")
        key = secrets.token_bytes(32)
        self.devices[device_id] = {"key": key, "transport": transport, "online": True, "revoked": False}
        return key
    def auth_message(self, device_id: str, payload: bytes, mac: str) -> bool:
        d = self.devices.get(device_id)
        if not d or d["revoked"] or not d["online"]:
            raise PermissionError("Device offline, unknown, or revoked")
        exp = hmac.new(d["key"], payload, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(exp, mac): raise PermissionError("Invalid authenticated message MAC")
        return True
    def set_online(self, device_id: str, online: bool) -> None:
        self.devices[device_id]["online"] = online
    def revoke(self, device_id: str) -> None:
        self.devices[device_id]["revoked"] = True
        self.devices[device_id]["online"] = False

def choose_route(same_wifi: bool, wired: bool, direct_overlay: bool, relay_available: bool) -> str:
    if wired: return "WIRED_LAN"
    if same_wifi: return "WIFI_LAN"
    if direct_overlay: return "DIRECT_OVERLAY"
    if relay_available: return "ENCRYPTED_RELAY"
    return "OFFLINE_LOCAL"

def check_bandwidth_cap(bytes_to_send: int, cap_bytes: int, local_preferred: bool = True) -> dict:
    if bytes_to_send > cap_bytes: raise RuntimeError("Bandwidth limit exceeded")
    return {"allowed": True, "locality": "LOCAL_FIRST" if local_preferred else "REMOTE"}

def sync_artifact_verified(payload: bytes, expected_sha256: str) -> bool:
    actual = hashlib.sha256(payload).hexdigest()
    if actual != expected_sha256: raise ValueError("Artifact sync integrity mismatch")
    return True

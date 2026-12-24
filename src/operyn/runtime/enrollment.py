"""P073 authenticated desktop runner & local node enrollment."""
from __future__ import annotations
import hmac, secrets
from dataclasses import dataclass, field

@dataclass
class LocalNodeEnrollment:
    nodes: dict[str, dict] = field(default_factory=dict)
    def enroll(self, node_id: str, owner_id: str) -> str:
        if not node_id or node_id in self.nodes: raise ValueError(f"Invalid/duplicate node_id: {node_id!r}")
        token = secrets.token_hex(16)
        self.nodes[node_id] = {"owner_id": owner_id, "token": token, "active": True}
        return token
    def authenticate(self, node_id: str, token: str) -> bool:
        n = self.nodes.get(node_id)
        if not n or not n["active"] or not hmac.compare_digest(n["token"], token):
            raise PermissionError("Local node authentication failed")
        return True
    def revoke(self, node_id: str) -> None:
        if node_id in self.nodes: self.nodes[node_id]["active"] = False

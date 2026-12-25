"""P111-P116 team IDs, expiring invites, roles, separate device consent & revocation."""
from __future__ import annotations
import secrets
from dataclasses import dataclass, field

@dataclass
class TeamManager:
    teams: dict[str, dict] = field(default_factory=dict)
    invites: dict[str, dict] = field(default_factory=dict)
    audit: list[dict] = field(default_factory=list)

    def create_team(self, name: str, owner_id: str) -> str:
        tid = f"team-{secrets.token_hex(4)}"
        self.teams[tid] = {"name": name, "owner_id": owner_id, "members": {owner_id: "owner"}, "devices": {}, "pending": {}}
        self.audit.append({"action": "create_team", "team_id": tid, "actor": owner_id})
        return tid

    def create_invite(self, team_id: str, owner_id: str, ttl_s: float, now_ts: float) -> str:
        t = self.teams[team_id]
        if t["owner_id"] != owner_id: raise PermissionError("Only owner may invite")
        code = secrets.token_urlsafe(12)
        self.invites[code] = {"team_id": team_id, "expires_at": now_ts + ttl_s, "used": False}
        return code

    def request_join(self, code: str, user_id: str, now_ts: float) -> str:
        inv = self.invites.get(code)
        if not inv or inv["used"] or now_ts >= inv["expires_at"]:
            raise PermissionError("Invite invalid or expired")
        self.teams[inv["team_id"]]["pending"][user_id] = True
        inv["used"] = True
        return inv["team_id"]

    def approve_member(self, team_id: str, owner_id: str, user_id: str, role: str = "contributor") -> None:
        t = self.teams[team_id]
        if t["owner_id"] != owner_id: raise PermissionError("Only owner approves members")
        if user_id not in t["pending"]: raise ValueError("No pending join request")
        del t["pending"][user_id]
        t["members"][user_id] = role
        self.audit.append({"action": "approve_member", "team_id": team_id, "user_id": user_id, "role": role})

    def opt_in_device(self, team_id: str, user_id: str, device_id: str, reserve_pct: int = 30, consent: bool = False) -> None:
        if user_id not in self.teams[team_id]["members"]: raise PermissionError("Not a team member")
        if not consent: raise PermissionError("Device sharing requires separate explicit opt-in consent")
        self.teams[team_id]["devices"][device_id] = {"owner": user_id, "reserve_pct": reserve_pct, "active": True}
        self.audit.append({"action": "opt_in_device", "team_id": team_id, "device_id": device_id})

    def can_view_artifact(self, team_id: str, user_id: str, allowed_team_id: str) -> bool:
        return team_id == allowed_team_id and user_id in self.teams[team_id]["members"]

    def revoke_member(self, team_id: str, owner_id: str, user_id: str) -> None:
        t = self.teams[team_id]
        if t["owner_id"] != owner_id: raise PermissionError("Only owner may revoke")
        t["members"].pop(user_id, None)
        for d in t["devices"].values():
            if d["owner"] == user_id: d["active"] = False
        self.audit.append({"action": "revoke_member", "team_id": team_id, "user_id": user_id})

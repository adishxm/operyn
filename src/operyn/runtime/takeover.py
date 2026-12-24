"""P080 manual takeover, agent pause & deterministic control handoff."""
from __future__ import annotations
from dataclasses import dataclass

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

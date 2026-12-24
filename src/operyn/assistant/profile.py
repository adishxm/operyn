"""P088 persistent personal assistant identity & cross-project sessions."""
from __future__ import annotations
from dataclasses import dataclass, field

@dataclass
class AssistantProfile:
    user_id: str
    assistant_name: str = "Operyn"
    projects: list[str] = field(default_factory=list)
    def attach_project(self, project_id: str) -> None:
        if project_id not in self.projects: self.projects.append(project_id)

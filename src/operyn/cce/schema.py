#!/usr/bin/env python3
"""P027 canonical conversation, specification, and task state schemas."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field

VALID_TASK_STATES = {"PENDING", "READY", "RUNNING", "PAUSED", "DONE", "FAILED", "CANCELLED"}
VALID_ROLES = {"user", "assistant", "system", "tool"}


@dataclass
class ConversationRecord:
    msg_id: str
    project_id: str
    role: str
    content: str
    provenance: str
    seq: int

    def validate(self) -> None:
        if not self.msg_id or not self.project_id:
            raise ValueError("msg_id and project_id required")
        if self.role not in VALID_ROLES:
            raise ValueError(f"Invalid role: {self.role!r}")
        if self.seq < 0:
            raise ValueError("seq must be >= 0")


@dataclass
class SpecRecord:
    spec_id: str
    project_id: str
    version: int
    title: str
    acceptance_ids: list[str]
    constraints: list[str] = field(default_factory=list)

    def validate(self) -> None:
        if not self.spec_id or self.version < 1 or not self.acceptance_ids:
            raise ValueError("Spec requires id, version>=1, and non-empty acceptance_ids")


@dataclass
class TaskStateRecord:
    task_id: str
    project_id: str
    title: str
    status: str
    owner: str
    dependencies: list[str] = field(default_factory=list)

    def validate(self) -> None:
        if not self.task_id or not self.owner:
            raise ValueError("Task requires task_id and owner")
        if self.status not in VALID_TASK_STATES:
            raise ValueError(f"Invalid task status: {self.status!r}")
        if self.task_id in self.dependencies:
            raise ValueError("Task cannot depend on itself")

    def canonical_hash(self) -> str:
        self.validate()
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()

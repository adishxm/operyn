#!/usr/bin/env python3
"""Honest test evidence binding & source-tree verification (fixes false PASS defects).

Every verification claim MUST be backed by an executed command bound to:
  - project_id, task_id, plan_id, plan_revision, attempt
  - worker_id, branch, commit_sha
  - deterministic source_tree_hash (SHA-256 of all project source files)
  - exact command_argv, exit_code (None when unexecuted), skipped_count
  - stdout_sha256, stderr_sha256, duration_ms, created_at

Missing or unexecuted verification yields status="NOT_VERIFIED" (NEVER exit_code=0 / PASS).
Stale or mismatched evidence is deterministically rejected.
"""
from __future__ import annotations

import hashlib
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

IGNORE_DIRS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".venv",
    "venv",
    "node_modules",
    ".operyn_worktrees",
}


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def compute_source_tree_hash(root: Path, ignore_dirs: set[str] | None = None) -> str:
    """Compute a deterministic SHA-256 hash over relative paths and file bytes."""
    rp = Path(root).resolve()
    if not rp.is_dir():
        return hashlib.sha256(b"MISSING_ROOT").hexdigest()
    skip = ignore_dirs if ignore_dirs is not None else IGNORE_DIRS
    h = hashlib.sha256()
    entries: list[Path] = []
    for p in rp.rglob("*"):
        if not p.is_file():
            continue
        rel_parts = p.relative_to(rp).parts
        if any(part in skip for part in rel_parts):
            continue
        entries.append(p)
    entries.sort(key=lambda x: x.relative_to(rp).as_posix())
    for p in entries:
        rel = p.relative_to(rp).as_posix()
        h.update(rel.encode("utf-8"))
        h.update(b"\x00")
        try:
            data = p.read_bytes()
        except OSError:
            data = b"<UNREADABLE>"
        h.update(hashlib.sha256(data).hexdigest().encode("ascii"))
        h.update(b"\n")
    return h.hexdigest()


def parse_skipped_count(output: str) -> int:
    """Conservatively count skipped tests reported by unittest / pytest output."""
    import re
    total = 0
    # unittest format: "OK (skipped=2)" or "FAILED (failures=1, skipped=3)"
    for m in re.finditer(r"\bskipped=(\d+)\b", output):
        total += int(m.group(1))
    # pytest format: "2 skipped"
    for m in re.finditer(r"\b(\d+)\s+skipped\b", output, re.IGNORECASE):
        total += int(m.group(1))
    return total


@dataclass
class EvidenceRecord:
    evidence_id: str
    project_id: str
    task_id: str
    plan_id: str
    plan_revision: int
    attempt: int
    worker_id: str
    branch: str
    commit_sha: str
    source_tree_hash: str
    command_argv: list[str]
    exit_code: int | None
    status: str  # "PASS" | "FAIL" | "NOT_VERIFIED" | "TIMEOUT" | "DENIED"
    stdout_sha256: str
    stderr_sha256: str
    stdout_preview: str
    stderr_preview: str
    skipped_count: int
    duration_ms: float
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "EvidenceRecord":
        return cls(
            evidence_id=str(d["evidence_id"]),
            project_id=str(d["project_id"]),
            task_id=str(d["task_id"]),
            plan_id=str(d["plan_id"]),
            plan_revision=int(d["plan_revision"]),
            attempt=int(d["attempt"]),
            worker_id=str(d["worker_id"]),
            branch=str(d["branch"]),
            commit_sha=str(d.get("commit_sha", "")),
            source_tree_hash=str(d["source_tree_hash"]),
            command_argv=list(d.get("command_argv", [])),
            exit_code=int(d["exit_code"]) if d.get("exit_code") is not None else None,
            status=str(d["status"]),
            stdout_sha256=str(d.get("stdout_sha256", "")),
            stderr_sha256=str(d.get("stderr_sha256", "")),
            stdout_preview=str(d.get("stdout_preview", "")),
            stderr_preview=str(d.get("stderr_preview", "")),
            skipped_count=int(d.get("skipped_count", 0)),
            duration_ms=float(d.get("duration_ms", 0.0)),
            created_at=str(d.get("created_at", "")),
        )


def make_not_verified_evidence(
    *,
    project_id: str,
    task_id: str,
    plan_id: str,
    plan_revision: int,
    attempt: int,
    worker_id: str,
    branch: str,
    commit_sha: str,
    source_tree_hash: str,
    reason: str,
) -> EvidenceRecord:
    """Create an explicit NOT_VERIFIED record when no tests were executed."""
    msg = f"NOT_VERIFIED: {reason}"
    return EvidenceRecord(
        evidence_id=f"ev-{uuid.uuid4().hex[:10]}",
        project_id=project_id,
        task_id=task_id,
        plan_id=plan_id,
        plan_revision=plan_revision,
        attempt=attempt,
        worker_id=worker_id,
        branch=branch,
        commit_sha=commit_sha,
        source_tree_hash=source_tree_hash,
        command_argv=[],
        exit_code=None,
        status="NOT_VERIFIED",
        stdout_sha256="",
        stderr_sha256=hashlib.sha256(msg.encode("utf-8")).hexdigest(),
        stdout_preview="",
        stderr_preview=msg[:2000],
        skipped_count=0,
        duration_ms=0.0,
        created_at=_now_iso(),
    )


def make_command_evidence(
    *,
    project_id: str,
    task_id: str,
    plan_id: str,
    plan_revision: int,
    attempt: int,
    worker_id: str,
    branch: str,
    commit_sha: str,
    source_tree_hash: str,
    command_argv: list[str],
    exit_code: int,
    stdout: str,
    stderr: str,
    stdout_sha256: str,
    stderr_sha256: str,
    duration_ms: float,
    timed_out: bool = False,
    denied: bool = False,
) -> EvidenceRecord:
    """Create evidence strictly from an actually executed command result."""
    skipped = parse_skipped_count(stdout + "\n" + stderr)
    if denied:
        status = "DENIED"
    elif timed_out:
        status = "TIMEOUT"
    elif exit_code == 0 and skipped == 0:
        status = "PASS"
    else:
        status = "FAIL"
    return EvidenceRecord(
        evidence_id=f"ev-{uuid.uuid4().hex[:10]}",
        project_id=project_id,
        task_id=task_id,
        plan_id=plan_id,
        plan_revision=plan_revision,
        attempt=attempt,
        worker_id=worker_id,
        branch=branch,
        commit_sha=commit_sha,
        source_tree_hash=source_tree_hash,
        command_argv=list(command_argv),
        exit_code=exit_code,
        status=status,
        stdout_sha256=stdout_sha256,
        stderr_sha256=stderr_sha256,
        stdout_preview=stdout[-2500:],
        stderr_preview=stderr[-2500:],
        skipped_count=skipped,
        duration_ms=round(duration_ms, 1),
        created_at=_now_iso(),
    )


def validate_evidence_for_gate(
    evidence: EvidenceRecord | dict[str, Any] | None,
    *,
    expected_project_id: str,
    expected_plan_id: str,
    expected_plan_revision: int,
    expected_source_tree_hash: str,
    expected_commit_sha: str | None = None,
) -> tuple[bool, str]:
    """Strictly verify evidence binding. Rejects missing, NOT_VERIFIED, stale, skipped, or mismatched records."""
    if evidence is None:
        return False, "NOT_VERIFIED: no test evidence exists for this project/plan"
    ev = evidence if isinstance(evidence, EvidenceRecord) else EvidenceRecord.from_dict(evidence)
    if ev.status == "NOT_VERIFIED" or ev.exit_code is None or not ev.command_argv:
        return False, f"NOT_VERIFIED: no executable test command verified ({ev.stderr_preview or ev.status})"
    if ev.project_id != expected_project_id:
        return False, f"STALE_OR_MISMATCHED: project_id mismatch ({ev.project_id} != {expected_project_id})"
    if ev.plan_id != expected_plan_id:
        return False, f"STALE_OR_MISMATCHED: plan_id mismatch ({ev.plan_id} != {expected_plan_id})"
    if ev.plan_revision != expected_plan_revision:
        return False, f"STALE_OR_MISMATCHED: plan_revision mismatch (rev {ev.plan_revision} != rev {expected_plan_revision})"
    if ev.source_tree_hash != expected_source_tree_hash:
        return False, f"STALE_OR_MISMATCHED: source_tree_hash changed since verification"
    if expected_commit_sha and ev.commit_sha and ev.commit_sha != expected_commit_sha:
        return False, f"STALE_OR_MISMATCHED: commit_sha mismatch ({ev.commit_sha[:10]} != {expected_commit_sha[:10]})"
    if ev.exit_code != 0:
        return False, f"FAIL: test command exited {ev.exit_code} ({ev.status})"
    if ev.skipped_count > 0:
        return False, f"FAIL: {ev.skipped_count} skipped test(s) forbidden by zero-skip gate"
    if ev.status != "PASS":
        return False, f"FAIL: evidence status is {ev.status}"
    return True, f"VERIFIED: exit_code=0 tree={ev.source_tree_hash[:12]} cmd={' '.join(ev.command_argv[:4])}"

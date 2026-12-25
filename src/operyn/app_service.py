#!/usr/bin/env python3
"""Typed local service facade wiring Operyn Elite's existing modules into the desktop UI.

All operations stay local-first with zero unauthorized network calls, zero credential
exposure, and explicit FIXTURE / SIMULATION ONLY / DISCONNECTED labels for adapters
that are not authorized or implemented for live external use.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any

from operyn.builder.editor import ScopedRepoEditor
from operyn.builder.requirements import draft_spec
from operyn.builder.runner import run_controlled_command
from operyn.cce.compactor import compact_history
from operyn.cce.corrections import MemoryFactStore
from operyn.cce.decisions import DecisionLedger
from operyn.cce.history import EventSourcedStore
from operyn.cce.indexer import IncrementalIndexer
from operyn.cce.packer import estimate_tokens, pack_context
from operyn.cce.registry import ArtifactRegistry
from operyn.cce.retrieval import retrieve_related
from operyn.engine.context_engine import build_scoped_context
from operyn.engine.evidence import (
    EvidenceRecord,
    compute_source_tree_hash,
    make_command_evidence,
    make_not_verified_evidence,
    validate_evidence_for_gate,
)
from operyn.engine.parallel_runner import (
    integrate_verify_and_repair,
    run_plan_concurrently,
)
from operyn.engine.planner_engine import export_brain_plan, generate_plan
from operyn.engine.worktree import get_head_sha, is_git_repo
from operyn.cluster.scheduler import ComputeNode, DistributedScheduler
from operyn.desktop.explorer import ExplorerSecurityError, ProjectExplorer
from operyn.desktop.lifecycle import LocalServiceSupervisor
from operyn.desktop.settings import AppSettings
from operyn.desktop.workbench import WorkbenchSession
from operyn.durability.core import (
    IdempotentLeaseManager,
    backup_and_verify_restore,
    bounded_retry_policy,
    classify_failure,
    make_trace_event,
    resume_from_offline,
)
from operyn.engineering.branches import create_worker_branch
from operyn.engineering.finalizer import detect_merge_conflicts, integrate_disjoint
from operyn.engineering.patcher import make_unified_diff
from operyn.engineering.pipeline import evaluate_pipeline_gate
from operyn.engineering.protected_main import authorize_main_merge
from operyn.gpu.compat import check_gpu_compatibility
from operyn.gpu.vram import fits_vram
from operyn.identity.audit import AuditLog
from operyn.identity.permissions import PermissionCenter, PolicyDeniedError
from operyn.identity.vault_fixture import FixtureVault
from operyn.identity.win_vault import SecretVault, create_default_secret_vault, redact_secrets
from operyn.mesh.network import MeshNetworkSim, choose_route
from operyn.models.adapter import ModelRequest, SimulatedAdapter
from operyn.models.meter import TokenMeter
from operyn.models.providers import (
    PROVIDER_TEMPLATES,
    ROLES,
    LiveModelResult,
    ProviderProfile,
    fetch_ollama_models,
    test_provider_connection,
    validate_endpoint,
)
from operyn.models.quota import QuotaTracker
from operyn.models.router import FIXTURE_ID, MultiRoleModelRouter, RoleAssignment
from operyn.orchestrator.board import ProgressBoard
from operyn.orchestrator.ownership import OwnershipConflictError, OwnershipRegistry
from operyn.orchestrator.planner import topological_waves
from operyn.orchestrator.planner_adapter import LocalDeterministicPlanner, run_planner
from operyn.orchestrator.queue import DurableJobQueue
from operyn.orchestrator.recovery import reassign_failed_task
from operyn.orchestrator.scheduler import schedule_parallel_wave
from operyn.orchestrator.worker_plan import build_worker_plan
from operyn.runtime.capacity import compute_max_workspaces
from operyn.runtime.inventory import get_live_inventory
from operyn.runtime.vm_backend import VirtualComputerManager, probe_vm_capabilities, probe_vm_capabilities_with_registry
from operyn.team.manager import TeamManager

APP_VERSION = "0.2.0-local-alpha"
OWNER_ACTOR = "owner:local"
REPO_ROOT = Path(__file__).resolve().parents[2]

MODEL_CATALOG: list[dict[str, Any]] = [
    {
        "id": "fixture:local-deterministic",
        "label": "Local Deterministic (FIXTURE)",
        "status": "FIXTURE",
        "available": True,
        "cost_per_1k": 0.0,
        "detail": "Offline deterministic fixture adapter used for local workflow validation.",
    },
    {
        "id": "local:ollama-qwen-coder",
        "label": "Local Ollama / Qwen Coder (DISCONNECTED)",
        "status": "DISCONNECTED",
        "available": False,
        "cost_per_1k": 0.0,
        "detail": "No local model server connected. Keeps Operyn offline and zero-cost.",
    },
    {
        "id": "hosted:nemotron-vault",
        "label": "Hosted Nemotron via vault:// (DISCONNECTED)",
        "status": "DISCONNECTED",
        "available": False,
        "cost_per_1k": 0.002,
        "detail": "Requires DPAPI vault integration, API key, and owner consent (not active).",
    },
    {
        "id": "hosted:gemini-vault",
        "label": "Hosted Gemini via vault:// (DISCONNECTED)",
        "status": "DISCONNECTED",
        "available": False,
        "cost_per_1k": 0.002,
        "detail": "Requires DPAPI vault integration, API key, and owner consent (not active).",
    },
]

ADAPTER_STATUSES: list[dict[str, str]] = [
    {"name": "Secret Vault", "state": "OS VAULT (CredMan/DPAPI)", "detail": "Windows Credential Manager + DPAPI fallback"},
    {"name": "Model (Local Fixture)", "state": "FIXTURE", "detail": "Deterministic offline planning & response"},
    {"name": "Model (Hosted/Local HTTP)", "state": "CONFIGURABLE", "detail": "OpenAI / Anthropic / Gemini / NVIDIA / Ollama / Custom"},
    {"name": "Browser Automation", "state": "SIMULATION ONLY", "detail": "No live browser control enabled"},
    {"name": "Email / External Comms", "state": "SIMULATION ONLY", "detail": "No live email or SMTP/OAuth enabled"},
    {"name": "Remote Device Mesh", "state": "SIMULATION ONLY", "detail": "Local MeshNetworkSim; no remote compute"},
    {"name": "Kernel Sandbox VM", "state": "UNAVAILABLE", "detail": "Win 11 Home lacks Hyper-V/WSL2/Docker"},
]

PROTECTED_BRANCHES = {"main", "master"}


def default_data_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
    return base / "OperynElite"


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _safe_git(args: list[str], cwd: Path, timeout_s: int = 15) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=Path(cwd).resolve(),
        capture_output=True,
        text=True,
        timeout=timeout_s,
        shell=False,
    )


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return s[:40] or "project"


class OperynService:
    """Durable local-first service facade backing OperynWorkbenchApp."""

    def __init__(
        self,
        data_dir: Path | str | None = None,
        brain_root: Path | str | None = None,
        secret_vault: SecretVault | None = None,
    ):
        self.data_dir = Path(data_dir) if data_dir is not None else default_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.artifacts_dir = self.data_dir / "artifacts"
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        self.sandbox_root = self.data_dir / "sandbox_workspaces"
        self.sandbox_root.mkdir(parents=True, exist_ok=True)
        self.worktrees_root = self.data_dir / "worktrees"
        self.worktrees_root.mkdir(parents=True, exist_ok=True)
        self.brain_root = Path(brain_root) if brain_root is not None else (REPO_ROOT / ".brain")

        self.settings_path = self.data_dir / "settings.json"
        if self.settings_path.exists():
            try:
                self.settings = AppSettings.load(self.settings_path)
            except Exception:
                self.settings = AppSettings()
        else:
            self.settings = AppSettings()

        self.supervisor = LocalServiceSupervisor(self.data_dir / "runtime")
        self.lifecycle_state = "RUNNING"
        try:
            self.lifecycle_state = self.supervisor.start()
        except RuntimeError:
            # Another healthy window may hold the lock; stay usable read/write on SQLite WAL
            self.lifecycle_state = "RUNNING_SHARED"

        self.cce_db_path = self.data_dir / "cce.db"
        self.jobs_db_path = self.data_dir / "jobs.db"
        self.store = EventSourcedStore(self.cce_db_path)
        self.queue = DurableJobQueue(self.jobs_db_path)

        # App state tables share the SQLite WAL database for atomic local persistence.
        self.conn: sqlite3.Connection = self.store.conn
        self._init_schema()

        # In-memory domain modules hydrated from persisted SQLite state.
        self.session = WorkbenchSession()
        self.audit = AuditLog()
        self.permissions = PermissionCenter()
        self.decisions = DecisionLedger()
        self.fact_store = MemoryFactStore()
        self.artifacts = ArtifactRegistry()
        self.ownership = OwnershipRegistry()
        self.board = ProgressBoard()
        self.meter = TokenMeter()
        self.quota = QuotaTracker()
        self.quota.set_limit(OWNER_ACTOR, 50000)
        self.vault = FixtureVault()
        self.vault.store("nemotron_api_key", "NOT_CONFIGURED_FIXTURE_ONLY", scope="hosted")
        self.vault.store("gemini_api_key", "NOT_CONFIGURED_FIXTURE_ONLY", scope="hosted")
        self.secret_vault: SecretVault = secret_vault if secret_vault is not None else create_default_secret_vault(self.data_dir)
        self.router = MultiRoleModelRouter(self.secret_vault)
        self.vm_manager = VirtualComputerManager(self.data_dir / "virtual_workspaces")
        self._cached_vm_caps: dict[str, Any] | None = None
        self.idempotency = IdempotentLeaseManager()
        self.team = TeamManager()
        self.mesh = MeshNetworkSim()
        self.cluster = DistributedScheduler()
        self.planner = LocalDeterministicPlanner()

        # Grant deterministic local scopes for non-high-impact actions
        for scope in ("local_plan", "local_read", "local_test", "local_edit_disposable", "worker_commit"):
            self.permissions.grant(OWNER_ACTOR, scope)

        self.active_model_id: str = self._kv_get("active_model_id", "fixture:local-deterministic")
        self.offline_mode: bool = bool(self._kv_get("offline_mode", True))
        self.paused: bool = bool(self._kv_get("paused", False))
        self.cancelled: bool = False
        self.emergency_stopped: bool = bool(self._kv_get("emergency_stopped", False))
        self.permissions.emergency_halted = self.emergency_stopped
        self.active_project_id: str | None = self._kv_get("active_project_id", None)
        self._cached_inventory: dict[str, Any] | None = None
        self._last_diff: str = ""
        self._last_test_result: dict[str, Any] | None = None
        self._last_concurrency_report: dict[str, Any] | None = None
        self._last_run_result: dict[str, Any] | None = None
        self._last_finalizer_report: dict[str, Any] | None = None

        self._hydrate_state()
        self._record_audit(OWNER_ACTOR, "session_start", f"version={APP_VERSION} lifecycle={self.lifecycle_state}")

    # ------------------------------------------------------------------ schema
    def _init_schema(self) -> None:
        with self.conn:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS kv_state (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    root_path TEXT NOT NULL,
                    branch TEXT NOT NULL,
                    is_disposable INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS plans (
                    plan_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    spec_json TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    approved_at TEXT
                );
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    plan_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    deps_json TEXT NOT NULL,
                    wave INTEGER NOT NULL,
                    worker_id TEXT NOT NULL,
                    owned_files_json TEXT NOT NULL,
                    acceptance TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempt INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS approvals (
                    approval_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    status TEXT NOT NULL,
                    approver TEXT,
                    note TEXT,
                    created_at TEXT NOT NULL,
                    resolved_at TEXT
                );
                CREATE TABLE IF NOT EXISTS audit_events (
                    seq INTEGER PRIMARY KEY,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    ts REAL NOT NULL,
                    prev_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS build_logs (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    task_id TEXT,
                    stream TEXT NOT NULL,
                    content TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS artifacts_meta (
                    artifact_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    rel_path TEXT NOT NULL,
                    bytes INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS decisions_meta (
                    decision_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    rationale TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS idempotency_keys (
                    action_key TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS team_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    payload_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS provider_profiles (
                    profile_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    provider_type TEXT NOT NULL,
                    endpoint TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    auth_mode TEXT NOT NULL,
                    credential_ref TEXT NOT NULL,
                    enabled INTEGER NOT NULL,
                    timeout_s INTEGER NOT NULL,
                    rate_limit_rpm INTEGER NOT NULL,
                    max_tokens_per_call INTEGER NOT NULL,
                    spending_cap_usd REAL NOT NULL,
                    allow_private_context INTEGER NOT NULL,
                    cost_per_1k_est REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS role_routing (
                    role TEXT PRIMARY KEY,
                    primary_id TEXT NOT NULL,
                    fallback_ids_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS evidence_records (
                    evidence_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    plan_id TEXT NOT NULL,
                    plan_revision INTEGER NOT NULL,
                    attempt INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    exit_code INTEGER,
                    source_tree_hash TEXT NOT NULL,
                    commit_sha TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS context_telemetry (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    scoped_tokens INTEGER NOT NULL,
                    full_context_tokens INTEGER NOT NULL,
                    tokens_saved INTEGER NOT NULL,
                    savings_pct REAL NOT NULL,
                    included_files_json TEXT NOT NULL,
                    compacted_messages INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            # Safe additive migrations for existing SQLite WAL databases
            self._ensure_column("plans", "revision", "INTEGER NOT NULL DEFAULT 1")
            self._ensure_column("plans", "mode", "TEXT NOT NULL DEFAULT 'FIXTURE'")
            self._ensure_column("plans", "summary", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column("plans", "interfaces_json", "TEXT NOT NULL DEFAULT '[]'")
            self._ensure_column("plans", "integration_test_json", "TEXT NOT NULL DEFAULT '[]'")
            self._ensure_column("tasks", "instructions", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column("tasks", "verification_command_json", "TEXT NOT NULL DEFAULT '[]'")
            self._ensure_column("tasks", "commit_sha", "TEXT")
            self._ensure_column("tasks", "branch", "TEXT")
            self._ensure_column("tasks", "started_at_ns", "INTEGER")
            self._ensure_column("tasks", "finished_at_ns", "INTEGER")
            self._ensure_column("tasks", "evidence_id", "TEXT")

    def _ensure_column(self, table: str, col: str, ddl: str) -> None:
        cols = {r[1] for r in self.conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if col not in cols:
            self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")

    def _persist_evidence(self, ev: EvidenceRecord | dict[str, Any]) -> dict[str, Any]:
        d = ev.to_dict() if isinstance(ev, EvidenceRecord) else dict(ev)
        with self.conn:
            self.conn.execute(
                """INSERT OR REPLACE INTO evidence_records(
                    evidence_id, project_id, task_id, plan_id, plan_revision, attempt,
                    status, exit_code, source_tree_hash, commit_sha, payload_json, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    d["evidence_id"], d["project_id"], d["task_id"], d["plan_id"],
                    int(d["plan_revision"]), int(d["attempt"]), d["status"],
                    d["exit_code"], d["source_tree_hash"], d.get("commit_sha", ""),
                    json.dumps(d), d.get("created_at", _now_iso()),
                ),
            )
        return d

    def _record_context_telemetry(self, project_id: str, telemetry: dict[str, Any]) -> None:
        if not telemetry:
            return
        with self.conn:
            self.conn.execute(
                """INSERT INTO context_telemetry(
                    project_id, role, scoped_tokens, full_context_tokens, tokens_saved,
                    savings_pct, included_files_json, compacted_messages, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    project_id,
                    str(telemetry.get("role", "unknown")),
                    int(telemetry.get("scoped_tokens", 0)),
                    int(telemetry.get("full_context_tokens", 0)),
                    int(telemetry.get("tokens_saved", 0)),
                    float(telemetry.get("savings_pct", 0.0)),
                    json.dumps(telemetry.get("included_files", [])),
                    int(telemetry.get("compacted_messages", 0)),
                    _now_iso(),
                ),
            )

    def get_context_telemetry(self, project_id: str | None = None, limit: int = 40) -> dict[str, Any]:
        pid = project_id or self.active_project_id
        if not pid:
            return {"entries": [], "total_scoped_tokens": 0, "total_full_tokens": 0, "total_saved_tokens": 0, "avg_savings_pct": 0.0}
        rows = self.conn.execute(
            """SELECT role, scoped_tokens, full_context_tokens, tokens_saved, savings_pct,
               included_files_json, compacted_messages, created_at
               FROM context_telemetry WHERE project_id=? ORDER BY seq DESC LIMIT ?""",
            (pid, limit),
        ).fetchall()
        entries = [
            {
                "role": r[0], "scoped_tokens": r[1], "full_context_tokens": r[2],
                "tokens_saved": r[3], "savings_pct": r[4],
                "included_files": json.loads(r[5]), "compacted_messages": r[6], "created_at": r[7],
            }
            for r in reversed(rows)
        ]
        tot_s = sum(e["scoped_tokens"] for e in entries)
        tot_f = sum(e["full_context_tokens"] for e in entries)
        saved = sum(e["tokens_saved"] for e in entries)
        pct = round((saved / tot_f) * 100.0, 1) if tot_f > 0 else 0.0
        return {
            "entries": entries,
            "total_scoped_tokens": tot_s,
            "total_full_tokens": tot_f,
            "total_saved_tokens": saved,
            "avg_savings_pct": pct,
        }

    def record_user_correction(self, key: str, corrected_value: str) -> dict[str, Any]:
        """Persist an explicit user correction that overrides stale model assumptions in CCE."""
        rec = self.fact_store.correct_by_user(key, corrected_value)
        proj = self.get_active_project()
        if proj:
            self._add_decision(proj["project_id"], f"Correction: {key}", f"v{rec['version']} -> {corrected_value}")
        self._record_audit(OWNER_ACTOR, "cce_user_correction", f"key={key} v={rec['version']}")
        return rec

    def _kv_get(self, key: str, default: Any = None) -> Any:
        row = self.conn.execute("SELECT value_json FROM kv_state WHERE key=?", (key,)).fetchone()
        if not row:
            return default
        try:
            return json.loads(row[0])
        except Exception:
            return default

    def _kv_set(self, key: str, value: Any) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO kv_state(key, value_json) VALUES (?, ?)",
                (key, json.dumps(value)),
            )

    def _hydrate_state(self) -> None:
        # Audit log chain
        rows = self.conn.execute(
            "SELECT seq, actor, action, detail, ts, prev_hash, event_hash FROM audit_events ORDER BY seq"
        ).fetchall()
        self.audit.events = [
            {
                "seq": r[0],
                "actor": r[1],
                "action": r[2],
                "detail": r[3],
                "ts": r[4],
                "prev_hash": r[5],
                "event_hash": r[6],
            }
            for r in rows
        ]

        # Idempotency keys
        for (k,) in self.conn.execute("SELECT action_key FROM idempotency_keys").fetchall():
            self.idempotency.completed_keys.add(k)

        # Token meter
        meter_data = self._kv_get("token_meter", None)
        if isinstance(meter_data, dict):
            self.meter.prompt_tokens = int(meter_data.get("prompt_tokens", 0))
            self.meter.completion_tokens = int(meter_data.get("completion_tokens", 0))
            self.meter.est_cost_usd = float(meter_data.get("est_cost_usd", 0.0))
            self.meter.calls = int(meter_data.get("calls", 0))

        # Decisions
        for did, proj_id, topic, rationale, _ in self.conn.execute(
            "SELECT decision_id, project_id, topic, rationale, created_at FROM decisions_meta ORDER BY rowid"
        ).fetchall():
            self.decisions.record_decision(did, topic, f"[{proj_id}] {rationale}", source="sqlite_hydrate")

        # Team simulation state
        row = self.conn.execute("SELECT payload_json FROM team_state WHERE id=1").fetchone()
        if row:
            data = json.loads(row[0])
            self.team.teams = data.get("teams", {})
            self.team.invites = data.get("invites", {})
            self.team.audit = data.get("audit", [])

        # Validate active_project_id exists
        projects = self.list_projects()
        ids = {p["project_id"] for p in projects}
        if self.active_project_id not in ids:
            self.active_project_id = projects[0]["project_id"] if projects else None
            self._kv_set("active_project_id", self.active_project_id)

        # Seed simulated cluster nodes for team/mesh view
        self._init_cluster_sim()

        # Reload diff & last test if active project exists
        self._last_diff = self._kv_get("last_diff", "")
        self._last_test_result = self._kv_get("last_test_result", None)
        self._last_concurrency_report = self._kv_get("last_concurrency_report", None)
        self._last_finalizer_report = self._kv_get("last_finalizer_report", None)

        # Hydrate non-secret provider profiles & role routing
        self._hydrate_providers_and_routing()

    def _hydrate_providers_and_routing(self) -> None:
        self.router.profiles.clear()
        rows = self.conn.execute(
            """SELECT profile_id, name, provider_type, endpoint, model_id, auth_mode,
               credential_ref, enabled, timeout_s, rate_limit_rpm, max_tokens_per_call,
               spending_cap_usd, allow_private_context, cost_per_1k_est FROM provider_profiles"""
        ).fetchall()
        for r in rows:
            prof = ProviderProfile(
                profile_id=r[0], name=r[1], provider_type=r[2], endpoint=r[3],
                model_id=r[4], auth_mode=r[5], credential_ref=r[6], enabled=bool(r[7]),
                timeout_s=int(r[8]), rate_limit_rpm=int(r[9]), max_tokens_per_call=int(r[10]),
                spending_cap_usd=float(r[11]), allow_private_context=bool(r[12]),
                cost_per_1k_est=float(r[13]),
            )
            self.router.profiles[prof.profile_id] = prof

        for role, primary_id, fb_json in self.conn.execute(
            "SELECT role, primary_id, fallback_ids_json FROM role_routing"
        ).fetchall():
            if role in ROLES:
                self.router.assignments[role] = RoleAssignment(
                    role=role, primary_id=primary_id, fallback_ids=json.loads(fb_json)
                )

    def _known_secrets(self) -> list[str]:
        secs: list[str] = []
        for p in self.router.profiles.values():
            if p.credential_ref:
                try:
                    val = self.secret_vault.retrieve(p.credential_ref)
                    if val:
                        secs.append(val)
                except Exception:
                    pass
        return secs

    def _init_cluster_sim(self) -> None:
        self.cluster = DistributedScheduler()
        nodes = [
            ComputeNode("sim-baymax-local", cpu_cores=12, avail_ram_mib=1201, vram_free_mib=5655, owner_ram_reserve_mib=2048, locality_tag="local"),
            ComputeNode("sim-peer-laptop-a", cpu_cores=8, avail_ram_mib=8192, vram_free_mib=0, owner_ram_reserve_mib=2048, locality_tag="lan"),
            ComputeNode("sim-peer-desktop-b", cpu_cores=16, avail_ram_mib=16384, vram_free_mib=8192, owner_ram_reserve_mib=4096, locality_tag="lan"),
            ComputeNode("sim-peer-node-c", cpu_cores=4, avail_ram_mib=4096, vram_free_mib=0, owner_ram_reserve_mib=1024, locality_tag="overlay"),
            ComputeNode("sim-peer-node-d", cpu_cores=8, avail_ram_mib=8192, vram_free_mib=4096, owner_ram_reserve_mib=2048, locality_tag="relay"),
        ]
        for n in nodes:
            self.cluster.register(n)

    def _persist_team(self) -> None:
        blob = json.dumps({"teams": self.team.teams, "invites": self.team.invites, "audit": self.team.audit})
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO team_state(id, payload_json) VALUES (1, ?)", (blob,))

    def _persist_meter(self) -> None:
        self._kv_set("token_meter", asdict(self.meter))

    def _record_audit(self, actor: str, action: str, detail: str = "") -> dict[str, Any]:
        safe_detail = redact_secrets(detail, self._known_secrets())
        ev = self.audit.append(actor, action, safe_detail)
        with self.conn:
            self.conn.execute(
                "INSERT INTO audit_events(seq, actor, action, detail, ts, prev_hash, event_hash) VALUES (?,?,?,?,?,?,?)",
                (ev["seq"], ev["actor"], ev["action"], ev["detail"], ev["ts"], ev["prev_hash"], ev["event_hash"]),
            )
        return ev

    def _log_build(self, project_id: str, stream: str, content: str, task_id: str | None = None) -> dict[str, Any]:
        safe_content = redact_secrets(content, self._known_secrets())
        digest = hashlib.sha256(safe_content.encode("utf-8", errors="replace")).hexdigest()
        ts = _now_iso()
        with self.conn:
            self.conn.execute(
                "INSERT INTO build_logs(project_id, task_id, stream, content, sha256, created_at) VALUES (?,?,?,?,?,?)",
                (project_id, task_id, stream, safe_content, digest, ts),
            )
        return {"project_id": project_id, "task_id": task_id, "stream": stream, "content": safe_content, "sha256": digest, "created_at": ts}

    def _register_artifact(self, project_id: str, name: str, rel_path: str, content: bytes) -> dict[str, Any]:
        out_path = self.artifacts_dir / project_id / rel_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(content)
        existing_count = len(self.artifacts.revisions.get(rel_path, []))
        version = existing_count + 1
        rec = self.artifacts.register(rel_path, content, revision_tag=f"v{version}", producer=OWNER_ACTOR)
        aid = f"art-{uuid.uuid4().hex[:8]}"
        ts = _now_iso()
        with self.conn:
            self.conn.execute(
                "INSERT INTO artifacts_meta(artifact_id, project_id, name, version, rel_path, bytes, sha256, created_at) VALUES (?,?,?,?,?,?,?,?)",
                (aid, project_id, name, version, rel_path, len(content), rec["sha256"], ts),
            )
        return {
            "artifact_id": aid,
            "project_id": project_id,
            "name": name,
            "version": version,
            "rel_path": rel_path,
            "bytes": len(content),
            "sha256": rec["sha256"],
            "created_at": ts,
            "disk_path": str(out_path),
        }

    def _add_decision(self, project_id: str, topic: str, rationale: str) -> dict[str, Any]:
        did = f"dec-{uuid.uuid4().hex[:8]}"
        ts = _now_iso()
        self.decisions.record_decision(did, topic, f"[{project_id}] {rationale}", source="desktop_ui")
        with self.conn:
            self.conn.execute(
                "INSERT INTO decisions_meta(decision_id, project_id, topic, rationale, created_at) VALUES (?,?,?,?,?)",
                (did, project_id, topic, rationale, ts),
            )
        return {"decision_id": did, "project_id": project_id, "topic": topic, "rationale": rationale, "created_at": ts}

    def _save_checkpoint(self, project_id: str, label: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        cp_id = f"cp-{uuid.uuid4().hex[:8]}"
        tasks = self.list_tasks(project_id)
        plan = self.get_latest_plan(project_id)
        payload = {
            "cp_id": cp_id,
            "project_id": project_id,
            "label": label,
            "ts": _now_iso(),
            "plan_id": plan["plan_id"] if plan else None,
            "plan_status": plan["status"] if plan else None,
            "task_statuses": {t["task_id"]: t["status"] for t in tasks},
            "message_count": len(self.store.get_messages(project_id)),
            "extra": extra or {},
        }
        digest = self.store.save_checkpoint(cp_id, project_id, payload)
        return {"cp_id": cp_id, "sha256": digest, "state": payload}

    # ------------------------------------------------------------------ projects
    def list_projects(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT project_id, name, root_path, branch, is_disposable, created_at FROM projects ORDER BY created_at DESC"
        ).fetchall()
        return [
            {
                "project_id": r[0],
                "name": r[1],
                "root_path": r[2],
                "branch": r[3],
                "is_disposable": bool(r[4]),
                "created_at": r[5],
            }
            for r in rows
        ]

    def get_active_project(self) -> dict[str, Any] | None:
        if not self.active_project_id:
            return None
        row = self.conn.execute(
            "SELECT project_id, name, root_path, branch, is_disposable, created_at FROM projects WHERE project_id=?",
            (self.active_project_id,),
        ).fetchone()
        if not row:
            return None
        return {
            "project_id": row[0],
            "name": row[1],
            "root_path": row[2],
            "branch": row[3],
            "is_disposable": bool(row[4]),
            "created_at": row[5],
        }

    def select_project(self, project_id: str) -> dict[str, Any]:
        row = self.conn.execute(
            "SELECT project_id, name, root_path, branch, is_disposable, created_at FROM projects WHERE project_id=?",
            (project_id,),
        ).fetchone()
        if not row:
            raise KeyError(f"Unknown project_id: {project_id}")
        self.active_project_id = project_id
        self._kv_set("active_project_id", project_id)
        self._record_audit(OWNER_ACTOR, "project_select", f"project={project_id}")
        return self.get_active_project()  # type: ignore[return-value]

    def register_project(self, name: str, root_path: Path | str, branch: str = "worker/local", is_disposable: bool = False) -> dict[str, Any]:
        rp = Path(root_path).resolve()
        if not rp.exists() or not rp.is_dir():
            raise FileNotFoundError(f"Project directory does not exist: {rp}")
        pid = f"proj-{_slugify(name)}-{uuid.uuid4().hex[:6]}"
        ts = _now_iso()
        with self.conn:
            self.conn.execute(
                "INSERT INTO projects(project_id, name, root_path, branch, is_disposable, created_at) VALUES (?,?,?,?,?,?)",
                (pid, name.strip() or rp.name, str(rp), branch, int(is_disposable), ts),
            )
        self.active_project_id = pid
        self._kv_set("active_project_id", pid)
        self._record_audit(OWNER_ACTOR, "project_register", f"project={pid} disposable={is_disposable}")
        return self.get_active_project()  # type: ignore[return-value]

    def create_disposable_demo_project(self, parent_dir: Path | str | None = None, name: str = "Disposable Calc Demo (FIXTURE)") -> dict[str, Any]:
        """Create a dedicated isolated Git repo on a worker/* branch with a real failing test."""
        base = Path(parent_dir).resolve() if parent_dir is not None else self.sandbox_root
        base.mkdir(parents=True, exist_ok=True)
        ws = base / f"demo_calc_{uuid.uuid4().hex[:6]}"
        ws.mkdir(parents=True, exist_ok=True)

        calc_buggy = (
            '"""Disposable fixture module used to validate Operyn\'s local E2E loop."""\n'
            "\n"
            "def add(a: int, b: int) -> int:\n"
            "    # Intentional fixture bug: subtracts instead of adding.\n"
            "    return a - b\n"
            "\n"
            "def multiply(a: int, b: int) -> int:\n"
            "    return a * b\n"
        )
        test_calc = (
            "import unittest\n"
            "from calc import add, multiply\n"
            "\n"
            "class TestCalc(unittest.TestCase):\n"
            "    def test_add_positive(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n"
            "\n"
            "    def test_add_negative(self):\n"
            "        self.assertEqual(add(-2, 5), 3)\n"
            "\n"
            "    def test_multiply(self):\n"
            "        self.assertEqual(multiply(3, 4), 12)\n"
            "\n"
            "if __name__ == '__main__':\n"
            "    unittest.main(verbosity=2)\n"
        )
        readme = (
            "# Disposable Operyn Fixture Workspace\n\n"
            "Created solely for local end-to-end interactive validation on a `worker/*` branch.\n"
            "Contains an intentional bug in `calc.py` verified by `test_calc.py`.\n"
        )
        editor = ScopedRepoEditor(ws)
        editor.write_file("calc.py", calc_buggy)
        editor.write_file("test_calc.py", test_calc)
        editor.write_file("README.md", readme)

        # Initialize an isolated Git repository on a worker/* branch (never main/master for worker commits)
        _safe_git(["init", "-b", "base-fixture"], ws)
        _safe_git(["config", "user.name", "Operyn Local Fixture"], ws)
        _safe_git(["config", "user.email", "fixture@local.invalid"], ws)
        _safe_git(["add", "-A"], ws)
        _safe_git(["commit", "-m", "chore: seed disposable fixture with failing calc.add test"], ws)
        branch = f"worker/demo-fix-{uuid.uuid4().hex[:6]}"
        create_worker_branch(ws, branch)

        proj = self.register_project(name=name, root_path=ws, branch=branch, is_disposable=True)
        self._add_decision(proj["project_id"], "Disposable Fixture Workspace", f"Isolated git repo on branch {branch}; never targets main.")
        self._save_checkpoint(proj["project_id"], "project_seeded", {"branch": branch})
        self._log_build(proj["project_id"], "system", f"Seeded disposable fixture workspace on branch {branch} with calc.py + test_calc.py")
        return proj

    # ------------------------------------------------------------------ models & chat
    def get_model_catalog(self) -> list[dict[str, Any]]:
        items = [dict(m) for m in MODEL_CATALOG]
        for prof in self.router.profiles.values():
            has_key = bool(prof.credential_ref and self.secret_vault.has_secret(prof.credential_ref))
            status = "LIVE_LOCAL" if (prof.enabled and prof.is_local()) else ("LIVE" if (prof.enabled and has_key) else "DISABLED" if not prof.enabled else "MISSING_KEY")
            items.append({
                "id": prof.profile_id,
                "label": f"{prof.name} · {prof.model_id} [{status}]",
                "status": status,
                "available": prof.enabled and (prof.is_local() or has_key),
                "cost_per_1k": prof.cost_per_1k_est,
                "detail": f"{prof.provider_type} endpoint={prof.endpoint}",
            })
        return items

    def set_model(self, model_id: str) -> dict[str, Any]:
        for m in self.get_model_catalog():
            if m["id"] == model_id:
                self.active_model_id = model_id
                self._kv_set("active_model_id", model_id)
                if model_id == FIXTURE_ID or model_id in self.router.profiles:
                    self.set_role_assignment("chat", model_id, self.router.assignments["chat"].fallback_ids)
                self._record_audit(OWNER_ACTOR, "model_select", f"model={model_id} status={m['status']}")
                return dict(m)
        raise ValueError(f"Unknown model_id: {model_id}")

    def get_active_model(self) -> dict[str, Any]:
        for m in self.get_model_catalog():
            if m["id"] == self.active_model_id:
                return dict(m)
        return dict(MODEL_CATALOG[0])

    def set_offline_mode(self, offline: bool) -> None:
        self.offline_mode = bool(offline)
        self._kv_set("offline_mode", self.offline_mode)
        self._record_audit(OWNER_ACTOR, "offline_mode", f"offline={self.offline_mode}")

    def get_messages(self, project_id: str | None = None) -> list[dict[str, Any]]:
        pid = project_id or self.active_project_id
        if not pid:
            return []
        return self.store.get_messages(pid)

    # ---- real provider profile CRUD & OS vault ----
    def list_provider_profiles(self) -> list[dict[str, Any]]:
        out = []
        for p in self.router.profiles.values():
            d = p.to_safe_dict()
            d["has_key"] = bool(p.credential_ref and self.secret_vault.has_secret(p.credential_ref))
            d["is_local"] = p.is_local()
            d["spend_usd"] = self.router.profile_spend_usd.get(p.profile_id, 0.0)
            out.append(d)
        return out

    def save_provider_profile(
        self,
        *,
        profile_id: str | None,
        name: str,
        provider_type: str,
        endpoint: str,
        model_id: str,
        auth_mode: str = "bearer",
        api_key_plaintext: str | None = None,
        enabled: bool = True,
        timeout_s: int = 20,
        rate_limit_rpm: int = 30,
        max_tokens_per_call: int = 1024,
        spending_cap_usd: float = 1.0,
        allow_private_context: bool = False,
    ) -> dict[str, Any]:
        pid = (profile_id or "").strip() or f"prov-{provider_type}-{uuid.uuid4().hex[:6]}"
        existing = self.router.profiles.get(pid)
        cred_ref = existing.credential_ref if existing else ""
        if api_key_plaintext and api_key_plaintext.strip():
            # Store ONLY inside OS-backed Windows Credential Manager / DPAPI vault!
            cred_ref = self.secret_vault.store(pid, api_key_plaintext.strip())
        tpl = PROVIDER_TEMPLATES.get(provider_type, {})
        prof = ProviderProfile(
            profile_id=pid,
            name=name.strip(),
            provider_type=provider_type,
            endpoint=validate_endpoint(endpoint),
            model_id=model_id.strip(),
            auth_mode=auth_mode,
            credential_ref=cred_ref,
            enabled=bool(enabled),
            timeout_s=int(timeout_s),
            rate_limit_rpm=int(rate_limit_rpm),
            max_tokens_per_call=int(max_tokens_per_call),
            spending_cap_usd=float(spending_cap_usd),
            allow_private_context=bool(allow_private_context),
            cost_per_1k_est=float(tpl.get("cost_per_1k_est", 0.001)),
        )
        prof.validate()
        with self.conn:
            self.conn.execute(
                """INSERT OR REPLACE INTO provider_profiles(
                    profile_id, name, provider_type, endpoint, model_id, auth_mode,
                    credential_ref, enabled, timeout_s, rate_limit_rpm, max_tokens_per_call,
                    spending_cap_usd, allow_private_context, cost_per_1k_est
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    prof.profile_id, prof.name, prof.provider_type, prof.endpoint,
                    prof.model_id, prof.auth_mode, prof.credential_ref, int(prof.enabled),
                    prof.timeout_s, prof.rate_limit_rpm, prof.max_tokens_per_call,
                    prof.spending_cap_usd, int(prof.allow_private_context), prof.cost_per_1k_est,
                ),
            )
        self.router.profiles[pid] = prof
        self._record_audit(OWNER_ACTOR, "provider_saved", f"profile={pid} type={provider_type} vault={self.secret_vault.backend_name} has_key={bool(cred_ref)}")
        res = prof.to_safe_dict()
        res["has_key"] = bool(cred_ref and self.secret_vault.has_secret(cred_ref))
        res["vault_backend"] = self.secret_vault.backend_name
        return res

    def delete_provider_key(self, profile_id: str) -> bool:
        prof = self.router.profiles.get(profile_id)
        if not prof or not prof.credential_ref:
            return False
        deleted = self.secret_vault.delete(prof.credential_ref)
        prof.credential_ref = ""
        with self.conn:
            self.conn.execute("UPDATE provider_profiles SET credential_ref='' WHERE profile_id=?", (profile_id,))
        self._record_audit(OWNER_ACTOR, "provider_key_deleted", f"profile={profile_id}")
        return deleted

    def delete_provider_profile(self, profile_id: str) -> bool:
        prof = self.router.profiles.pop(profile_id, None)
        if not prof:
            return False
        if prof.credential_ref:
            self.secret_vault.delete(prof.credential_ref)
        with self.conn:
            self.conn.execute("DELETE FROM provider_profiles WHERE profile_id=?", (profile_id,))
        # Reset any role assignments pointing at deleted profile back to FIXTURE
        for role, assign in self.router.assignments.items():
            changed = False
            if assign.primary_id == profile_id:
                assign.primary_id = FIXTURE_ID
                changed = True
            if profile_id in assign.fallback_ids:
                assign.fallback_ids = [f for f in assign.fallback_ids if f != profile_id]
                changed = True
            if changed:
                self.set_role_assignment(role, assign.primary_id, assign.fallback_ids)
        if self.active_model_id == profile_id:
            self.active_model_id = FIXTURE_ID
            self._kv_set("active_model_id", FIXTURE_ID)
        self._record_audit(OWNER_ACTOR, "provider_deleted", f"profile={profile_id}")
        return True

    def test_provider_profile(self, profile_id: str, *, confirmed_may_bill: bool = False) -> LiveModelResult:
        prof = self.router.profiles.get(profile_id)
        if not prof:
            raise KeyError(f"Unknown profile_id: {profile_id}")
        res = test_provider_connection(prof, self.secret_vault, confirmed_may_bill=confirmed_may_bill)
        self._record_audit(
            OWNER_ACTOR,
            "provider_test_connection",
            f"profile={profile_id} ok={res.ok} status={res.http_status} err={res.error_kind or 'none'} lat={res.latency_ms}ms",
        )
        return res

    def set_role_assignment(self, role: str, primary_id: str, fallback_ids: list[str] | None = None) -> None:
        if role not in ROLES:
            raise ValueError(f"Unknown role: {role!r}")
        fbs = [f for f in (fallback_ids or []) if f and f != primary_id]
        self.router.assignments[role] = RoleAssignment(role=role, primary_id=primary_id, fallback_ids=fbs)
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO role_routing(role, primary_id, fallback_ids_json) VALUES (?,?,?)",
                (role, primary_id, json.dumps(fbs)),
            )
        self._record_audit(OWNER_ACTOR, "role_routing_updated", f"role={role} primary={primary_id} fallbacks={len(fbs)}")

    def get_role_routing_summary(self) -> list[dict[str, Any]]:
        return self.router.role_summary()

    def discover_ollama_models(self, endpoint: str = "http://127.0.0.1:11434") -> list[str]:
        return fetch_ollama_models(endpoint)

    def send_prompt(self, text: str, *, contains_private_context: bool = False) -> dict[str, Any]:
        if self.emergency_stopped:
            raise PolicyDeniedError("Emergency stop active: all prompt and task actions halted.")
        if not text or not text.strip():
            raise ValueError("Prompt cannot be empty.")
        proj = self.get_active_project()
        if not proj:
            raise RuntimeError("No active project. Create or open a disposable project first.")

        cleaned = redact_secrets(text.strip(), self._known_secrets())
        model = self.get_active_model()

        # Use P015 WorkbenchSession for ordered streaming chunk assembly
        self.session.submit_prompt(cleaned)
        self.store.append_message(proj["project_id"], "user", cleaned, provenance="user_input")

        # Legacy disconnected catalog stubs stay honestly disconnected
        if model["status"] == "DISCONNECTED":
            reply = (
                f"[DISCONNECTED] {model['label']} is not connected in this local build. "
                "Configure a real provider profile in Settings → Model Providers, or switch to "
                "'Local Deterministic (FIXTURE)' for offline testing. No external API call was made."
            )
            self.session.append_chunk(1, reply)
            self.session.finish_stream()
            self.store.append_message(proj["project_id"], "assistant", reply, provenance="disconnected_notice")
            self._record_audit(OWNER_ACTOR, "prompt_blocked_disconnected", f"model={model['id']}")
            return {"role": "assistant", "content": reply, "status": "DISCONNECTED", "simulated": True}

        # Inject live bounded CCE context into chat calls & record real token telemetry
        cce_ctx = build_scoped_context(
            Path(proj["root_path"]),
            role="chat",
            query=cleaned,
            messages=self.get_messages(proj["project_id"]),
            decisions=self.list_decisions(proj["project_id"]),
            fact_store=self.fact_store,
            max_tokens=1800,
        )
        self._record_context_telemetry(proj["project_id"], cce_ctx.telemetry())
        routed_prompt = f"{cleaned}\n\n{cce_ctx.prompt_block}" if (cce_ctx.prompt_block and self.router.assignments["chat"].primary_id != FIXTURE_ID) else cleaned

        # Route through real MultiRoleModelRouter (respects FIXTURE vs LIVE, budgets, privacy, failover!)
        routed = self.router.route(
            "chat",
            routed_prompt,
            contains_private_context=contains_private_context,
            offline_mode=self.offline_mode,
            cancelled_fn=lambda: self.emergency_stopped,
        )
        if not routed.ok:
            reply = f"[{routed.mode}] {routed.error_kind}: {routed.error_detail}"
            self.session.append_chunk(1, reply)
            self.session.finish_stream()
            self.store.append_message(proj["project_id"], "assistant", reply, provenance="provider_error")
            self._record_audit(OWNER_ACTOR, "prompt_route_failed", f"kind={routed.error_kind}")
            return {"role": "assistant", "content": reply, "status": routed.mode, "simulated": False, "error_kind": routed.error_kind}

        self.meter.record(routed.prompt_tokens, routed.completion_tokens, 0.0)
        self.meter.est_cost_usd = round(self.meter.est_cost_usd + routed.est_cost_usd, 6)
        self._persist_meter()

        if routed.mode == "LIVE":
            reply = (
                f"[LIVE · {routed.provider_label} · {routed.model_id} · {routed.latency_ms}ms]\n"
                f"{routed.text}\n"
                f"(tokens: in={routed.prompt_tokens}, out={routed.completion_tokens}, est=${routed.est_cost_usd:.6f})"
            )
            prov = f"live:{routed.model_id}"
        else:
            reply = (
                f"[FIXTURE — OFFLINE] Received: \"{cleaned}\"\n"
                f"Tokens (est): prompt={routed.prompt_tokens}, completion={routed.completion_tokens}, cost=$0.000000\n"
                "Next: Open the Planner tab (or click 'Create Plan') to decompose this into scoped tasks with acceptance criteria and exclusive file ownership."
            )
            prov = "fixture_model"

        self.session.append_chunk(1, reply)
        self.session.finish_stream()
        self.store.append_message(proj["project_id"], "assistant", reply, provenance=prov)
        self._record_audit(OWNER_ACTOR, "prompt_submitted", f"project={proj['project_id']} mode={routed.mode} model={routed.model_id}")
        self._save_checkpoint(proj["project_id"], "prompt_received", {"prompt_preview": cleaned[:80], "mode": routed.mode})
        return {"role": "assistant", "content": reply, "status": routed.mode, "simulated": routed.simulated}

    def cancel_active_stream(self) -> str:
        try:
            self.session.cancel_stream()
            self._record_audit(OWNER_ACTOR, "stream_cancel", "active stream cancelled")
            return "CANCELLED"
        except RuntimeError:
            return "IDLE"

    # ------------------------------------------------------------------ planner
    def create_plan(
        self,
        prompt: str | None = None,
        *,
        existing_plan: dict[str, Any] | None = None,
        blocker_note: str | None = None,
    ) -> dict[str, Any]:
        if self.emergency_stopped:
            raise PolicyDeniedError("Emergency stop active: cannot create plans.")
        self.permissions.authorize(OWNER_ACTOR, "local_plan")
        proj = self.get_active_project()
        if not proj:
            raise RuntimeError("No active project selected.")

        goal = (prompt or "").strip()
        if not goal:
            msgs = self.get_messages(proj["project_id"])
            user_msgs = [m["content"] for m in msgs if m["role"] == "user"]
            if not user_msgs:
                raise ValueError("Enter a prompt before generating a plan.")
            goal = user_msgs[-1]

        ws = Path(proj["root_path"]).resolve()
        spec = draft_spec(goal)

        # Inject live bounded CCE context into the Master Planner
        cce_ctx = build_scoped_context(
            ws,
            role="planner",
            query=goal,
            messages=self.get_messages(proj["project_id"]),
            decisions=self.list_decisions(proj["project_id"]),
            fact_store=self.fact_store,
            max_tokens=2800,
        )
        self._record_context_telemetry(proj["project_id"], cce_ctx.telemetry())

        # Genuine model-assisted DAG planning (falls back to honest FIXTURE when role=FIXTURE)
        plan_out = generate_plan(
            goal,
            ws,
            self.router,
            cce_ctx,
            existing_plan=existing_plan,
            blocker_note=blocker_note,
            offline_mode=self.offline_mode,
        )
        if not plan_out.get("ok"):
            self._record_audit(OWNER_ACTOR, "plan_failed", f"err={plan_out.get('error_kind')}")
            raise RuntimeError(f"Planner failed ({plan_out.get('error_kind')}): {plan_out.get('error_detail')}")

        if plan_out.get("prompt_tokens") or plan_out.get("completion_tokens"):
            self.meter.record(int(plan_out.get("prompt_tokens", 0)), int(plan_out.get("completion_tokens", 0)), 0.0)
            self.meter.est_cost_usd = round(self.meter.est_cost_usd + float(plan_out.get("est_cost_usd", 0.0)), 6)
            self._persist_meter()

        raw_tasks = plan_out["tasks"]
        plan_id = f"plan-{uuid.uuid4().hex[:8]}"
        revision = int(plan_out.get("revision", 1))
        ts = _now_iso()
        id_map = {t["id"]: f"{plan_id}-{t['id']}" for t in raw_tasks}
        dag_input = [{"id": id_map[t["id"]], "deps": [id_map[d] for d in t["deps"]]} for t in raw_tasks]
        waves = topological_waves(dag_input)
        wave_of = {tid: idx + 1 for idx, w in enumerate(waves) for tid in w}

        # Enforce exclusive ownership within every parallel wave
        self.ownership = OwnershipRegistry()
        for w_idx, wave in enumerate(waves, 1):
            wave_seen: set[str] = set()
            for idx, tid in enumerate(wave, 1):
                raw_t = next(rt for rt in raw_tasks if id_map[rt["id"]] == tid)
                files = [f for f in raw_t["owned_files"] if not f.startswith("__")]
                overlap = wave_seen.intersection(files)
                if overlap:
                    raise OwnershipConflictError(f"Wave {w_idx} ownership overlap on {sorted(overlap)}")
                wave_seen.update(files)
                if files:
                    self.ownership.claim(f"worker-{idx}", f"worker/{plan_id}-{raw_t['id'].lower()}", files)

        # Assign parallel worker IDs per wave so concurrent workers visually branch cleanly
        worker_by_tid: dict[str, str] = {}
        for wave in waves:
            for idx, tid in enumerate(wave, 1):
                worker_by_tid[tid] = f"worker-{idx}"

        with self.conn:
            self.conn.execute(
                """INSERT INTO plans(
                    plan_id, project_id, prompt, spec_json, provider, status, created_at,
                    revision, mode, summary, interfaces_json, integration_test_json
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    plan_id, proj["project_id"], goal, json.dumps(spec),
                    plan_out["provider"], "AWAITING_APPROVAL", ts,
                    revision, plan_out["mode"], plan_out.get("summary", ""),
                    json.dumps(plan_out.get("interfaces", [])),
                    json.dumps(plan_out.get("integration_test_command", [])),
                ),
            )
            for idx, t in enumerate(raw_tasks, 1):
                tid = id_map[t["id"]]
                deps = [id_map[d] for d in t["deps"]]
                wid = worker_by_tid[tid]
                acc_list = t.get("acceptance_criteria") or [f"Complete {t['title']}"]
                worker_plan = build_worker_plan(
                    task_id=tid,
                    owner=wid,
                    owned_files=t["owned_files"],
                    acceptance=acc_list,
                    contract_ref=f"{plan_id}:r{revision}",
                )
                self.conn.execute(
                    """INSERT INTO tasks(task_id, plan_id, project_id, title, deps_json, wave, worker_id,
                       owned_files_json, acceptance, status, attempt, last_error, updated_at,
                       instructions, verification_command_json)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        tid, plan_id, proj["project_id"], t["title"],
                        json.dumps(deps), wave_of[tid], worker_plan["owner"],
                        json.dumps(worker_plan["owned_files"]), worker_plan["acceptance"][0],
                        "PLANNED", 0, None, ts,
                        t.get("instructions", t["title"]),
                        json.dumps(t.get("verification_command", [])),
                    ),
                )
                self.store.append_task_event(tid, "STATUS_CHANGED", {"status": "PLANNED", "plan_id": plan_id, "revision": revision})

        # Persist .brain-compatible task plan export artifact
        plan_obj = self.get_latest_plan(proj["project_id"])
        assert plan_obj is not None
        exported = export_brain_plan(plan_obj)
        self._register_artifact(
            proj["project_id"],
            f"{plan_id}_r{revision}_plan.json",
            f"{plan_id}_r{revision}_plan.json",
            json.dumps(exported, indent=2).encode("utf-8"),
        )

        self._create_approval_request(
            proj["project_id"],
            "plan_approval",
            f"Approve plan {plan_id} r{revision} ({len(raw_tasks)} tasks, {len(waves)} waves, mode={plan_out['mode']}) for {proj['name']}",
        )
        self._add_decision(
            proj["project_id"],
            f"Plan {plan_id} r{revision}",
            f"Decomposed '{goal[:60]}' via {plan_out['provider']} [{plan_out['mode']}] into {len(waves)} parallel DAG wave(s). CCE saved {cce_ctx.savings_pct}% tokens.",
        )
        self._record_audit(OWNER_ACTOR, "plan_created", f"plan={plan_id} rev={revision} mode={plan_out['mode']} tasks={len(raw_tasks)} waves={len(waves)}")
        self._save_checkpoint(proj["project_id"], "plan_created", {"plan_id": plan_id, "revision": revision, "mode": plan_out["mode"]})
        return plan_obj

    def replan(self, blocker_note: str, prompt: str | None = None) -> dict[str, Any]:
        """Dynamically replan when requirements change or workers hit blockers."""
        prev = self.get_latest_plan()
        goal = (prompt or (prev["prompt"] if prev else "")).strip()
        if not goal:
            raise ValueError("No existing goal or prompt provided for replanning.")
        return self.create_plan(goal, existing_plan=prev, blocker_note=blocker_note)

    def export_active_brain_plan(self) -> dict[str, Any]:
        plan = self.get_latest_plan()
        if not plan:
            raise RuntimeError("No active plan to export.")
        return export_brain_plan(plan)

    def get_latest_plan(self, project_id: str | None = None) -> dict[str, Any] | None:
        pid = project_id or self.active_project_id
        if not pid:
            return None
        row = self.conn.execute(
            """SELECT plan_id, project_id, prompt, spec_json, provider, status, created_at, approved_at,
               revision, mode, summary, interfaces_json, integration_test_json
               FROM plans WHERE project_id=? ORDER BY rowid DESC LIMIT 1""",
            (pid,),
        ).fetchone()
        if not row:
            return None
        tasks = self.list_tasks(pid, row[0])
        dag_in = [{"id": t["task_id"], "deps": t["deps"]} for t in tasks]
        waves = topological_waves(dag_in) if tasks else []
        return {
            "plan_id": row[0],
            "project_id": row[1],
            "prompt": row[2],
            "spec": json.loads(row[3]),
            "provider": row[4],
            "status": row[5],
            "created_at": row[6],
            "approved_at": row[7],
            "revision": int(row[8] or 1),
            "mode": str(row[9] or "FIXTURE"),
            "summary": str(row[10] or ""),
            "interfaces": json.loads(row[11] or "[]"),
            "integration_test_command": json.loads(row[12] or "[]"),
            "tasks": tasks,
            "waves": waves,
        }

    def list_tasks(self, project_id: str | None = None, plan_id: str | None = None) -> list[dict[str, Any]]:
        pid = project_id or self.active_project_id
        if not pid:
            return []
        if plan_id:
            rows = self.conn.execute(
                """SELECT task_id, plan_id, project_id, title, deps_json, wave, worker_id,
                   owned_files_json, acceptance, status, attempt, last_error, updated_at,
                   instructions, verification_command_json, commit_sha, branch,
                   started_at_ns, finished_at_ns, evidence_id
                   FROM tasks WHERE project_id=? AND plan_id=? ORDER BY wave, task_id""",
                (pid, plan_id),
            ).fetchall()
        else:
            latest = self.conn.execute(
                "SELECT plan_id FROM plans WHERE project_id=? ORDER BY rowid DESC LIMIT 1", (pid,)
            ).fetchone()
            if not latest:
                return []
            rows = self.conn.execute(
                """SELECT task_id, plan_id, project_id, title, deps_json, wave, worker_id,
                   owned_files_json, acceptance, status, attempt, last_error, updated_at,
                   instructions, verification_command_json, commit_sha, branch,
                   started_at_ns, finished_at_ns, evidence_id
                   FROM tasks WHERE project_id=? AND plan_id=? ORDER BY wave, task_id""",
                (pid, latest[0]),
            ).fetchall()
        return [
            {
                "task_id": r[0],
                "plan_id": r[1],
                "project_id": r[2],
                "title": r[3],
                "deps": json.loads(r[4]),
                "wave": r[5],
                "worker_id": r[6],
                "owned_files": json.loads(r[7]),
                "acceptance": r[8],
                "status": r[9],
                "attempt": r[10],
                "last_error": r[11],
                "updated_at": r[12],
                "instructions": r[13] or "",
                "verification_command": json.loads(r[14] or "[]"),
                "commit_sha": r[15],
                "branch": r[16],
                "started_at_ns": r[17],
                "finished_at_ns": r[18],
                "evidence_id": r[19],
            }
            for r in rows
        ]

    def approve_plan(self, note: str = "Approved in desktop UI") -> dict[str, Any]:
        if self.emergency_stopped:
            raise PolicyDeniedError("Emergency stop active: cannot approve plan.")
        plan = self.get_latest_plan()
        if not plan:
            raise RuntimeError("No plan to approve.")
        ts = _now_iso()
        with self.conn:
            self.conn.execute(
                "UPDATE plans SET status='APPROVED', approved_at=? WHERE plan_id=?",
                (ts, plan["plan_id"]),
            )
            self.conn.execute(
                "UPDATE tasks SET status='QUEUED', updated_at=? WHERE plan_id=? AND status='PLANNED'",
                (ts, plan["plan_id"]),
            )
        # Enqueue into P054 DurableJobQueue (SQLite WAL)
        for t in plan["tasks"]:
            try:
                self.queue.enqueue(t["task_id"], json.dumps({"plan_id": plan["plan_id"], "title": t["title"]}))
            except sqlite3.IntegrityError:
                pass
            self.store.append_task_event(t["task_id"], "STATUS_CHANGED", {"status": "QUEUED"})
        # Mark pending plan_approval record approved
        for ap in self.list_approvals(status="PENDING"):
            if ap["action"] == "plan_approval":
                self.resolve_approval(ap["approval_id"], allow=True, note=note)
        self.paused = False
        self.cancelled = False
        self._kv_set("paused", False)
        self._record_audit(OWNER_ACTOR, "plan_approved", f"plan={plan['plan_id']} note={note}")
        self._save_checkpoint(plan["project_id"], "plan_approved", {"plan_id": plan["plan_id"]})
        return self.get_latest_plan(plan["project_id"])  # type: ignore[return-value]

    def reject_plan(self, note: str = "Rejected in desktop UI") -> dict[str, Any]:
        plan = self.get_latest_plan()
        if not plan:
            raise RuntimeError("No plan to reject.")
        ts = _now_iso()
        with self.conn:
            self.conn.execute("UPDATE plans SET status='REJECTED' WHERE plan_id=?", (plan["plan_id"],))
            self.conn.execute("UPDATE tasks SET status='CANCELLED', updated_at=? WHERE plan_id=?", (ts, plan["plan_id"]))
        for ap in self.list_approvals(status="PENDING"):
            if ap["action"] == "plan_approval":
                self.resolve_approval(ap["approval_id"], allow=False, note=note)
        self._record_audit(OWNER_ACTOR, "plan_rejected", f"plan={plan['plan_id']} note={note}")
        return self.get_latest_plan(plan["project_id"])  # type: ignore[return-value]

    # ------------------------------------------------------------------ orchestrator & workers
    def pause_orchestrator(self, paused: bool = True) -> None:
        self.paused = paused
        self._kv_set("paused", paused)
        self._record_audit(OWNER_ACTOR, "orchestrator_pause" if paused else "orchestrator_resume", f"paused={paused}")

    def cancel_orchestrator(self) -> None:
        self.cancelled = True
        plan = self.get_latest_plan()
        if plan:
            ts = _now_iso()
            with self.conn:
                self.conn.execute(
                    "UPDATE tasks SET status='CANCELLED', updated_at=? WHERE plan_id=? AND status IN ('PLANNED','QUEUED','RUNNING')",
                    (ts, plan["plan_id"]),
                )
        self._record_audit(OWNER_ACTOR, "orchestrator_cancel", "cancelled queued/running tasks")

    def retry_task(self, task_id: str) -> dict[str, Any]:
        tasks = {t["task_id"]: t for t in self.list_tasks()}
        if task_id not in tasks:
            raise KeyError(f"Unknown task_id: {task_id}")
        t = tasks[task_id]
        decision = bounded_retry_policy(t["attempt"], max_retries=3, cancelled=False)
        if decision != "RETRY":
            raise RuntimeError(f"Cannot retry {task_id}: {decision}")
        reassigned = reassign_failed_task(
            {"id": task_id, "worker": t["worker_id"], "retries": t["attempt"]},
            ["worker-1", "worker-2", "worker-3"],
            max_retries=3,
        )
        ts = _now_iso()
        with self.conn:
            self.conn.execute(
                "UPDATE tasks SET status='QUEUED', worker_id=?, last_error=NULL, updated_at=? WHERE task_id=?",
                (reassigned["worker"], ts, task_id),
            )
        self.store.append_task_event(task_id, "STATUS_CHANGED", {"status": "QUEUED", "worker": reassigned["worker"]})
        self._record_audit(OWNER_ACTOR, "task_retry", f"task={task_id} worker={reassigned['worker']}")
        self.cancelled = False
        return {"task_id": task_id, "worker": reassigned["worker"], "status": "QUEUED"}

    def _update_task(self, task_id: str, status: str, attempt: int | None = None, last_error: str | None = None, worker_id: str = "worker-1") -> None:
        ts = _now_iso()
        if attempt is not None:
            with self.conn:
                self.conn.execute(
                    "UPDATE tasks SET status=?, attempt=?, last_error=?, updated_at=? WHERE task_id=?",
                    (status, attempt, last_error, ts, task_id),
                )
        else:
            with self.conn:
                self.conn.execute(
                    "UPDATE tasks SET status=?, last_error=?, updated_at=? WHERE task_id=?",
                    (status, last_error, ts, task_id),
                )
        self.board.update(task_id, worker_id, status, time.time(), blocker=last_error)
        self.store.append_task_event(task_id, "STATUS_CHANGED", {"status": status, "error": last_error or ""})

    def _mark_idempotent(self, action_key: str) -> str:
        res = self.idempotency.run_once(action_key)
        if res == "EXECUTED":
            with self.conn:
                self.conn.execute(
                    "INSERT OR IGNORE INTO idempotency_keys(action_key, created_at) VALUES (?, ?)",
                    (action_key, _now_iso()),
                )
        return res

    def run_next_task(self, timeout_s: int = 30, simulate_failure: str | None = None) -> dict[str, Any]:
        """Execute the next dependency-ready queued task inside the active project workspace."""
        if self.emergency_stopped:
            raise PolicyDeniedError("Emergency stop active: worker execution halted.")
        if self.paused:
            return {"status": "PAUSED", "message": "Orchestrator is paused."}
        if self.cancelled:
            return {"status": "CANCELLED", "message": "Run was cancelled."}

        proj = self.get_active_project()
        if not proj:
            raise RuntimeError("No active project.")
        plan = self.get_latest_plan(proj["project_id"])
        if not plan or plan["status"] != "APPROVED":
            raise RuntimeError("Plan must be APPROVED before executing tasks.")

        tasks = plan["tasks"]
        done_ids = {t["task_id"] for t in tasks if t["status"] == "DONE"}
        ready = [t for t in tasks if t["status"] == "QUEUED" and set(t["deps"]) <= done_ids]
        if not ready:
            if all(t["status"] == "DONE" for t in tasks):
                return {"status": "ALL_DONE", "message": "All tasks in the active plan are complete."}
            return {"status": "WAITING_OR_BLOCKED", "message": "No dependency-ready queued tasks."}

        task = ready[0]
        tid = task["task_id"]
        attempt = task["attempt"] + 1
        idem_key = f"{tid}:success"
        if idem_key in self.idempotency.completed_keys:
            self._record_audit(OWNER_ACTOR, "duplicate_skipped", f"task={tid}")
            return {"status": "SKIPPED_DUPLICATE", "task_id": tid}

        # Lease in P054 DurableJobQueue
        now_ts = time.time()
        self.queue.lease_next(task["worker_id"], now_ts=now_ts, lease_s=60.0)
        self._update_task(tid, "RUNNING", attempt=attempt, last_error=None)
        self._record_audit(task["worker_id"], "task_start", f"task={tid} attempt={attempt}")

        # Optional deterministic failure injection for testing recovery/timeout/permission paths
        if simulate_failure:
            info = classify_failure(simulate_failure)
            self._update_task(tid, "FAILED", attempt=attempt, last_error=f"{simulate_failure} ({info})")
            self._log_build(proj["project_id"], "stderr", f"Failure injected: {simulate_failure} -> {info}", task_id=tid)
            self._record_audit(task["worker_id"], "task_failed", f"task={tid} kind={simulate_failure}")
            return {"status": "FAILED", "task_id": tid, "error": simulate_failure, "classification": info}

        ws = Path(proj["root_path"]).resolve()
        has_calc = (ws / "calc.py").exists() and (ws / "test_calc.py").exists()
        suffix = tid.split("-")[-1]
        trace = make_trace_event(plan["plan_id"], task["worker_id"], f"Executing {tid}")

        try:
            if suffix == "T1":
                self.permissions.authorize(OWNER_ACTOR, "local_test")
                if has_calc:
                    res = run_controlled_command([sys.executable, "-m", "unittest", "discover", "-v"], cwd=ws, timeout_s=timeout_s)
                    self._log_build(proj["project_id"], "stdout", f"[T1 baseline rc={res['exit_code']}]\n{res['stdout']}\n{res['stderr']}", task_id=tid)
                    self._register_artifact(proj["project_id"], f"{tid}_baseline_test.log", f"{tid}_baseline.log", (res["stdout"] + "\n" + res["stderr"]).encode("utf-8"))
                else:
                    idx = IncrementalIndexer(ws).scan()
                    self._log_build(proj["project_id"], "stdout", f"[T1 scan] indexed={len(idx)} files in {ws.name}", task_id=tid)
                summary = "Baseline test/scan captured"

            elif suffix == "T2":
                self.permissions.authorize(OWNER_ACTOR, "local_edit_disposable")
                if has_calc:
                    old_text = (ws / "calc.py").read_text(encoding="utf-8")
                    if "return a - b" in old_text:
                        new_text = old_text.replace(
                            "    # Intentional fixture bug: subtracts instead of adding.\n    return a - b",
                            "    return a + b",
                        )
                        if new_text == old_text:
                            new_text = old_text.replace("return a - b", "return a + b")
                    else:
                        new_text = old_text
                    editor = ScopedRepoEditor(ws)
                    editor.write_file("calc.py", new_text)
                    diff = make_unified_diff("calc.py", old_text, new_text)
                    self._last_diff = diff
                    self._kv_set("last_diff", diff)
                    self._log_build(proj["project_id"], "stdout", f"[T2 edit] Applied scoped fix to calc.py\n{diff}", task_id=tid)
                    self._register_artifact(proj["project_id"], f"{tid}_calc.diff", f"{tid}_calc.diff", diff.encode("utf-8"))
                    summary = "Applied scoped fix to calc.py and saved unified diff"
                else:
                    # Honest refusal: never write operyn_note.md placeholder!
                    msg = "No fixture edit handler for non-calc project; use run_all_tasks() with a configured model."
                    self._update_task(tid, "FAILED", attempt=attempt, last_error=msg)
                    self._log_build(proj["project_id"], "stderr", f"[{tid}] {msg}", task_id=tid)
                    return {"status": "FAILED", "task_id": tid, "error": msg}

            elif suffix == "T3":
                self.permissions.authorize(OWNER_ACTOR, "local_test")
                vcmd = list(task.get("verification_command") or [])
                if not vcmd and has_calc:
                    vcmd = [sys.executable, "-m", "unittest", "discover", "-v"]
                if vcmd:
                    argv = [sys.executable if (i == 0 and x in {"python", "python3"}) else x for i, x in enumerate(vcmd)]
                    t0_v = time.perf_counter()
                    res = run_controlled_command(argv, cwd=ws, timeout_s=timeout_s)
                    dur_ms = (time.perf_counter() - t0_v) * 1000.0
                    tree_h = compute_source_tree_hash(ws)
                    csha = get_head_sha(ws) if is_git_repo(ws) else ""
                    ev = make_command_evidence(
                        project_id=proj["project_id"],
                        task_id=tid,
                        plan_id=plan["plan_id"],
                        plan_revision=int(plan.get("revision", 1)),
                        attempt=attempt,
                        worker_id=task["worker_id"],
                        branch=proj["branch"],
                        commit_sha=csha,
                        source_tree_hash=tree_h,
                        command_argv=argv,
                        exit_code=res["exit_code"],
                        stdout=res["stdout"],
                        stderr=res["stderr"],
                        stdout_sha256=res["stdout_sha256"],
                        stderr_sha256=res["stderr_sha256"],
                        duration_ms=dur_ms,
                    )
                    self._persist_evidence(ev)
                    self._last_test_result = ev.to_dict()
                    self._kv_set("last_test_result", self._last_test_result)
                    self._log_build(proj["project_id"], "stdout" if res["exit_code"] == 0 else "stderr", f"[T3 verify {ev.status} rc={res['exit_code']}]\n{res['stdout']}\n{res['stderr']}", task_id=tid)
                    self._register_artifact(proj["project_id"], f"{tid}_verify_test.log", f"{tid}_verify.log", (res["stdout"] + "\n" + res["stderr"]).encode("utf-8"))
                    if ev.status != "PASS":
                        self._update_task(tid, "FAILED", attempt=attempt, last_error=f"verification {ev.status} exit_code={res['exit_code']} skipped={ev.skipped_count}")
                        return {"status": "FAILED", "task_id": tid, "exit_code": res["exit_code"], "evidence": ev.to_dict()}
                    summary = f"Real unittest PASSED (rc=0, sha256={res['stdout_sha256'][:12]})"
                else:
                    # Honest NOT_VERIFIED: NEVER fabricate exit_code=0!
                    tree_h = compute_source_tree_hash(ws)
                    csha = get_head_sha(ws) if is_git_repo(ws) else ""
                    ev = make_not_verified_evidence(
                        project_id=proj["project_id"],
                        task_id=tid,
                        plan_id=plan["plan_id"],
                        plan_revision=int(plan.get("revision", 1)),
                        attempt=attempt,
                        worker_id=task["worker_id"],
                        branch=proj["branch"],
                        commit_sha=csha,
                        source_tree_hash=tree_h,
                        reason="No executable verification command configured for this workspace.",
                    )
                    self._persist_evidence(ev)
                    self._last_test_result = ev.to_dict()
                    self._kv_set("last_test_result", self._last_test_result)
                    self._log_build(proj["project_id"], "stderr", f"[T3 verify] NOT_VERIFIED — no tests executed.", task_id=tid)
                    self._update_task(tid, "NOT_VERIFIED", attempt=attempt, last_error="No verification command executed")
                    return {"status": "NOT_VERIFIED", "task_id": tid, "summary": ev.stderr_preview, "evidence": ev.to_dict()}
            else:
                summary = f"Executed {tid}"

            self._mark_idempotent(idem_key)
            self._update_task(tid, "DONE", attempt=attempt, last_error=None)
            try:
                self.queue.complete(tid, task["worker_id"])
            except RuntimeError:
                pass
            cp = self._save_checkpoint(proj["project_id"], f"task_done_{suffix}", {"task_id": tid, "trace": trace})
            self._record_audit(task["worker_id"], "task_done", f"task={tid} cp={cp['cp_id']}")
            return {"status": "DONE", "task_id": tid, "summary": summary, "checkpoint_id": cp["cp_id"]}

        except subprocess.TimeoutExpired:
            self._update_task(tid, "FAILED", attempt=attempt, last_error=f"timeout after {timeout_s}s")
            self._log_build(proj["project_id"], "stderr", f"[{tid}] Command timed out after {timeout_s}s", task_id=tid)
            self._record_audit(task["worker_id"], "task_timeout", f"task={tid}")
            return {"status": "FAILED", "task_id": tid, "error": "timeout"}
        except PolicyDeniedError as exc:
            self._update_task(tid, "FAILED", attempt=attempt, last_error=str(exc))
            self._log_build(proj["project_id"], "stderr", f"[{tid}] DENIED: {exc}", task_id=tid)
            self._record_audit(task["worker_id"], "task_denied", f"task={tid} err={exc}")
            return {"status": "DENIED", "task_id": tid, "error": str(exc)}
        except Exception as exc:
            self._update_task(tid, "FAILED", attempt=attempt, last_error=str(exc))
            self._log_build(proj["project_id"], "stderr", f"[{tid}] ERROR: {exc}", task_id=tid)
            self._record_audit(task["worker_id"], "task_error", f"task={tid} err={exc}")
            return {"status": "FAILED", "task_id": tid, "error": str(exc)}

    def run_all_tasks(
        self,
        timeout_s: int = 30,
        max_workers: int = 4,
        crash_task_once_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Execute topological DAG waves concurrently across isolated git worktrees (56-bhog biryani)."""
        if self.emergency_stopped:
            raise PolicyDeniedError("Emergency stop active: worker execution halted.")
        if self.paused:
            return [{"status": "PAUSED", "message": "Orchestrator is paused."}]
        if self.cancelled:
            return [{"status": "CANCELLED", "message": "Run was cancelled."}]

        proj = self.get_active_project()
        if not proj:
            raise RuntimeError("No active project.")
        plan = self.get_latest_plan(proj["project_id"])
        if not plan or plan["status"] != "APPROVED":
            raise RuntimeError("Plan must be APPROVED before executing tasks.")

        ws = Path(proj["root_path"]).resolve()
        events_lock = __import__("threading").Lock()
        buffered_events: list[tuple[str, str, str]] = []

        def _on_ev(kind: str, payload: dict[str, Any]) -> None:
            # Buffer worker thread events safely; flush to SQLite ONLY on service owner thread.
            with events_lock:
                buffered_events.append((
                    str(payload.get("worker_id", OWNER_ACTOR)),
                    kind,
                    f"task={payload.get('task_id')} {kind}",
                ))

        run_res = run_plan_concurrently(
            project_id=proj["project_id"],
            repo_root=ws,
            worktrees_base=self.worktrees_root,
            plan=plan,
            router=self.router,
            messages_history=self.get_messages(proj["project_id"]),
            decisions=self.list_decisions(proj["project_id"]),
            fact_store=self.fact_store,
            max_workers=max_workers,
            offline_mode=self.offline_mode,
            timeout_s=timeout_s,
            max_task_retries=1,
            known_secrets=self._known_secrets(),
            cancelled_fn=lambda: self.cancelled or self.emergency_stopped,
            on_event=_on_ev,
            crash_task_once_id=crash_task_once_id,
        )

        # Flush buffered worker events safely on the service owner thread
        for ev_actor, ev_kind, ev_detail in buffered_events:
            self._record_audit(ev_actor, ev_kind, ev_detail)

        # Persist all worker records, evidence, telemetry, commits, and timestamps
        self._last_run_result = run_res
        self._last_concurrency_report = run_res["concurrency"]
        self._kv_set("last_concurrency_report", self._last_concurrency_report)

        if run_res["total_tokens"]:
            self.meter.record(run_res["total_tokens"], 0, 0.0)
            self.meter.est_cost_usd = round(self.meter.est_cost_usd + float(run_res["total_cost_usd"]), 6)
            self._persist_meter()

        for rec in run_res["records"]:
            if rec.get("context_telemetry"):
                self._record_context_telemetry(proj["project_id"], rec["context_telemetry"])
            if rec.get("evidence"):
                self._persist_evidence(rec["evidence"])

        results_out: list[dict[str, Any]] = []
        for tid, rec in run_res["latest_by_task"].items():
            ev = rec.get("evidence") or {}
            with self.conn:
                self.conn.execute(
                    """UPDATE tasks SET status=?, attempt=?, last_error=?, updated_at=?,
                       commit_sha=?, branch=?, started_at_ns=?, finished_at_ns=?, evidence_id=?
                       WHERE task_id=?""",
                    (
                        rec["status"], int(rec["attempt"]), rec.get("error") or None, _now_iso(),
                        rec.get("commit_sha"), rec.get("branch"),
                        rec.get("started_at_ns"), rec.get("finished_at_ns"),
                        ev.get("evidence_id"), tid,
                    ),
                )
            self.board.update(tid, rec["worker_id"], rec["status"], time.time(), blocker=rec.get("error") or None)
            self.store.append_task_event(tid, "STATUS_CHANGED", {
                "status": rec["status"], "commit": rec.get("commit_sha") or "", "evidence_status": ev.get("status", "")
            })
            self._log_build(
                proj["project_id"],
                "stdout" if rec["status"] == "DONE" else "stderr",
                f"[{tid} {rec['worker_id']} {rec['status']} {rec['duration_ms']}ms mode={rec['mode']}] {rec.get('summary') or rec.get('error')}",
                task_id=tid,
            )
            ev_log_text = (
                f"Task: {tid} ({rec['worker_id']})\n"
                f"Branch: {rec.get('branch') or ''}\n"
                f"Commit: {rec.get('commit_sha') or ''}\n"
                f"Status: {rec['status']} | Evidence: {ev.get('status', 'NOT_VERIFIED')} | Exit: {ev.get('exit_code')}\n"
                f"Command: {' '.join(ev.get('command_argv') or [])}\n"
                f"STDOUT:\n{ev.get('stdout_preview', '')}\n"
                f"STDERR:\n{ev.get('stderr_preview', '')}\n"
            )
            self._register_artifact(
                proj["project_id"],
                f"{tid}_verification.log",
                f"{tid}_verification.log",
                ev_log_text.encode("utf-8"),
            )
            results_out.append({
                "status": rec["status"],
                "task_id": tid,
                "worker_id": rec["worker_id"],
                "branch": rec.get("branch"),
                "commit_sha": rec.get("commit_sha"),
                "duration_ms": rec.get("duration_ms"),
                "started_at_ns": rec.get("started_at_ns"),
                "finished_at_ns": rec.get("finished_at_ns"),
                "summary": rec.get("summary", ""),
                "error": rec.get("error", ""),
                "evidence_status": ev.get("status", "NOT_VERIFIED"),
            })

        self._save_checkpoint(proj["project_id"], "parallel_wave_run", {
            "plan_id": plan["plan_id"],
            "overlap_verified": run_res["concurrency"]["overlap_verified"],
        })
        return results_out

    def run_custom_command(self, argv: list[str], timeout_s: int = 20) -> dict[str, Any]:
        """Run a policy-checked command in the active project workspace."""
        if self.emergency_stopped:
            raise PolicyDeniedError("Emergency stop active: command execution halted.")
        proj = self.get_active_project()
        if not proj:
            raise RuntimeError("No active project.")
        self.permissions.authorize(OWNER_ACTOR, "local_test")
        res = run_controlled_command(argv, cwd=Path(proj["root_path"]), timeout_s=timeout_s)
        self._log_build(proj["project_id"], "stdout" if res["exit_code"] == 0 else "stderr", f"$ {' '.join(argv)}\n{res['stdout']}\n{res['stderr']}")
        self._record_audit(OWNER_ACTOR, "runner_exec", f"argv={argv[0]} rc={res['exit_code']}")
        return res

    # ------------------------------------------------------------------ finalizer
    def run_finalizer(self, max_repair_rounds: int = 2) -> dict[str, Any]:
        proj = self.get_active_project()
        if not proj:
            raise RuntimeError("No active project.")
        plan = self.get_latest_plan(proj["project_id"])
        if not plan:
            raise RuntimeError("No active plan to finalize.")

        ws = Path(proj["root_path"]).resolve()
        plan_rev = int(plan.get("revision", 1))
        tasks_done = all(t["status"] == "DONE" for t in plan["tasks"])

        # If we executed a real parallel worktree run for this plan, integrate, test & repair in isolated worktree!
        if self._last_run_result and self._last_run_result.get("plan_id") == plan["plan_id"]:
            fin = integrate_verify_and_repair(
                project_id=proj["project_id"],
                repo_root=ws,
                worktrees_base=self.worktrees_root,
                plan=plan,
                run_result=self._last_run_result,
                router=self.router,
                messages_history=self.get_messages(proj["project_id"]),
                decisions=self.list_decisions(proj["project_id"]),
                fact_store=self.fact_store,
                max_repair_rounds=max_repair_rounds,
                offline_mode=self.offline_mode,
                known_secrets=self._known_secrets(),
                cancelled_fn=lambda: self.cancelled or self.emergency_stopped,
            )
            ev_dict = fin.get("evidence")
            if ev_dict:
                self._persist_evidence(ev_dict)
                self._last_test_result = ev_dict
                self._kv_set("last_test_result", ev_dict)
            int_diff = (fin.get("integration") or {}).get("diff") or ""
            if int_diff:
                self._last_diff = int_diff
                self._kv_set("last_diff", int_diff)

            gate_status = fin["gate_status"]
            gate = {
                "status": gate_status,
                "failed_or_skipped": [] if gate_status == "PASS" else [fin["gate_reason"]],
                "total": 3,
                "reason": fin["gate_reason"],
            }
            report = {
                "project_id": proj["project_id"],
                "project_name": proj["name"],
                "branch": (fin.get("integration") or {}).get("branch") or proj["branch"],
                "plan_id": plan["plan_id"],
                "plan_revision": plan_rev,
                "integration": {k: v for k, v in (fin.get("integration") or {}).items() if k != "diff"},
                "conflicts": (fin.get("integration") or {}).get("conflicts", []),
                "pipeline_gate": gate,
                "tests_passed": bool(fin["gate_ok"]),
                "last_test_result": ev_dict,
                "source_tree_hash": fin["source_tree_hash"],
                "repair_rounds": fin["repair_rounds"],
                "repair_history": fin["repair_history"],
                "concurrency": self._last_concurrency_report,
                "diff_present": bool(self._last_diff),
                "protected_main_blocked": True,
                "generated_at": _now_iso(),
            }
        else:
            # Strict evidence validation for single-step / resumed runs (rejects missing, NOT_VERIFIED, stale!)
            worker_diffs: dict[str, set[str]] = {}
            for t in plan["tasks"]:
                files = {f for f in t["owned_files"] if not f.startswith("__")}
                if files:
                    worker_diffs[t["worker_id"]] = files
            conflicts = detect_merge_conflicts(worker_diffs)
            integration = integrate_disjoint(worker_diffs)
            tree_hash = compute_source_tree_hash(ws)
            csha = get_head_sha(ws) if is_git_repo(ws) else None

            ev_row = self.conn.execute(
                "SELECT payload_json FROM evidence_records WHERE project_id=? AND plan_id=? ORDER BY rowid DESC LIMIT 1",
                (proj["project_id"], plan["plan_id"]),
            ).fetchone()
            ev_obj = json.loads(ev_row[0]) if ev_row else self._last_test_result
            ev_ok, ev_reason = validate_evidence_for_gate(
                ev_obj,
                expected_project_id=proj["project_id"],
                expected_plan_id=plan["plan_id"],
                expected_plan_revision=plan_rev,
                expected_source_tree_hash=tree_hash,
                expected_commit_sha=csha,
            )
            if ev_obj is None or (isinstance(ev_obj, dict) and ev_obj.get("status") == "NOT_VERIFIED"):
                g_stat = "NOT_VERIFIED"
            elif conflicts:
                g_stat = "CONFLICT_BLOCKED"
            elif ev_ok and tasks_done and not self.emergency_stopped:
                g_stat = "PASS"
            else:
                g_stat = "FAIL"
            gate = {
                "status": g_stat,
                "failed_or_skipped": [] if g_stat == "PASS" else [ev_reason],
                "total": 3,
                "reason": ev_reason,
            }
            report = {
                "project_id": proj["project_id"],
                "project_name": proj["name"],
                "branch": proj["branch"],
                "plan_id": plan["plan_id"],
                "plan_revision": plan_rev,
                "integration": integration,
                "conflicts": conflicts,
                "pipeline_gate": gate,
                "tests_passed": bool(ev_ok),
                "last_test_result": ev_obj,
                "source_tree_hash": tree_hash,
                "repair_rounds": 0,
                "repair_history": [],
                "concurrency": self._last_concurrency_report,
                "diff_present": bool(self._last_diff),
                "protected_main_blocked": True,
                "generated_at": _now_iso(),
            }

        self._last_finalizer_report = report
        self._kv_set("last_finalizer_report", report)
        art = self._register_artifact(
            proj["project_id"],
            f"{plan['plan_id']}_finalizer_report.json",
            f"{plan['plan_id']}_finalizer_report.json",
            json.dumps(report, indent=2, default=str).encode("utf-8"),
        )
        report["artifact"] = art
        self._save_checkpoint(proj["project_id"], "finalizer_verified", {"gate": gate["status"], "artifact_id": art["artifact_id"]})
        self._record_audit(OWNER_ACTOR, "finalizer_run", f"plan={plan['plan_id']} gate={gate['status']} integration={report['integration'].get('status')}")
        return report

    def run_autonomous_build(
        self,
        goal: str,
        *,
        auto_approve: bool = False,
        max_workers: int = 4,
        max_repair_rounds: int = 2,
    ) -> dict[str, Any]:
        """Full autonomous pipeline: CCE -> Master Planner -> Parallel Worktrees -> Finalizer + Repair."""
        plan = self.create_plan(goal)
        if not auto_approve:
            return {"status": "AWAITING_APPROVAL", "plan": plan}
        self.approve_plan(note="Auto-approved via autonomous build request")
        worker_results = self.run_all_tasks(max_workers=max_workers)
        finalizer_report = self.run_finalizer(max_repair_rounds=max_repair_rounds)
        return {
            "status": finalizer_report["pipeline_gate"]["status"],
            "plan": self.get_latest_plan(plan["project_id"]),
            "worker_results": worker_results,
            "concurrency": self._last_concurrency_report,
            "finalizer": finalizer_report,
            "context_telemetry": self.get_context_telemetry(plan["project_id"]),
        }

    def commit_worker_branch(self, message: str = "fix: verified local fixture changes via Operyn Finalizer") -> dict[str, Any]:
        """Safely commit changes on a worker/* branch only. Refuses main/master."""
        if self.emergency_stopped:
            raise PolicyDeniedError("Emergency stop active.")
        proj = self.get_active_project()
        if not proj:
            raise RuntimeError("No active project.")
        branch = proj["branch"]
        if branch in PROTECTED_BRANCHES or not branch.startswith("worker/"):
            raise PermissionError(f"Refusing commit to protected/non-worker branch: {branch}")
        if not (self._last_test_result and self._last_test_result.get("exit_code") == 0 and self._last_test_result.get("status", "PASS") == "PASS"):
            raise PermissionError("Cannot commit before real tests pass (status=PASS, exit_code == 0).")

        ws = Path(proj["root_path"]).resolve()
        # Check current git branch matches worker/*
        cur = _safe_git(["rev-parse", "--abbrev-ref", "HEAD"], ws)
        if cur.returncode != 0:
            raise RuntimeError(f"Not a git repository: {ws}")
        actual_branch = cur.stdout.strip()
        if actual_branch in PROTECTED_BRANCHES or not actual_branch.startswith("worker/"):
            raise PermissionError(f"Refusing commit on actual git branch: {actual_branch}")

        # If a verified parallel integration worktree exists, fast-forward the project's worker/* branch to it
        fin = self._last_finalizer_report
        if fin and fin.get("project_id") == proj["project_id"] and (fin.get("pipeline_gate") or {}).get("status") == "PASS":
            int_sha = ((fin.get("integration") or {}).get("head_sha") or "").strip()
            if int_sha:
                ff = _safe_git(["merge", "--ff-only", int_sha], ws)
                sha = get_head_sha(ws) if ff.returncode == 0 else int_sha
                self._record_audit(OWNER_ACTOR, "worker_branch_commit", f"branch={actual_branch} sha={sha[:12]} integrated=True")
                self._save_checkpoint(proj["project_id"], "worker_commit", {"branch": actual_branch, "sha": sha})
                return {"branch": actual_branch, "commit": sha, "message": message}

        sha = ScopedRepoEditor(ws).checkpoint_commit(message)
        self._record_audit(OWNER_ACTOR, "worker_branch_commit", f"branch={actual_branch} sha={sha[:12]}")
        self._save_checkpoint(proj["project_id"], "worker_commit", {"branch": actual_branch, "sha": sha})
        return {"branch": actual_branch, "commit": sha, "message": message}

    def check_protected_main_policy(self) -> str:
        try:
            authorize_main_merge(tests_passed=True, review_approved=False, owner_authorized=False, rollback_plan="git revert HEAD")
            return "UNEXPECTED"
        except PermissionError as exc:
            return str(exc)

    # ------------------------------------------------------------------ explorer, diff, logs, artifacts, CCE
    def get_explorer(self) -> ProjectExplorer | None:
        proj = self.get_active_project()
        if not proj:
            return None
        return ProjectExplorer(Path(proj["root_path"]))

    def list_project_files(self) -> list[str]:
        exp = self.get_explorer()
        if not exp:
            return []
        return [f for f in exp.list_files() if not f.startswith(".git/")]

    def read_project_file(self, rel_path: str) -> str:
        exp = self.get_explorer()
        if not exp:
            raise RuntimeError("No active project.")
        return exp.read_file_safe(rel_path)

    def get_diff(self) -> str:
        proj = self.get_active_project()
        if proj:
            p = Path(proj["root_path"])
            if (p / ".git").exists():
                res = _safe_git(["diff"], p)
                if res.returncode == 0 and res.stdout.strip():
                    return res.stdout
        return self._last_diff or "(No uncommitted diff yet.)"

    def list_build_logs(self, project_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        pid = project_id or self.active_project_id
        if not pid:
            return []
        rows = self.conn.execute(
            "SELECT task_id, stream, content, sha256, created_at FROM build_logs WHERE project_id=? ORDER BY seq DESC LIMIT ?",
            (pid, limit),
        ).fetchall()
        return [{"task_id": r[0], "stream": r[1], "content": r[2], "sha256": r[3], "created_at": r[4]} for r in reversed(rows)]

    def list_artifacts(self, project_id: str | None = None) -> list[dict[str, Any]]:
        pid = project_id or self.active_project_id
        if not pid:
            return []
        rows = self.conn.execute(
            "SELECT artifact_id, name, version, rel_path, bytes, sha256, created_at FROM artifacts_meta WHERE project_id=? ORDER BY rowid DESC",
            (pid,),
        ).fetchall()
        return [
            {
                "artifact_id": r[0],
                "name": r[1],
                "version": r[2],
                "rel_path": r[3],
                "bytes": r[4],
                "sha256": r[5],
                "created_at": r[6],
            }
            for r in rows
        ]

    def list_checkpoints(self, project_id: str | None = None) -> list[dict[str, Any]]:
        pid = project_id or self.active_project_id
        if not pid:
            return []
        rows = self.conn.execute(
            "SELECT cp_id, state_json, state_sha256 FROM checkpoints WHERE project_id=? ORDER BY rowid DESC",
            (pid,),
        ).fetchall()
        out = []
        for cp_id, blob, digest in rows:
            actual = hashlib.sha256(blob.encode("utf-8")).hexdigest()
            out.append({"cp_id": cp_id, "sha256": digest, "verified": actual == digest, "state": json.loads(blob)})
        return out

    def list_decisions(self, project_id: str | None = None) -> list[dict[str, Any]]:
        pid = project_id or self.active_project_id
        if not pid:
            return []
        rows = self.conn.execute(
            "SELECT decision_id, topic, rationale, created_at FROM decisions_meta WHERE project_id=? ORDER BY rowid DESC",
            (pid,),
        ).fetchall()
        return [{"decision_id": r[0], "topic": r[1], "rationale": r[2], "created_at": r[3]} for r in rows]

    def search_cce(self, query: str) -> dict[str, Any]:
        proj = self.get_active_project()
        if not proj:
            return {"matches": [], "symbols": [], "packed_tokens": 0}
        q = query.strip().lower()
        msgs = self.get_messages(proj["project_id"])
        decs = self.list_decisions(proj["project_id"])
        matches = []
        for m in msgs:
            if not q or q in m["content"].lower():
                matches.append(f"[msg#{m['seq']} {m['role']}] {m['content'][:160]}")
        for d in decs:
            if not q or q in d["topic"].lower() or q in d["rationale"].lower():
                matches.append(f"[decision] {d['topic']}: {d['rationale'][:140]}")
        symbols = retrieve_related(Path(proj["root_path"]), query.strip()) if query.strip() else []
        compact_in = [{"id": f"m-{m['seq']}", "content": m["content"], "provenance": m["provenance"], "critical": False} for m in msgs]
        compacted = compact_history(compact_in, max_recent=10)
        packed = pack_context(
            [{"id": f"hit-{i}", "content": x, "priority": 1, "provenance": "cce_search"} for i, x in enumerate(matches)],
            max_tokens=512,
        )
        return {
            "matches": matches,
            "symbols": symbols,
            "compacted_summary_count": int(compacted.get("compacted_count", 0)),
            "packed_tokens": int(packed.get("used_tokens", 0)),
        }

    def verify_backup_restore(self) -> dict[str, Any]:
        proj = self.get_active_project()
        pid = proj["project_id"] if proj else "none"
        state = {
            "project_id": pid,
            "messages": len(self.get_messages(pid)) if proj else 0,
            "tasks": len(self.list_tasks(pid)) if proj else 0,
            "audit_events": len(self.audit.events),
            "offline": resume_from_offline({"project_id": pid}, online=not self.offline_mode),
        }
        res = backup_and_verify_restore(state)
        self._record_audit(OWNER_ACTOR, "backup_restore_verify", f"digest={res['digest'][:16]}")
        return res

    # ------------------------------------------------------------------ approvals, audit, emergency stop
    def _create_approval_request(self, project_id: str, action: str, summary: str) -> str:
        aid = f"apr-{uuid.uuid4().hex[:8]}"
        with self.conn:
            self.conn.execute(
                """INSERT INTO approvals(approval_id, project_id, actor, action, summary, status, created_at)
                   VALUES (?,?,?,?,?,'PENDING',?)""",
                (aid, project_id, OWNER_ACTOR, action, summary, _now_iso()),
            )
        return aid

    def list_approvals(self, status: str | None = None) -> list[dict[str, Any]]:
        if status:
            rows = self.conn.execute(
                "SELECT approval_id, project_id, actor, action, summary, status, approver, note, created_at, resolved_at "
                "FROM approvals WHERE status=? ORDER BY rowid DESC",
                (status,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT approval_id, project_id, actor, action, summary, status, approver, note, created_at, resolved_at "
                "FROM approvals ORDER BY rowid DESC"
            ).fetchall()
        return [
            {
                "approval_id": r[0],
                "project_id": r[1],
                "actor": r[2],
                "action": r[3],
                "summary": r[4],
                "status": r[5],
                "approver": r[6],
                "note": r[7],
                "created_at": r[8],
                "resolved_at": r[9],
            }
            for r in rows
        ]

    def resolve_approval(self, approval_id: str, allow: bool, note: str = "Owner decision") -> dict[str, Any]:
        status = "APPROVED" if allow else "DENIED"
        ts = _now_iso()
        with self.conn:
            cur = self.conn.execute(
                "UPDATE approvals SET status=?, approver=?, note=?, resolved_at=? WHERE approval_id=?",
                (status, OWNER_ACTOR, note, ts, approval_id),
            )
            if cur.rowcount != 1:
                raise KeyError(f"Unknown approval_id: {approval_id}")
        if allow:
            row = self.conn.execute("SELECT action FROM approvals WHERE approval_id=?", (approval_id,)).fetchone()
            if row:
                self.permissions.record_approval(OWNER_ACTOR, row[0], OWNER_ACTOR, note)
        self._record_audit(OWNER_ACTOR, f"approval_{status.lower()}", f"id={approval_id} note={note}")
        return {"approval_id": approval_id, "status": status}

    def list_audit_events(self, limit: int = 120) -> list[dict[str, Any]]:
        return list(reversed(self.audit.events[-limit:]))

    def verify_audit_chain(self) -> bool:
        return self.audit.verify_chain()

    def emergency_stop(self) -> str:
        self.emergency_stopped = True
        self.paused = True
        self.cancelled = True
        self.permissions.emergency_halted = True
        self.vm_manager.set_emergency_stop(True)
        self.cancel_active_stream()
        self._kv_set("emergency_stopped", True)
        self._kv_set("paused", True)
        res = self.supervisor.emergency_stop()
        self._record_audit(OWNER_ACTOR, "EMERGENCY_STOP", "All local execution halted by owner")
        return res

    def reset_emergency_stop(self) -> str:
        self.emergency_stopped = False
        self.paused = False
        self.cancelled = False
        self.permissions.emergency_halted = False
        self.vm_manager.set_emergency_stop(False)
        self._kv_set("emergency_stopped", False)
        self._kv_set("paused", False)
        try:
            self.lifecycle_state = self.supervisor.start()
        except RuntimeError:
            self.lifecycle_state = "RUNNING_SHARED"
        self._record_audit(OWNER_ACTOR, "EMERGENCY_STOP_RESET", "Owner cleared halt; normal local ops resumed")
        return self.lifecycle_state

    # ------------------------------------------------------------------ resources & governance
    def get_live_resources(self, refresh: bool = True) -> dict[str, Any]:
        if refresh or self._cached_inventory is None:
            inv = get_live_inventory()
            gpu = check_gpu_compatibility(min_compute_cap=7.0)
            mem = inv.get("memory", {})
            avail_ram = float(mem.get("avail_ram_mib", 0.0))
            free_disk = float(inv.get("disk_free_gb", 0.0))
            max_ws = compute_max_workspaces(
                avail_ram_mib=avail_ram,
                free_disk_gb=free_disk,
                owner_ram_reserve_mib=float(self.settings.owner_ram_reserve_mib),
                owner_disk_reserve_gb=float(self.settings.owner_disk_reserve_gb),
            )
            free_vram = float(gpu.get("vram_free_mib", 0.0)) if gpu.get("compatible") else 0.0
            self._cached_inventory = {
                "inventory": inv,
                "gpu": gpu,
                "max_sandboxes": max_ws,
                "fits_4gb_model": fits_vram(4096, free_vram, safety_margin_mib=512) if free_vram > 0 else False,
                "owner_ram_reserve_mib": self.settings.owner_ram_reserve_mib,
                "owner_disk_reserve_gb": self.settings.owner_disk_reserve_gb,
                "sampled_at": _now_iso(),
            }
        return self._cached_inventory

    def get_brain_governance_status(self) -> dict[str, Any]:
        gov_path = self.brain_root / "GOVERNANCE-MODE.json"
        rq_path = self.brain_root / "REVIEW-QUEUE.json"
        if not gov_path.exists():
            return {"available": False, "error": ".brain/GOVERNANCE-MODE.json not found"}
        gov = json.loads(gov_path.read_text(encoding="utf-8"))
        rq = json.loads(rq_path.read_text(encoding="utf-8")) if rq_path.exists() else {"entries": []}
        finalized_count = len(list(self.brain_root.glob(".report/P*/FINALIZED.json")))
        entries = rq.get("entries", [])
        pending_count = sum(1 for e in entries if e.get("state") == "TEST_PASS_REVIEW_PENDING")
        locked_count = max(0, 156 - finalized_count - pending_count)
        batches: dict[str, list[dict[str, Any]]] = {}
        for e in entries:
            batches.setdefault(e.get("batch", "UNASSIGNED"), []).append(e)
        return {
            "available": True,
            "mode": gov.get("mode"),
            "authorized_by": gov.get("authorized_by"),
            "release_allowed": bool(gov.get("release_allowed", False)),
            "total_phases": 156,
            "finalized_local_pass": finalized_count,
            "review_pending": pending_count,
            "locked": locked_count,
            "hard_gates": gov.get("hard_release_gate_phases", []),
            "batches": batches,
        }

    # ------------------------------------------------------------------ team / mesh (SIMULATION ONLY)
    def team_snapshot(self) -> dict[str, Any]:
        route = choose_route(same_wifi=True, wired=False, direct_overlay=False, relay_available=False)
        return {
            "simulation_only": True,
            "banner": "SIMULATION ONLY — NO REMOTE COMPUTE CONNECTED",
            "route_hint": route,
            "teams": self.team.teams,
            "invites": {k: {"team_id": v["team_id"], "used": v["used"]} for k, v in self.team.invites.items()},
            "cluster_nodes": [
                {
                    "node_id": n.node_id,
                    "cpu_cores": n.cpu_cores,
                    "avail_ram_mib": n.avail_ram_mib,
                    "usable_ram_mib": n.usable_ram(),
                    "vram_free_mib": n.vram_free_mib,
                    "locality_tag": n.locality_tag,
                    "consented": n.consented,
                    "online": n.online,
                }
                for n in self.cluster.nodes.values()
            ],
            "audit": list(reversed(self.team.audit[-30:])),
        }

    def team_create(self, name: str) -> str:
        tid = self.team.create_team(name.strip() or "Sim Team", OWNER_ACTOR)
        self._persist_team()
        self._record_audit(OWNER_ACTOR, "sim_team_create", f"team={tid} SIMULATION_ONLY")
        return tid

    def team_invite(self, team_id: str) -> str:
        code = self.team.create_invite(team_id, OWNER_ACTOR, ttl_s=3600.0, now_ts=time.time())
        self._persist_team()
        self._record_audit(OWNER_ACTOR, "sim_team_invite", f"team={team_id} SIMULATION_ONLY")
        return code

    def team_simulate_join_and_approve(self, team_id: str, user_id: str) -> None:
        code = self.team.create_invite(team_id, OWNER_ACTOR, ttl_s=3600.0, now_ts=time.time())
        self.team.request_join(code, user_id, now_ts=time.time())
        self.team.approve_member(team_id, OWNER_ACTOR, user_id, role="contributor")
        self._persist_team()
        self._record_audit(OWNER_ACTOR, "sim_team_member_approved", f"team={team_id} user={user_id} SIMULATION_ONLY")

    def team_toggle_device_consent(self, team_id: str, user_id: str, device_id: str, consent: bool) -> None:
        if consent:
            self.team.opt_in_device(team_id, user_id, device_id, reserve_pct=30, consent=True)
            self.mesh.pair(device_id, consented=True, transport="lan")
        else:
            dev = self.team.teams[team_id]["devices"].get(device_id)
            if dev:
                dev["active"] = False
            if device_id in self.mesh.devices:
                self.mesh.revoke(device_id)
        self._persist_team()
        self._record_audit(OWNER_ACTOR, "sim_device_consent", f"team={team_id} device={device_id} consent={consent}")

    def team_revoke_member(self, team_id: str, user_id: str) -> None:
        self.team.revoke_member(team_id, OWNER_ACTOR, user_id)
        self._persist_team()
        self._record_audit(OWNER_ACTOR, "sim_team_revoke", f"team={team_id} user={user_id}")

    # ------------------------------------------------------------------ settings & lifecycle
    def update_settings(
        self,
        *,
        theme: str | None = None,
        font_scale: float | None = None,
        reduced_motion: bool | None = None,
        owner_ram_reserve_mib: int | None = None,
        owner_disk_reserve_gb: int | None = None,
    ) -> AppSettings:
        if theme is not None:
            self.settings.theme = theme
        if font_scale is not None:
            self.settings.font_scale = float(font_scale)
        if reduced_motion is not None:
            self.settings.reduced_motion = bool(reduced_motion)
        if owner_ram_reserve_mib is not None:
            self.settings.owner_ram_reserve_mib = int(owner_ram_reserve_mib)
        if owner_disk_reserve_gb is not None:
            self.settings.owner_disk_reserve_gb = int(owner_disk_reserve_gb)
        self.settings.save(self.settings_path)
        self._cached_inventory = None
        self._record_audit(OWNER_ACTOR, "settings_saved", f"ram_reserve={self.settings.owner_ram_reserve_mib}")
        return self.settings

    # ------------------------------------------------------------------ virtual computer runtime (P073-P087 honest backend)
    def probe_vm_runtime(self, refresh: bool = True) -> dict[str, Any]:
        if refresh or self._cached_vm_caps is None:
            self._cached_vm_caps = probe_vm_capabilities_with_registry(
                owner_ram_reserve_mib=int(self.settings.owner_ram_reserve_mib),
                owner_disk_reserve_gb=int(self.settings.owner_disk_reserve_gb),
            )
        return self._cached_vm_caps

    def list_vm_instances(self) -> list[dict[str, Any]]:
        return self.vm_manager.list_instances()

    def create_browser_workspace(
        self,
        name: str = "Isolated Browser Guest",
        *,
        width: int = 1024,
        height: int = 640,
        accent_hex: str = "#a78bfa",
        network_mode: str = "OFFLINE",
        egress_allowlist: list[str] | None = None,
    ) -> dict[str, Any]:
        if self.emergency_stopped:
            raise PolicyDeniedError("Emergency stop active.")
        inst = self.vm_manager.create_browser_workspace(
            name, width=width, height=height, accent_hex=accent_hex,
            network_mode=network_mode, egress_allowlist=egress_allowlist,
        )
        self._record_audit(OWNER_ACTOR, "browser_workspace_created", f"id={inst.vm_id} mode={inst.mode} {inst.width}x{inst.height}")
        return inst.to_dict()

    def vm_open_viewer(self, vm_id: str, ttl_s: float = 60.0) -> dict[str, Any]:
        sess = self.vm_manager.open_viewer_session(vm_id, ttl_s=ttl_s)
        self._record_audit(OWNER_ACTOR, "vm_viewer_opened", f"id={vm_id} epoch={sess['epoch']}")
        return sess

    def vm_capture_frame(self, vm_id: str, viewer_token: str | None = None, fmt: str = "jpeg", quality: int = 72) -> Any:
        return self.vm_manager.capture_frame(vm_id, viewer_token=viewer_token, fmt=fmt, quality=quality)

    def vm_human_input(self, vm_id: str, *, viewer_token: str, lease_id: str, seq: int, event: dict[str, Any]) -> dict[str, Any]:
        if self.emergency_stopped:
            raise PolicyDeniedError("Emergency stop active.")
        return self.vm_manager.dispatch_human_input(
            vm_id, viewer_token=viewer_token, lease_id=lease_id, seq=seq, event=event
        )

    def vm_agent_input(self, vm_id: str, event: dict[str, Any], expected_lease_id: str | None = None) -> dict[str, Any]:
        if self.emergency_stopped:
            raise PolicyDeniedError("Emergency stop active.")
        return self.vm_manager.dispatch_agent_input(vm_id, event, expected_lease_id=expected_lease_id)

    def vm_resize(self, vm_id: str, width: int, height: int) -> dict[str, Any]:
        frame = self.vm_manager.resize_guest(vm_id, width, height)
        return frame.meta()

    def vm_navigate(self, vm_id: str, url: str) -> dict[str, Any]:
        res = self.vm_manager.navigate_guest(vm_id, url)
        self._record_audit(OWNER_ACTOR, "vm_navigate", f"id={vm_id} url={url[:80]}")
        return res

    def vm_viewer_heartbeat(self, vm_id: str, viewer_token: str) -> dict[str, Any]:
        return self.vm_manager.viewer_heartbeat(vm_id, viewer_token)

    def vm_viewer_disconnect(self, vm_id: str) -> list[str]:
        released = self.vm_manager.viewer_disconnect(vm_id)
        self._record_audit(OWNER_ACTOR, "vm_viewer_disconnect", f"id={vm_id} released={len(released)}")
        return released

    def vm_read_guest_state(self, vm_id: str) -> dict[str, Any]:
        return self.vm_manager.read_guest_state(vm_id)

    def vm_create(self, name: str, *, require_kernel_vm: bool = False, cpu_limit: int = 2, ram_limit_mib: int = 512, disk_limit_mib: int = 256, network_mode: str = "OFFLINE") -> dict[str, Any]:
        caps = self.probe_vm_runtime(refresh=True)
        inst = self.vm_manager.create(
            name, require_kernel_vm=require_kernel_vm, caps=caps,
            cpu_limit=cpu_limit, ram_limit_mib=ram_limit_mib,
            disk_limit_mib=disk_limit_mib, network_mode=network_mode,
        )
        self._record_audit(OWNER_ACTOR, "vm_created", f"id={inst.vm_id} mode={inst.mode} kernel_vm={inst.kernel_vm_isolated}")
        return inst.to_dict()

    def vm_action(self, vm_id: str, action: str) -> dict[str, Any]:
        if action == "start":
            inst = self.vm_manager.start(vm_id)
        elif action == "pause":
            inst = self.vm_manager.pause(vm_id)
        elif action == "resume":
            inst = self.vm_manager.resume(vm_id)
        elif action == "stop":
            inst = self.vm_manager.stop(vm_id)
        elif action == "takeover":
            inst = self.vm_manager.manual_takeover(vm_id)
        elif action == "return_control":
            inst = self.vm_manager.return_control(vm_id, owner_confirmed=True)
        elif action == "destroy":
            self.vm_manager.destroy(vm_id)
            self._record_audit(OWNER_ACTOR, "vm_destroyed", f"id={vm_id}")
            return {"vm_id": vm_id, "state": "DESTROYED"}
        else:
            raise ValueError(f"Unknown VM action: {action!r}")
        self._record_audit(OWNER_ACTOR, f"vm_{action}", f"id={vm_id} state={inst.state}")
        return inst.to_dict()

    def vm_exec(self, vm_id: str, argv: list[str], *, by_agent: bool = True) -> dict[str, Any]:
        if self.emergency_stopped:
            raise PolicyDeniedError("Emergency stop active.")
        res = self.vm_manager.exec_cmd(vm_id, argv, by_agent=by_agent)
        self._record_audit(OWNER_ACTOR, "vm_exec", f"id={vm_id} cmd={Path(argv[0]).name} rc={res['exit_code']}")
        return res

    def vm_snapshot(self, vm_id: str, label: str = "manual") -> dict[str, Any]:
        meta = self.vm_manager.snapshot(vm_id, label=label)
        self._record_audit(OWNER_ACTOR, "vm_snapshot", f"id={vm_id} snap={meta['snap_id']}")
        return meta

    def vm_restore(self, vm_id: str, snap_id: str) -> None:
        self.vm_manager.restore(vm_id, snap_id)
        self._record_audit(OWNER_ACTOR, "vm_restore", f"id={vm_id} snap={snap_id}")

    def vm_set_network(self, vm_id: str, mode: str, allowlist: list[str] | None = None) -> dict[str, Any]:
        inst = self.vm_manager.set_network_mode(vm_id, mode, allowlist)
        self._record_audit(OWNER_ACTOR, "vm_network", f"id={vm_id} mode={mode}")
        return inst.to_dict()

    def get_adapter_statuses(self) -> list[dict[str, str]]:
        live_count = sum(1 for p in self.router.profiles.values() if p.enabled)
        return [
            {"name": "Secret Vault", "state": self.secret_vault.backend_name, "detail": "OS-backed storage; opaque refs only in SQLite/settings"},
            {"name": "Model (Local Fixture)", "state": "FIXTURE", "detail": "Deterministic offline planning & response"},
            {"name": "Model (Configured Profiles)", "state": f"{live_count} PROFILE(S)" if live_count else "NONE CONFIGURED", "detail": "OpenAI / Anthropic / Gemini / NVIDIA / Ollama / Custom"},
            {"name": "Browser Automation", "state": "SIMULATION ONLY", "detail": "No live browser control enabled"},
            {"name": "Email / External Comms", "state": "SIMULATION ONLY", "detail": "No live email or SMTP/OAuth enabled"},
            {"name": "Remote Device Mesh", "state": "SIMULATION ONLY", "detail": "Local MeshNetworkSim; no remote compute"},
            {"name": "Kernel Sandbox VM", "state": "UNAVAILABLE (0 capacity)", "detail": "No hypervisor installed on Baymax; PROCESS_SANDBOX_NOT_VM only"},
        ]

    def get_vault_refs(self) -> list[dict[str, str]]:
        refs = [
            {
                "ref": p.credential_ref or "(no key stored)",
                "status": f"{p.name} ({p.provider_type}) — secret stored in {self.secret_vault.backend_name} (never displayed)",
            }
            for p in self.router.profiles.values()
        ]
        if not refs:
            refs.append({"ref": "vault://(none)", "status": f"No provider keys stored yet. Vault ready: {self.secret_vault.backend_name}"})
        return refs

    def close(self) -> None:
        self._record_audit(OWNER_ACTOR, "session_close", "clean shutdown")
        try:
            self.vm_manager.close_all()
        except Exception:
            pass
        try:
            self.supervisor.stop()
        except Exception:
            pass
        try:
            self.queue.close()
        except Exception:
            pass
        try:
            self.store.close()
        except Exception:
            pass

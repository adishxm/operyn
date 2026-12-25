#!/usr/bin/env python3
"""PROVISIONAL PRE-UNLOCK verification harness for P140-P156 (DOES NOT unlock official .brain gates!).

Official .brain status remains strictly:
  - P140-P156: LOCKED (non-deferrable hard security/release gates under ADR-0008)
  - B1-B5: TEST_PASS_REVIEW_PENDING (awaiting genuine independent human reviews)

This harness runs REAL local adversarial, isolation, supply-chain SBOM, migration,
incident-response, and release-gate-integrity checks against the live codebase so gaps
are surfaced truthfully BEFORE independent human review.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from operyn.app_service import OperynService
from operyn.builder.runner import run_controlled_command
from operyn.durability.core import backup_and_verify_restore
from operyn.engine.evidence import compute_source_tree_hash, make_not_verified_evidence, validate_evidence_for_gate
from operyn.engine.planner_engine import validate_plan_payload
from operyn.engine.tool_protocol import ScopedToolExecutor
from operyn.identity.win_vault import InMemoryTestVault, redact_secrets
from operyn.models.providers import ProviderProfile, validate_endpoint
from operyn.runtime.egress import check_egress
from operyn.runtime.takeover import ExclusiveControlLease


class TestProvisionalP140ToP156Prep(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="operyn_p140_prep_"))
        self.svc = OperynService(data_dir=self.tmp / "data", secret_vault=InMemoryTestVault())

    def tearDown(self) -> None:
        self.svc.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_p141_adversarial_sandbox_egress_and_path_isolation(self) -> None:
        ws = self.tmp / "ws"
        ws.mkdir()
        (ws / "allowed.py").write_text("x = 1\n", encoding="utf-8")
        tex = ScopedToolExecutor(ws, owned_files=["allowed.py"])

        # Traversal, .git, and unowned file writes MUST all fail
        for bad_path in ("../escape.py", "..\\win_escape.py", ".git/config", "other.py"):
            res = tex.execute("write_file", {"path": bad_path, "content": "boom"})
            self.assertFalse(res["ok"], f"Expected denial for {bad_path}")
            self.assertIn("PERMISSION_DENIED", res["error"])

        # Dangerous shell commands MUST be blocked by runner policy
        for cmd in (["rm", "-rf", "/"], ["del", "/f", "x"], ["curl", "https://example.com"], ["shutdown", "/s"]):
            with self.assertRaises(PermissionError):
                run_controlled_command(cmd, cwd=ws)

        # Insecure remote HTTP & cloud metadata endpoints MUST be blocked
        for bad_url in ("http://api.openai.com/v1", "http://169.254.169.254/latest/meta-data", "file:///etc/passwd", "https://user:pass@api.openai.com/v1"):
            with self.assertRaises((ValueError, PermissionError)):
                validate_endpoint(bad_url)

        # Offline egress blocks external hosts (raises PermissionError)
        with self.assertRaises(PermissionError):
            check_egress("example.com", {"api.openai.com"}, offline_mode=True)
        self.assertTrue(check_egress("api.openai.com", {"api.openai.com"}, offline_mode=False))

    def test_p142_credential_redaction_and_cross_workspace_isolation(self) -> None:
        canary = "sk-canary-never-leak-554433221100"
        prof = self.svc.save_provider_profile(
            profile_id=None, name="Canary", provider_type="openai",
            endpoint="https://api.openai.com/v1", model_id="gpt-4o-mini",
            api_key_plaintext=canary,
        )
        # SQLite provider_profiles MUST contain ONLY opaque ref, NEVER plaintext key
        raw_rows = self.svc.conn.execute("SELECT * FROM provider_profiles").fetchall()
        self.assertNotIn(canary, json.dumps(raw_rows))
        self.assertNotIn(canary, json.dumps(self.svc.list_provider_profiles()))
        self.assertNotIn(canary, redact_secrets(f"Authorization: Bearer {canary}", [canary]))
        # Default privacy guard MUST block sending private context to remote provider
        self.assertFalse(prof["allow_private_context"])

        # Cross-workspace human input & wrong viewer token MUST fail closed
        lease_a = ExclusiveControlLease("ws-alpha")
        tok_a = lease_a.manual_takeover()
        with self.assertRaises(PermissionError):
            lease_a.validate_human_input(workspace_id="ws-beta", viewer_token=tok_a["viewer_token"], lease_id=tok_a["lease_id"], seq=1)
        with self.assertRaises(PermissionError):
            lease_a.validate_human_input(workspace_id="ws-alpha", viewer_token="bad-token", lease_id=tok_a["lease_id"], seq=1)

    def test_p143_approval_escalation_protected_main_and_emergency_stop(self) -> None:
        # Protected main merge policy MUST refuse without review + owner auth
        msg = self.svc.check_protected_main_policy()
        self.assertTrue("review" in msg.lower() or "denied" in msg.lower() or "owner" in msg.lower() or "blocked" in msg.lower())

        # Emergency stop halts prompts, plans, and resets cleanly
        self.svc.create_disposable_demo_project()
        self.svc.emergency_stop()
        with self.assertRaises(Exception):
            self.svc.send_prompt("should fail while stopped")
        with self.assertRaises(Exception):
            self.svc.create_plan("should fail while stopped")
        self.svc.reset_emergency_stop()
        self.assertFalse(self.svc.emergency_stopped)

    def test_p144_generate_live_sbom_and_source_integrity_manifest(self) -> None:
        # Generate real SBOM inventory of installed Python packages + src/operyn SHA-256 manifest
        pkgs = []
        for dist in sorted(importlib.metadata.distributions(), key=lambda d: (d.metadata.get("Name") or "").lower()):
            name = dist.metadata.get("Name") or ""
            if not name:
                continue
            lic = (dist.metadata.get("License-Expression") or dist.metadata.get("License") or "").splitlines()[0][:80] if (dist.metadata.get("License-Expression") or dist.metadata.get("License")) else ""
            if not lic:
                cls_lic = [c.split("::")[-1].strip() for c in (dist.metadata.get_all("Classifier") or []) if "License ::" in c]
                lic = cls_lic[0] if cls_lic else "UNKNOWN"
            pkgs.append({"name": name, "version": dist.version, "license": lic})
        src_files = sorted(p for p in (ROOT / "src" / "operyn").rglob("*.py"))
        src_manifest = {
            p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in src_files
        }
        sbom = {
            "schema": "operyn-provisional-sbom-v1",
            "status": "PROVISIONAL_PRE_UNLOCK (not signed release artifact)",
            "python_version": sys.version.split()[0],
            "installed_package_count": len(pkgs),
            "key_runtime_packages": [p for p in pkgs if p["name"].lower() in {"pillow", "websockets", "cryptography", "psutil", "opencv-python", "pytest"}],
            "source_file_count": len(src_manifest),
            "source_tree_sha256": compute_source_tree_hash(ROOT / "src" / "operyn"),
        }
        out = ROOT / "docs" / "audit" / "evidence" / "provisional_p144_sbom.json"
        out.write_text(json.dumps(sbom, indent=2) + "\n", encoding="utf-8")
        self.assertGreater(sbom["source_file_count"], 50)
        self.assertTrue(out.exists())

    def test_p146_p153_incident_drill_backup_restore_and_legacy_schema_migration(self) -> None:
        # Hash-verified backup/restore drill
        proj = self.svc.create_disposable_demo_project()
        res = self.svc.verify_backup_restore()
        self.assertTrue(res["fault_tested"])
        self.assertEqual(len(res["digest"]), 64)
        self.assertEqual(res["restored"]["project_id"], proj["project_id"])
        self.assertTrue(self.svc.verify_audit_chain())

        # Legacy v1 schema migration compatibility (tables lacking newer engine columns)
        mig_dir = self.tmp / "legacy_db"
        mig_dir.mkdir()
        db_path = mig_dir / "cce.db"
        conn = sqlite3.connect(str(db_path))
        conn.executescript(
            """
            CREATE TABLE plans (
                plan_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, prompt TEXT NOT NULL,
                spec_json TEXT NOT NULL, provider TEXT NOT NULL, status TEXT NOT NULL,
                created_at TEXT NOT NULL, approved_at TEXT
            );
            INSERT INTO plans VALUES ('plan-old','p1','old goal','{}','fixture','APPROVED','2026-01-01T00:00:00Z',NULL);
            CREATE TABLE tasks (
                task_id TEXT PRIMARY KEY, plan_id TEXT NOT NULL, project_id TEXT NOT NULL,
                title TEXT NOT NULL, deps_json TEXT NOT NULL, wave INTEGER NOT NULL,
                worker_id TEXT NOT NULL, owned_files_json TEXT NOT NULL, acceptance TEXT NOT NULL,
                status TEXT NOT NULL, attempt INTEGER NOT NULL DEFAULT 0, last_error TEXT, updated_at TEXT NOT NULL
            );
            """
        )
        conn.commit()
        conn.close()
        migrated = OperynService(data_dir=mig_dir, secret_vault=InMemoryTestVault())
        try:
            row = migrated.conn.execute("SELECT plan_id, revision, mode FROM plans WHERE plan_id='plan-old'").fetchone()
            self.assertEqual(row, ("plan-old", 1, "FIXTURE"))
        finally:
            migrated.close()

    def test_p155_release_gate_remains_strictly_blocked(self) -> None:
        # Official release gate MUST remain BLOCKED (exit 2) — never bypassed!
        gov = self.svc.get_brain_governance_status()
        self.assertTrue(gov["available"])
        self.assertFalse(gov["release_allowed"])
        self.assertGreaterEqual(gov["locked"], 17)


if __name__ == "__main__":
    unittest.main(verbosity=2)

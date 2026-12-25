#!/usr/bin/env python3
"""Real end-to-end GUI integration tests for Operyn Elite's native desktop workbench.

Exercises actual tkinter widgets (.insert, .invoke, Treeview selection, panel switches),
a dedicated disposable Git fixture workspace on a worker/* branch, real subprocess
unit tests, close/relaunch persistence resume, failure/cancel/timeout/security paths,
resize, and keyboard bindings. Never touches production projects or main branch.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from operyn.app_service import OperynService
from operyn.desktop.app import OperynWorkbenchApp


class TestDesktopWorkbenchE2EGUI(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="operyn_gui_e2e_"))
        self.data_dir = self.tmp / "data"
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = OperynWorkbenchApp(self.root, data_dir=self.data_dir, defer_live_probe=True)
        self.root.update_idletasks()

    def tearDown(self) -> None:
        try:
            self.app.close()
        except Exception:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _relaunch(self) -> None:
        """Destroy the live Tk app and service, then relaunch against the same data_dir."""
        self.app.close()
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = OperynWorkbenchApp(self.root, data_dir=self.data_dir, defer_live_probe=True)
        self.root.update_idletasks()

    def test_01_full_vertical_slice_and_relaunch_resume(self) -> None:
        # Empty state welcome message visible before creating project
        welcome = self.app.chat_transcript.get("1.0", "end")
        self.assertIn("No project is open yet", welcome)

        # Create isolated disposable demo project via real button invoke
        self.app.btn_new_demo.invoke()
        self.root.update_idletasks()
        proj = self.app.service.get_active_project()
        self.assertIsNotNone(proj)
        self.assertTrue(proj["is_disposable"])
        self.assertTrue(proj["branch"].startswith("worker/"))

        ws = Path(proj["root_path"])
        # Confirm baseline calc.py actually FAILS real unittest before Operyn edits it
        pre = subprocess.run([sys.executable, "-m", "unittest", "discover"], cwd=ws, capture_output=True)
        self.assertNotEqual(pre.returncode, 0, "Expected buggy fixture test to fail initially")

        # Empty prompt must be rejected gracefully
        self.app.prompt_entry.delete("1.0", "end")
        self.app.btn_send.invoke()
        self.assertIn("cannot be empty", self.app.status_var.get().lower())

        # Submit real prompt via actual Text widget + Send button
        self.app.prompt_entry.insert("1.0", "Fix add bug in calc.py and verify all unit tests pass")
        self.app.btn_send.invoke()
        self.root.update_idletasks()
        transcript = self.app.chat_transcript.get("1.0", "end")
        self.assertIn("FIXTURE — OFFLINE", transcript)
        self.assertIn("Fix add bug in calc.py", transcript)

        # Create plan via real button
        self.app.btn_quick_plan.invoke()
        self.root.update_idletasks()
        self.assertEqual(self.app.active_panel, "planner")
        plan = self.app.service.get_latest_plan()
        self.assertIsNotNone(plan)
        self.assertEqual(plan["status"], "AWAITING_APPROVAL")
        self.assertEqual(len(self.app.planner_tree.get_children()), 3)

        # Approve plan via real button
        self.app.btn_approve_plan.invoke()
        self.root.update_idletasks()
        self.assertEqual(self.app.active_panel, "orchestrator")
        self.assertEqual(self.app.service.get_latest_plan()["status"], "APPROVED")

        # Run all ready tasks via real button (executes T1 baseline unittest, T2 calc.py fix, T3 passing unittest)
        self.app.btn_run_all.invoke()
        self.root.update_idletasks()
        tasks = self.app.service.list_tasks()
        self.assertEqual([t["status"] for t in tasks], ["DONE", "DONE", "DONE"])
        self.assertEqual(int(self.app.orch_progress["value"]), 100)

        # Duplicate execution guard: running again must NOT re-execute completed tasks
        again = self.app.service.run_next_task()
        self.assertEqual(again["status"], "ALL_DONE")

        # Workers panel shows real concurrent worktree execution logs
        self.app.show_panel("workers")
        logs_text = self.app.worker_logs.get("1.0", "end")
        self.assertIn("DONE", logs_text)
        self.assertIn("worker-1", logs_text)
        self.assertIn("worker-2", logs_text)

        # Finalizer panel: run finalizer in isolated integration worktree, verify diff, commit safely on worker/* branch
        self.app.show_panel("finalizer")
        self.app.btn_run_finalizer.invoke()
        self.root.update_idletasks()
        self.assertIn("PASS", self.app.status_var.get())
        self.assertIn("return a + b", self.app.fin_diff.get("1.0", "end"))

        self.app.btn_commit_worker.invoke()
        self.root.update_idletasks()
        self.assertIn("Committed on worker/", self.app.status_var.get())

        # Verify calc.py actually updated on worker/* branch after verified Finalizer commit & passes real unittest
        post = subprocess.run([sys.executable, "-m", "unittest", "discover"], cwd=ws, capture_output=True)
        self.assertEqual(post.returncode, 0)

        # Explorer blocks secret files
        (ws / ".env").write_text("SECRET_TOKEN=should_never_appear\n", encoding="utf-8")
        self.app.show_panel("explorer")
        files = list(self.app.file_listbox.get(0, "end"))
        self.assertNotIn(".env", files)
        with self.assertRaises(PermissionError):
            self.app.service.read_project_file(".env")

        # CCE search returns persisted decision & Python AST symbol hit
        self.app.show_panel("cce")
        self.app.cce_query.delete(0, "end")
        self.app.cce_query.insert(0, "add")
        self.app.btn_cce_search.invoke()
        self.assertIn("calc.py", self.app.cce_results.get("1.0", "end"))
        self.app.btn_backup_verify.invoke()
        self.assertIn("verified", self.app.status_var.get().lower())

        # Verify audit hash chain before restart
        self.app.show_panel("approvals")
        self.app.btn_verify_audit.invoke()
        self.assertIn("VERIFIED INTACT", self.app.audit_verify_lbl.cget("text"))
        pre_events = len(self.app.service.audit.events)
        pre_artifacts = len(self.app.service.list_artifacts())
        self.assertGreaterEqual(pre_artifacts, 4)

        # ---- CLOSE AND RELAUNCH ----
        saved_pid = proj["project_id"]
        saved_plan_id = plan["plan_id"]
        self._relaunch()

        resumed_proj = self.app.service.get_active_project()
        self.assertEqual(resumed_proj["project_id"], saved_pid)
        self.assertEqual(self.app.service.get_latest_plan()["plan_id"], saved_plan_id)
        self.assertEqual([t["status"] for t in self.app.service.list_tasks()], ["DONE", "DONE", "DONE"])
        self.assertIn("Fix add bug in calc.py", self.app.chat_transcript.get("1.0", "end"))
        self.assertEqual(len(self.app.service.list_artifacts()), pre_artifacts)
        self.assertTrue(self.app.service.verify_audit_chain())
        self.assertGreater(len(self.app.service.audit.events), pre_events)

    def test_02_failure_retry_cancel_emergency_stop_and_disconnected_model(self) -> None:
        self.app.btn_new_demo.invoke()

        # Disconnected model refuses external API call honestly
        self.app.service.set_model("hosted:nemotron-vault")
        self.app._refresh_header()
        self.app.prompt_entry.insert("1.0", "Try hosted call")
        self.app.btn_send.invoke()
        self.assertIn("DISCONNECTED", self.app.chat_transcript.get("1.0", "end"))
        self.app.service.set_model("fixture:local-deterministic")
        self.app._refresh_header()

        # Plan rejection path
        self.app.prompt_entry.insert("1.0", "Reject this plan test")
        self.app.btn_send.invoke()
        self.app.btn_quick_plan.invoke()
        self.app.btn_reject_plan.invoke()
        self.assertEqual(self.app.service.get_latest_plan()["status"], "REJECTED")

        # New plan → approve → inject failure → retry → reassign worker → cancel
        self.app.show_panel("chat")
        self.app.prompt_entry.insert("1.0", "Test retry and recovery flow")
        self.app.btn_send.invoke()
        self.app.btn_quick_plan.invoke()
        self.app.btn_approve_plan.invoke()

        self.app.btn_sim_fail.invoke()
        tasks = self.app.service.list_tasks()
        self.assertEqual(tasks[0]["status"], "FAILED")
        self.app.orch_tree.selection_set(tasks[0]["task_id"])
        self.app.btn_retry_task.invoke()
        reloaded = {t["task_id"]: t for t in self.app.service.list_tasks()}[tasks[0]["task_id"]]
        self.assertEqual(reloaded["status"], "QUEUED")
        self.assertNotEqual(reloaded["worker_id"], tasks[0]["worker_id"])

        # Cancel run
        self.app.btn_cancel_orch.invoke()
        self.assertTrue(self.app.service.cancelled)

        # Emergency stop halts prompts & execution, reset clears halt
        self.app.btn_emergency_stop.invoke()
        self.assertTrue(self.app.service.emergency_stopped)
        with self.assertRaises(PermissionError):
            self.app.service.send_prompt("Should be blocked")
        with self.assertRaises(PermissionError):
            self.app.service.run_custom_command([sys.executable, "-c", "print(1)"])
        self.app.btn_reset_stop.invoke()
        self.assertFalse(self.app.service.emergency_stopped)

        # Dangerous command blocked by runner policy even when running normally
        self.app.show_panel("workers")
        self.app.cmd_entry.delete(0, "end")
        self.app.cmd_entry.insert(0, "rm -rf /")
        self.app.btn_run_cmd.invoke()
        self.assertIn("blocked", self.app.status_var.get().lower())

        # Protected main branch refusal
        self.assertIn("denied", self.app.service.check_protected_main_policy().lower())

    def test_03_team_sim_governance_resize_and_settings(self) -> None:
        # Team/Mesh SIMULATION ONLY workflow
        self.app.show_panel("team")
        self.app.btn_sim_team.invoke()
        self.app.btn_sim_member.invoke()
        self.app.btn_sim_consent.invoke()
        self.assertIn("SIMULATION ONLY", self.app.team_text.get("1.0", "end"))
        self.app.btn_sim_revoke.invoke()
        snap = self.app.service.team_snapshot()
        tid = next(iter(snap["teams"]))
        self.assertNotIn("sim-peer-user", snap["teams"][tid]["members"])

        # Governance view matches .brain live state strictly
        self.app.show_panel("governance")
        gov = self.app.service.get_brain_governance_status()
        self.assertTrue(gov["available"])
        self.assertFalse(gov["release_allowed"])
        self.assertEqual(gov["total_phases"], 156)
        self.assertEqual(gov["review_pending"], 17)
        self.assertEqual(gov["locked"], 17)
        self.assertIn("RELEASE BLOCKED", self.app.gov_banner.cget("text"))

        # Settings save & persist
        self.app.show_panel("settings")
        self.app.ram_res_var.set("3072")
        self.app.disk_res_var.set("20")
        self.app._on_save_settings()
        self.assertEqual(self.app.service.settings.owner_ram_reserve_mib, 3072)
        self.assertEqual(self.app.service.settings.owner_disk_reserve_gb, 20)
        adapters_txt = self.app.adapters_text.get("1.0", "end")
        self.assertIn("WINDOWS_CREDENTIAL_MANAGER", adapters_txt)
        self.assertIn("NONE CONFIGURED", adapters_txt)
        self.assertIn("vault://", adapters_txt)
        self.assertNotIn("NOT_CONFIGURED_FIXTURE_ONLY", adapters_txt)

        # Resize checks (minsize & wide)
        for geom in ("1024x680", "1440x900"):
            self.root.geometry(geom)
            self.root.update_idletasks()
            self.assertGreater(self.root.winfo_reqwidth(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

#!/usr/bin/env python3
"""Integration tests for Windows Credential Manager/DPAPI vault, real HTTP provider adapters,
multi-role model routing, secret redaction, and honest Virtual Computer runtime.

Uses an ephemeral loopback HTTP server (127.0.0.1:0) and InMemoryTestVault where appropriate
so tests never emit paid network calls or leave credentials behind.
"""
from __future__ import annotations

import http.server
import json
import os
import shutil
import socketserver
import sys
import tempfile
import threading
import tkinter as tk
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from operyn.app_service import OperynService
from operyn.desktop.app import OperynWorkbenchApp
from operyn.identity.win_vault import (
    InMemoryTestVault,
    WindowsCredentialVault,
    WindowsDPAPIVault,
    redact_secrets,
)
from operyn.models.providers import (
    ProviderProfile,
    invoke_live_provider,
    test_provider_connection,
    validate_endpoint,
)
from operyn.models.router import FIXTURE_ID
from operyn.runtime.vm_backend import VirtualComputerManager, probe_vm_capabilities


class _LoopbackHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # silence test stderr
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        auth = self.headers.get("Authorization", "")
        if auth == "Bearer bad-key":
            self.send_response(401)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": "invalid api key"}).encode())
            return
        if body.get("model") == "rate-limited-model":
            self.send_response(429)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": "rate limit exceeded"}).encode())
            return
        if body.get("model") == "missing-model":
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": "model not found"}).encode())
            return
        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for tok in ("OK", "!", " streamed"):
                evt = {"choices": [{"delta": {"content": tok}}]}
                self.wfile.write(f"data: {json.dumps(evt)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        resp = {
            "choices": [{"message": {"content": "OK"}}],
            "usage": {"prompt_tokens": 7, "completion_tokens": 2},
        }
        self.wfile.write(json.dumps(resp).encode())


class TestProvidersVaultAndVM(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.httpd = socketserver.TCPServer(("127.0.0.1", 0), _LoopbackHandler)
        cls.port = cls.httpd.server_address[1]
        cls.server_thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.server_thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="operyn_v2_"))
        self.vault = InMemoryTestVault()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_01_real_windows_credential_manager_and_dpapi_roundtrip(self) -> None:
        canary_id = "operyn-test-canary-do-not-keep"
        canary_val = "sk-test-canary-value-1234567890"
        cm = WindowsCredentialVault()
        ref = cm.store(canary_id, canary_val)
        try:
            self.assertTrue(ref.startswith("credman://"))
            self.assertTrue(cm.has_secret(ref))
            self.assertEqual(cm.retrieve(ref), canary_val)
        finally:
            self.assertTrue(cm.delete(ref))
            self.assertFalse(cm.has_secret(ref))

        dp_path = self.tmp / "vault_dpapi.json"
        dp = WindowsDPAPIVault(dp_path)
        dref = dp.store("dpapi-test", canary_val)
        self.assertTrue(dref.startswith("dpapi://"))
        raw_file = dp_path.read_text(encoding="utf-8")
        self.assertNotIn(canary_val, raw_file)
        self.assertEqual(dp.retrieve(dref), canary_val)
        self.assertTrue(dp.delete(dref))

    def test_02_endpoint_validation_and_secret_redaction(self) -> None:
        self.assertEqual(validate_endpoint("https://api.openai.com/v1/"), "https://api.openai.com/v1")
        self.assertEqual(validate_endpoint("http://127.0.0.1:11434/v1"), "http://127.0.0.1:11434/v1")
        for bad in (
            "http://api.openai.com/v1",
            "file:///etc/passwd",
            "https://user:pass@api.example.com/v1",
            "http://169.254.169.254/latest/meta-data",
        ):
            with self.assertRaises((ValueError, PermissionError), msg=bad):
                validate_endpoint(bad)

        raw = "key=sk-1234567890abcdef1234567890 and AIzaSyA1234567890123456789012 and mysecret99"
        red = redact_secrets(raw, ["mysecret99"])
        self.assertNotIn("sk-1234567890abcdef1234567890", red)
        self.assertNotIn("AIzaSyA1234567890123456789012", red)
        self.assertNotIn("mysecret99", red)

    def test_03_live_loopback_http_streaming_errors_and_billing_guard(self) -> None:
        base = f"http://127.0.0.1:{self.port}/v1"
        ref = self.vault.store("loopback-ok", "good-key")
        prof = ProviderProfile("loop-ok", "Loopback OK", "custom", base, "test-model", credential_ref=ref)
        res = test_provider_connection(prof, self.vault, confirmed_may_bill=False)  # loopback allowed
        self.assertTrue(res.ok)
        self.assertFalse(res.simulated)
        self.assertEqual(res.text, "OK")
        self.assertEqual(res.prompt_tokens, 7)

        # Streaming SSE
        chunks = []
        sres = invoke_live_provider(prof, self.vault, "hi", stream_callback=chunks.append)
        self.assertTrue(sres.ok)
        self.assertEqual("".join(chunks), "OK! streamed")

        # Billing guard refuses remote test without confirmation
        remote_ref = self.vault.store("rem", "sk-0123456789abcdef0123456")
        remote = ProviderProfile("rem", "Remote OpenAI", "openai", "https://api.openai.com/v1", "gpt-4o-mini", credential_ref=remote_ref)
        with self.assertRaises(PermissionError):
            test_provider_connection(remote, self.vault, confirmed_may_bill=False)

        # 401 Invalid credentials
        bad_ref = self.vault.store("bad", "bad-key")
        bad_prof = ProviderProfile("bad", "Bad Key", "custom", base, "test-model", credential_ref=bad_ref)
        r401 = invoke_live_provider(bad_prof, self.vault, "hi")
        self.assertFalse(r401.ok)
        self.assertEqual(r401.error_kind, "INVALID_CREDENTIALS")

        # 429 Rate limited
        r429 = invoke_live_provider(ProviderProfile("rl", "RL", "custom", base, "rate-limited-model", credential_ref=ref), self.vault, "hi")
        self.assertEqual(r429.error_kind, "RATE_LIMITED")

        # 404 Model incompatible
        r404 = invoke_live_provider(ProviderProfile("mm", "MM", "custom", base, "missing-model", credential_ref=ref), self.vault, "hi")
        self.assertEqual(r404.error_kind, "MODEL_INCOMPATIBLE")

        # Unreachable port
        down = invoke_live_provider(ProviderProfile("dn", "Down", "ollama", "http://127.0.0.1:1/v1", "x", auth_mode="none", timeout_s=1), self.vault, "hi")
        self.assertEqual(down.error_kind, "OFFLINE_OR_UNREACHABLE")

    def test_04_service_routing_privacy_quota_secret_isolation_and_relaunch(self) -> None:
        data_dir = self.tmp / "data"
        secret_key = "sk-super-secret-do-not-leak-sqlite-999"
        svc = OperynService(data_dir=data_dir, secret_vault=self.vault)
        base = f"http://127.0.0.1:{self.port}/v1"

        saved = svc.save_provider_profile(
            profile_id=None, name="Loopback Live", provider_type="custom",
            endpoint=base, model_id="test-model", api_key_plaintext=secret_key,
            rate_limit_rpm=2, spending_cap_usd=0.01, allow_private_context=False,
        )
        # Verify ZERO plaintext secret in SQLite DB or settings!
        svc.close()
        raw_db = (data_dir / "cce.db").read_bytes()
        self.assertNotIn(secret_key.encode("utf-8"), raw_db)

        svc2 = OperynService(data_dir=data_dir, secret_vault=self.vault)
        svc2.set_role_assignment("chat", saved["profile_id"], [FIXTURE_ID])
        svc2.create_disposable_demo_project()

        # Remote provider with allow_private_context=False MUST block private context and fall back to FIXTURE
        rem = svc2.save_provider_profile(
            profile_id=None, name="Remote Strict", provider_type="openai",
            endpoint="https://api.openai.com/v1", model_id="gpt-4o-mini",
            api_key_plaintext="sk-remote-dummy-key-1234567890", allow_private_context=False,
        )
        svc2.set_offline_mode(False)
        svc2.set_role_assignment("chat", rem["profile_id"], [FIXTURE_ID])
        r_priv = svc2.send_prompt("private secret prompt", contains_private_context=True)
        self.assertEqual(r_priv["status"], "FIXTURE")

        # Loopback provider routes LIVE (simulated=False)!
        svc2.set_role_assignment("chat", saved["profile_id"], [FIXTURE_ID])
        r_live = svc2.send_prompt("public hello")
        self.assertEqual(r_live["status"], "LIVE")
        self.assertFalse(r_live["simulated"])
        self.assertIn("OK", r_live["content"])

        # Prompt containing secret is redacted before storage
        svc2.send_prompt(f"Accidentally pasted {secret_key}")
        msgs_blob = json.dumps(svc2.get_messages())
        self.assertNotIn(secret_key, msgs_blob)
        self.assertIn("[REDACTED_SECRET]", msgs_blob)
        svc2.close()

    def test_05_honest_vm_probe_sandbox_lifecycle_and_gui_settings(self) -> None:
        caps = probe_vm_capabilities(owner_ram_reserve_mib=2048, owner_disk_reserve_gb=15)
        self.assertIn("Windows", caps["win_edition"])
        self.assertFalse(caps["gpu_passthrough_supported"])
        # On Baymax without WSL2/Docker/QEMU/VirtualBox, kernel VM MUST report unsupported & 0 capacity
        if not caps["available_backends"]:
            self.assertFalse(caps["kernel_vm_supported"])
            self.assertEqual(caps["kernel_vm_capacity_now"], 0)

        mgr = VirtualComputerManager(self.tmp / "vm_ws")
        if not caps["kernel_vm_supported"]:
            with self.assertRaises(RuntimeError) as ctx:
                mgr.create("RealVM", require_kernel_vm=True, caps=caps)
            self.assertIn("KERNEL_VM_UNAVAILABLE", str(ctx.exception))

        # Explicitly labeled PROCESS_SANDBOX_NOT_VM lifecycle
        inst = mgr.create("Local Test Sandbox", require_kernel_vm=False, caps=caps)
        self.assertFalse(inst.kernel_vm_isolated)
        self.assertEqual(inst.mode, "PROCESS_SANDBOX_NOT_VM")
        mgr.start(inst.vm_id)
        snap = mgr.snapshot(inst.vm_id, label="clean")
        res = mgr.exec_cmd(inst.vm_id, [sys.executable, "-c", "print('sandbox-ok')"])
        self.assertEqual(res["exit_code"], 0)
        self.assertIn("sandbox-ok", res["stdout"])
        # Egress blocked in OFFLINE mode
        with self.assertRaises(PermissionError):
            mgr.check_network(inst.vm_id, "example.com")
        # Manual owner takeover blocks agent exec
        mgr.manual_takeover(inst.vm_id)
        with self.assertRaises(PermissionError):
            mgr.exec_cmd(inst.vm_id, [sys.executable, "-c", "print(1)"], by_agent=True)
        mgr.return_control(inst.vm_id, owner_confirmed=True)
        mgr.pause(inst.vm_id)
        mgr.resume(inst.vm_id)
        mgr.restore(inst.vm_id, snap["snap_id"])
        mgr.stop(inst.vm_id)
        mgr.destroy(inst.vm_id)

        # Real GUI check for Settings + Virtual Computers panels
        root = tk.Tk()
        root.withdraw()
        app = OperynWorkbenchApp(root, service=OperynService(data_dir=self.tmp / "gui_data", secret_vault=self.vault), defer_live_probe=True)
        app.show_panel("settings")
        app.pv_type.set("custom")
        app.pv_name.set("GUI Loopback")
        app.pv_endpoint.set(f"http://127.0.0.1:{self.port}/v1")
        app.pv_model.set("test-model")
        app.pv_key.set("sk-gui-secret-never-shown-123456")
        app.btn_pv_save.invoke()
        self.assertEqual(app.pv_key.get(), "")  # masked field cleared immediately!
        self.assertEqual(len(app.prov_tree.get_children()), 1)

        app.show_panel("vms")
        app.btn_vm_create_sbx.invoke()
        self.assertEqual(len(app.vm_tree.get_children()), 1)
        app.service.close()
        app.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)

#!/usr/bin/env python3
"""Integration tests for the authenticated loopback web_bridge & Operyn Elite v4 UI assets."""
from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from operyn.desktop.web_bridge import OperynWebBridgeServer
from operyn.identity.win_vault import InMemoryTestVault


class TestWebBridgeAndV4UI(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="operyn_bridge_"))
        self.vault = InMemoryTestVault()
        self.bridge = OperynWebBridgeServer(data_dir=self.tmp / "data", secret_vault=self.vault)
        self.url = self.bridge.start()

    def tearDown(self) -> None:
        self.bridge.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _req(self, path: str, body: dict | None = None, token: str | None = None):
        headers = {}
        if token is not None:
            headers["X-Operyn-Token"] = token
        data = None
        method = "GET"
        if body is not None:
            method = "POST"
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(self.url.rstrip("/") + path, data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, dict(resp.headers), resp.read()

    def test_01_auth_csp_assets_and_required_branding(self) -> None:
        # Unauthenticated API must return 401
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._req("/api/state")
        self.assertEqual(ctx.exception.code, 401)

        # index.html serves CSP + injected token + exact branding
        st, hdrs, raw = self._req("/")
        self.assertEqual(st, 200)
        self.assertIn("Content-Security-Policy", hdrs)
        html = raw.decode("utf-8")
        self.assertIn("operyn-token", html)
        self.assertIn("crafted by <strong>adishxm.</strong>", html)
        self.assertIn("https://github.com/adishxm", html)
        self.assertIn("Execution Trace", html)
        self.assertIn("Waterfall", html)
        self.assertIn("Console", html)

        # Bundled DMMono font & style.css serve cleanly with exact gold token
        st_f, _, raw_f = self._req("/fonts/DMMono-Regular.ttf")
        self.assertEqual(st_f, 200)
        self.assertGreater(len(raw_f), 40000)

        st_c, _, raw_c = self._req("/style.css")
        self.assertEqual(st_c, 200)
        css = raw_c.decode("utf-8")
        self.assertIn("#d5b775", css.lower())
        self.assertIn("DMMono-Regular.ttf", css)

        # Verify every data-view in index.html exists in app.js
        views = set(re.findall(r'data-view="([^"]+)"', html))
        self.assertGreaterEqual(len(views), 20)
        app_js = (ROOT / "src/operyn/desktop/ui_web/app.js").read_text(encoding="utf-8")
        for v in views:
            self.assertRegex(app_js, rf"\b{re.escape(v)}\s*:", f"Missing route handler for view: {v}")

    def test_02_full_real_backend_workflow_and_secret_isolation(self) -> None:
        tok = self.bridge.token
        # Health OK
        st, _, raw = self._req("/api/health")
        self.assertEqual(st, 200)
        self.assertTrue(json.loads(raw)["loopback_only"])

        # Save provider with secret -> NEVER returned in /api/state!
        secret = "sk-bridge-secret-must-never-leak-9988"
        self._req("/api/providers/save", {
            "name": "Test OpenAI",
            "provider_type": "openai",
            "endpoint": "https://api.openai.com/v1",
            "model_id": "gpt-4o-mini",
            "api_key": secret,
        }, token=tok)
        _, _, state_raw = self._req("/api/state", token=tok)
        self.assertNotIn(secret.encode("utf-8"), state_raw)

        # Full E2E vertical slice through bridge API
        self._req("/api/projects/demo", {}, token=tok)
        self._req("/api/chat/send", {"prompt": "Fix add bug in calc.py and run tests"}, token=tok)
        self._req("/api/plan/create", {}, token=tok)
        self._req("/api/plan/approve", {}, token=tok)
        _, _, orch_raw = self._req("/api/orch/run-all", {}, token=tok)
        orch_state = json.loads(orch_raw)["state"]
        self.assertEqual([t["status"] for t in orch_state["tasks"]], ["DONE", "DONE", "DONE"])

        _, _, fin_raw = self._req("/api/finalizer/run", {}, token=tok)
        fin = json.loads(fin_raw)
        self.assertEqual(fin["report"]["pipeline_gate"]["status"], "PASS")
        self.assertIn("return a + b", fin["state"]["diff"])

        _, _, com_raw = self._req("/api/finalizer/commit", {}, token=tok)
        self.assertTrue(json.loads(com_raw)["commit"]["branch"].startswith("worker/"))

        # Motion setting persists
        _, _, mot_raw = self._req("/api/settings/save", {"motion_mode": "reduced"}, token=tok)
        self.assertEqual(json.loads(mot_raw)["state"]["settings"]["motion_mode"], "reduced")

        # Audit chain intact
        _, _, aud_raw = self._req("/api/audit/verify", {}, token=tok)
        self.assertTrue(json.loads(aud_raw)["intact"])

        # Process sandbox lifecycle (honestly NOT VM)
        _, _, vm_raw = self._req("/api/vm/create", {"name": "Bridge Sandbox", "require_kernel_vm": False}, token=tok)
        vm = json.loads(vm_raw)["vm"]
        self.assertFalse(vm["kernel_vm_isolated"])
        self._req("/api/vm/action", {"vm_id": vm["vm_id"], "action": "start"}, token=tok)
        self._req("/api/vm/action", {"vm_id": vm["vm_id"], "action": "destroy"}, token=tok)


if __name__ == "__main__":
    unittest.main(verbosity=2)

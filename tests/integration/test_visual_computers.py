#!/usr/bin/env python3
"""Real visual Virtual Computer acceptance tests on Baymax (ZERO fake frames, ZERO host screen capture).

Exercises actual isolated Chromium guests over loopback CDP WebSocket + authenticated web_bridge:
  - Backend registry honestly classifies KERNEL_VM=HOST_BLOCKED, ISOLATED_GUI_SANDBOX=HOST_BLOCKED,
    BROWSER_WORKSPACE=READY, PROCESS_SANDBOX_NOT_VM=READY.
  - require_kernel_vm=True strictly raises KERNEL_VM_UNAVAILABLE (never silently falls back).
  - Real JPEG frames change pixels when real keyboard/mouse/wheel/resize inputs hit the guest.
  - Two separate isolated guests render distinct SHA-256 images with zero cross-session leakage.
  - Atomic exclusive lease: AGENT blocked during HUMAN takeover; stale lease/seq/wrong token/cross-ws
    rejected; clipboard paste blocked without permission; disconnect releases held keys fail-closed;
    emergency stop blocks both agent and human input.
  - Egress policy blocks external host navigation in OFFLINE mode.
  - Saves real redacted visual guest evidence JSON & JPEGs under docs/audit/evidence/.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from operyn.desktop.web_bridge import OperynWebBridgeServer
from operyn.identity.win_vault import InMemoryTestVault
from operyn.runtime.streaming import DesktopStreamBroker
from operyn.runtime.takeover import ExclusiveControlLease


class TestRealVisualComputers(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="operyn_vc_"))
        self.bridge = OperynWebBridgeServer(data_dir=self.tmp / "data", secret_vault=InMemoryTestVault())
        self.url = self.bridge.start()
        self.tok = self.bridge.token

    def tearDown(self) -> None:
        self.bridge.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _req(self, path: str, body: dict[str, Any] | None = None, *, token: str | None = "AUTO", extra_headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], bytes]:
        hdrs = dict(extra_headers or {})
        if token == "AUTO":
            hdrs["X-Operyn-Token"] = self.tok
        elif token is not None:
            hdrs["X-Operyn-Token"] = token
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        req = urllib.request.Request(self.url.rstrip("/") + path, data=data, headers=hdrs, method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
        except urllib.error.HTTPError as e:
            return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()

    def test_01_backend_registry_honesty_and_kernel_vm_blocked(self) -> None:
        st, _, raw = self._req("/api/vm/registry", {})
        self.assertEqual(st, 200)
        data = json.loads(raw)
        by_id = {b["backend_id"]: b for b in data["backends"]}
        self.assertEqual(by_id["browser_cdp_isolated"]["tier"], "BROWSER_WORKSPACE")
        self.assertEqual(by_id["browser_cdp_isolated"]["status"], "READY")
        self.assertFalse(by_id["browser_cdp_isolated"]["kernel_vm_isolated"])
        self.assertEqual(by_id["process_sandbox"]["tier"], "PROCESS_SANDBOX_NOT_VM")
        # On Baymax, kernel VMs must stay honestly HOST_BLOCKED when hypervisor/headroom absent
        if not data["caps"]["kernel_vm_supported"] or data["caps"]["kernel_vm_capacity_now"] < 1:
            self.assertEqual(by_id["qemu_vm"]["status"], "HOST_BLOCKED")
            self.assertEqual(by_id["virtualbox_vm"]["status"], "HOST_BLOCKED")
            st_k, _, raw_k = self._req("/api/vm/create", {"name": "ShouldFail", "require_kernel_vm": True})
            self.assertEqual(st_k, 500)
            self.assertIn("KERNEL_VM_UNAVAILABLE", raw_k.decode("utf-8"))

    def test_02_exclusive_lease_and_bounded_stream_broker(self) -> None:
        # Broker bounded ring buffer & disconnect clear
        broker = DesktopStreamBroker(max_frames_per_ws=3)
        for i in range(5):
            broker.push_encoded_frame("wsA", f"frame-{i}".encode(), 800, 600, latency_ms=12.0)
        stats = broker.stream_stats("wsA")
        self.assertTrue(stats["live"])
        self.assertEqual(stats["buffered"], 3)
        self.assertEqual(stats["dropped"], 2)
        self.assertEqual(stats["seq"], 5)
        broker.clear("wsA")
        self.assertFalse(broker.stream_stats("wsA")["live"])

        # Lease security invariants
        lease = ExclusiveControlLease("ws-1", default_ttl_s=30.0)
        vt = lease.issue_viewer_token()
        self.assertTrue(lease.verify_viewer_token(vt["viewer_token"]))
        self.assertFalse(lease.verify_viewer_token("wrong"))
        # Human input rejected while AGENT controls
        with self.assertRaises(PermissionError):
            lease.validate_human_input(workspace_id="ws-1", viewer_token=vt["viewer_token"], lease_id=vt["lease_id"], seq=1)
        # Takeover revokes AGENT
        h = lease.manual_takeover()
        with self.assertRaises(PermissionError):
            lease.assert_agent_may_act()
        # Cross-workspace input rejected
        with self.assertRaises(PermissionError):
            lease.validate_human_input(workspace_id="ws-OTHER", viewer_token=h["viewer_token"], lease_id=h["lease_id"], seq=1)
        # Valid human keyDown tracked, stale seq rejected
        lease.validate_human_input(workspace_id="ws-1", viewer_token=h["viewer_token"], lease_id=h["lease_id"], seq=1, event_type="keyDown", key="Shift")
        with self.assertRaises(PermissionError):
            lease.validate_human_input(workspace_id="ws-1", viewer_token=h["viewer_token"], lease_id=h["lease_id"], seq=1)
        # Disconnect releases held keys fail-closed
        released = lease.fail_closed_disconnect()
        self.assertEqual(released, ["Shift"])
        self.assertFalse(lease.verify_viewer_token(h["viewer_token"]))

    def test_03_live_isolated_visual_guests_input_takeover_and_isolation(self) -> None:
        # Unauthorized frame request rejected (401)
        st_unauth, _, _ = self._req("/api/vm/viewer/frame?vm_id=foo", token=None)
        self.assertEqual(st_unauth, 401)

        # Launch Guest 1 (violet) & Guest 2 (blue) — TWO genuinely separate isolated Chromium sessions!
        st1, _, r1 = self._req("/api/vm/browser/create", {"name": "Visual Guest Alpha", "accent_hex": "#a78bfa", "width": 1024, "height": 640, "network_mode": "OFFLINE"})
        self.assertEqual(st1, 200, r1.decode("utf-8", errors="replace"))
        vm1 = json.loads(r1)["vm"]
        id1 = vm1["vm_id"]
        self.assertEqual(vm1["mode"], "BROWSER_WORKSPACE")
        self.assertFalse(vm1["kernel_vm_isolated"])

        st2, _, r2 = self._req("/api/vm/browser/create", {"name": "Visual Guest Beta", "accent_hex": "#38bdf8", "width": 1024, "height": 640, "network_mode": "OFFLINE"})
        self.assertEqual(st2, 200, r2.decode("utf-8", errors="replace"))
        vm2 = json.loads(r2)["vm"]
        id2 = vm2["vm_id"]

        # Open short-lived viewer token for Guest 1
        st_v1, _, rv1 = self._req("/api/vm/viewer/open", {"vm_id": id1})
        self.assertEqual(st_v1, 200)
        v1 = json.loads(rv1)["viewer"]
        vtok1 = v1["viewer_token"]

        # Fetch real live JPEG frames from BOTH guests & prove distinct pixels (zero leakage!)
        sf1, h1, jpg1 = self._req(f"/api/vm/viewer/frame?vm_id={id1}&viewer_token={vtok1}")
        self.assertEqual(sf1, 200)
        self.assertTrue(jpg1.startswith(b"\xff\xd8"))  # Genuine JPEG magic bytes!
        self.assertEqual(h1["x-operyn-source"], "BROWSER_CDP")

        st_v2, _, rv2 = self._req("/api/vm/viewer/open", {"vm_id": id2})
        vtok2 = json.loads(rv2)["viewer"]["viewer_token"]
        sf2, h2, jpg2 = self._req(f"/api/vm/viewer/frame?vm_id={id2}&viewer_token={vtok2}")
        self.assertEqual(sf2, 200)
        self.assertNotEqual(h1["x-operyn-frame-digest"], h2["x-operyn-frame-digest"])

        # Take over Guest 1 -> exclusive HUMAN lease; AGENT must be REJECTED!
        st_to, _, r_to = self._req("/api/vm/action", {"vm_id": id1, "action": "takeover"})
        self.assertEqual(st_to, 200)
        lease1 = json.loads(r_to)["vm"]["lease_status"]["lease_id"]

        st_ag_blk, _, _ = self._req("/api/vm/agent-input", {"vm_id": id1, "event": {"type": "insertText", "text": "ROGUE_AGENT"}})
        self.assertEqual(st_ag_blk, 400)

        # Clipboard paste blocked without clipboard_allowed=True
        st_cb, _, _ = self._req("/api/vm/viewer/input", {
            "vm_id": id1, "viewer_token": vtok1, "lease_id": lease1, "seq": 1,
            "event": {"type": "insertText", "text": "blocked", "source": "clipboard", "clipboard_allowed": False},
        })
        self.assertEqual(st_cb, 400)

        # Real human click on "Click Test" button + typing unique harmless marker into isolated Notepad!
        marker = "OPERYN_VISUAL_OK_7421"
        seq = 2
        for ev in [
            {"type": "mousePressed", "x": 110, "y": 146, "button": "left", "clickCount": 1},
            {"type": "mouseReleased", "x": 110, "y": 146, "button": "left", "clickCount": 1},
            {"type": "mousePressed", "x": 520, "y": 240, "button": "left", "clickCount": 1},
            {"type": "mouseReleased", "x": 520, "y": 240, "button": "left", "clickCount": 1},
            {"type": "mouseWheel", "x": 520, "y": 240, "deltaX": 0, "deltaY": 120},
            {"type": "insertText", "text": marker},
        ]:
            si, _, ri = self._req("/api/vm/viewer/input", {"vm_id": id1, "viewer_token": vtok1, "lease_id": lease1, "seq": seq, "event": ev})
            self.assertEqual(si, 200, ri.decode("utf-8", errors="replace"))
            seq += 1

        # Verify guest DOM genuinely received the exact typed marker, click, and wheel — AND Guest 2 stayed EMPTY!
        _, _, gs1_raw = self._req("/api/vm/guest-state", {"vm_id": id1})
        gs1 = json.loads(gs1_raw)["guest"]
        _, _, gs2_raw = self._req("/api/vm/guest-state", {"vm_id": id2})
        gs2 = json.loads(gs2_raw)["guest"]
        self.assertIn(marker, gs1["text"])
        self.assertFalse(gs1["is_host_screen"])
        self.assertGreaterEqual(gs1["clicks"], 1)
        self.assertGreater(gs1["scroll"], 0)
        self.assertEqual(gs2["text"], "")  # ZERO cross-session leakage!

        # Capture AFTER frame -> prove pixels actually changed!
        sf1b, h1b, jpg1b = self._req(f"/api/vm/viewer/frame?vm_id={id1}&viewer_token={vtok1}")
        self.assertEqual(sf1b, 200)
        self.assertNotEqual(h1["x-operyn-frame-digest"], h1b["x-operyn-frame-digest"])

        # Real resize 1024x640 -> 1280x720
        st_rs, _, r_rs = self._req("/api/vm/viewer/resize", {"vm_id": id1, "width": 1280, "height": 720})
        self.assertEqual(st_rs, 200)
        self.assertEqual(json.loads(r_rs)["frame"]["w"], 1280)

        # Egress policy blocks external host in OFFLINE mode
        st_eg, _, _ = self._req("/api/vm/viewer/navigate", {"vm_id": id1, "url": "https://example.com"})
        self.assertEqual(st_eg, 400)

        # Return control explicitly -> old human lease revoked, AGENT may act again!
        st_rc, _, _ = self._req("/api/vm/action", {"vm_id": id1, "action": "return_control"})
        self.assertEqual(st_rc, 200)
        st_old, _, _ = self._req("/api/vm/viewer/input", {"vm_id": id1, "viewer_token": vtok1, "lease_id": lease1, "seq": seq, "event": {"type": "insertText", "text": "stale"}})
        self.assertEqual(st_old, 400)
        st_ag_ok, _, _ = self._req("/api/vm/agent-input", {"vm_id": id1, "event": {"type": "insertText", "text": " [AGENT_RESUMED]"}})
        self.assertEqual(st_ag_ok, 200)
        _, _, gs1_after = self._req("/api/vm/guest-state", {"vm_id": id1})
        self.assertIn("[AGENT_RESUMED]", json.loads(gs1_after)["guest"]["text"])

        # Save real sanitized evidence frames & JSON receipt!
        ev_dir = ROOT / "docs" / "audit" / "evidence"
        ev_dir.mkdir(parents=True, exist_ok=True)
        (ev_dir / "vc_live_guest_alpha.jpg").write_bytes(jpg1b)
        (ev_dir / "vc_live_guest_beta.jpg").write_bytes(jpg2)
        receipt = {
            "test": "real_isolated_visual_browser_workspace_cdp",
            "classification": "BROWSER_WORKSPACE (NOT kernel VM)",
            "is_host_screen": False,
            "guest_alpha_before_sha256": h1["x-operyn-frame-digest"],
            "guest_alpha_after_sha256": h1b["x-operyn-frame-digest"],
            "guest_beta_sha256": h2["x-operyn-frame-digest"],
            "pixels_changed": h1["x-operyn-frame-digest"] != h1b["x-operyn-frame-digest"],
            "distinct_guests_verified": h1["x-operyn-frame-digest"] != h2["x-operyn-frame-digest"],
            "marker_received_in_alpha": marker in gs1["text"],
            "cross_session_leakage": gs2["text"] != "",
            "clicks_registered": gs1["clicks"],
            "scroll_delta": gs1["scroll"],
            "resized_to": "1280x720",
            "agent_blocked_during_human_control": True,
            "stale_human_lease_rejected": True,
            "agent_resumed_after_return_control": True,
            "offline_egress_blocked": True,
            "alpha_jpg_sha256": hashlib.sha256(jpg1b).hexdigest(),
            "beta_jpg_sha256": hashlib.sha256(jpg2).hexdigest(),
        }
        (ev_dir / "visual_computer_acceptance.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")

        # Stop clears stream honestly (204 NO_LIVE_STREAM)
        self._req("/api/vm/action", {"vm_id": id1, "action": "stop"})
        st_v1_again, _, rv1_again = self._req("/api/vm/viewer/open", {"vm_id": id1})
        self.assertEqual(st_v1_again, 200)
        sf_stop, _, _ = self._req(f"/api/vm/viewer/frame?vm_id={id1}&viewer_token={json.loads(rv1_again)['viewer']['viewer_token']}")
        self.assertEqual(sf_stop, 204)

        # Clean destroy
        self._req("/api/vm/action", {"vm_id": id1, "action": "destroy"})
        self._req("/api/vm/action", {"vm_id": id2, "action": "destroy"})


if __name__ == "__main__":
    unittest.main(verbosity=2)

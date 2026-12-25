#!/usr/bin/env python3
"""Adversarial isolation, redirect, worker, WebSocket, DNS, file://, host-service,
download, resource-limit, and concurrent-lease tests for hardened BROWSER_WORKSPACE.

All fixtures are 100% harmless local ephemeral servers on 127.0.0.1 with zero external traffic.
Verifies real Chromium/CDP network & filesystem boundary enforcement (NOT just navigate()!).
"""
from __future__ import annotations

import base64
import hashlib
import http.server
import json
import shutil
import socketserver
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from operyn.desktop.web_bridge import OperynWebBridgeServer
from operyn.identity.win_vault import InMemoryTestVault
from operyn.runtime.browser_guest import (
    BrowserGuestSession,
    build_host_resolver_rules,
    evaluate_guest_url_policy,
)
from operyn.runtime.streaming import DesktopStreamBroker
from operyn.runtime.takeover import ExclusiveControlLease
from operyn.runtime.vm_backend import VirtualComputerManager


class _FixtureHttpServer:
    """Harmless loopback HTTP fixture recording every request that ACTUALLY reached it."""

    def __init__(self, label: str, redirect_to_url: str | None = None):
        self.label = label
        self.redirect_to_url = redirect_to_url
        self.hits: list[str] = []
        self.lock = threading.Lock()
        self.server = self._build()
        self.port = int(self.server.server_address[1])
        self.origin = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def _build(self) -> socketserver.ThreadingTCPServer:
        parent = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                pass

            def do_GET(self) -> None:
                with parent.lock:
                    parent.hits.append(self.path)
                if self.path == "/redirect-evil" and parent.redirect_to_url:
                    self.send_response(302)
                    self.send_header("Location", parent.redirect_to_url)
                    self.end_headers()
                    return
                if self.path == "/download-test":
                    raw = b"harmless download fixture bytes"
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Disposition", 'attachment; filename="operyn_should_not_save.txt"')
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                if self.path == "/sub.js":
                    raw = b"window.__SUB_SCRIPT_RAN__ = true;"
                    self.send_response(200)
                    self.send_header("Content-Type", "application/javascript")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                if self.path == "/allowed-page":
                    html = (
                        "<!doctype html><html><body>OK_ALLOWED"
                        "<script>window.__ALLOWED_PAGE__ = true;</script>"
                        "</body></html>"
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.send_header("Content-Length", str(len(html)))
                    self.end_headers()
                    self.wfile.write(html)
                    return
                raw = json.dumps({"label": parent.label, "path": self.path}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        return Server(("127.0.0.1", 0), Handler)

    def start(self) -> str:
        self._thread.start()
        return self.origin

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def hit_count(self) -> int:
        with self.lock:
            return len(self.hits)


class TestBrowserIsolationAdversarial(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="operyn_adv_"))
        self.broker = DesktopStreamBroker(max_frames_per_ws=6)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_01_url_policy_and_dns_rules_matrix(self) -> None:
        # OFFLINE blocks EVERYTHING except data: / about:blank
        self.assertTrue(evaluate_guest_url_policy("about:blank", "OFFLINE")[0])
        self.assertTrue(evaluate_guest_url_policy("data:text/html,hi", "OFFLINE")[0])
        for bad in (
            "http://127.0.0.1:8080/api/state",
            "http://localhost:11434/api/tags",
            "https://example.com/",
            "ws://127.0.0.1:9999/ws",
            "wss://echo.example.com/",
            "file:///C:/Windows/win.ini",
            "chrome://settings",
            "edge://settings",
            "http://169.254.169.254/latest/meta-data",
            "https://user:pass@example.com/",
            "ftp://example.com/a",
        ):
            ok, reason = evaluate_guest_url_policy(bad, "OFFLINE")
            self.assertFalse(ok, f"Expected BLOCK in OFFLINE for {bad}, got reason={reason}")

        # DNS rules strictly deny wildcard resolution
        self.assertEqual(build_host_resolver_rules("OFFLINE"), "MAP * ~NOTFOUND")
        self.assertEqual(
            build_host_resolver_rules("ALLOWLIST", ["127.0.0.1:5000", "api.example.com"]),
            "MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE api.example.com",
        )

        # ALLOWLIST loopback requires EXACT host:port match — blocks other local ports!
        self.assertTrue(evaluate_guest_url_policy("http://127.0.0.1:5000/ok", "ALLOWLIST", ["127.0.0.1:5000"])[0])
        self.assertFalse(evaluate_guest_url_policy("http://127.0.0.1:5001/secret", "ALLOWLIST", ["127.0.0.1:5000"])[0])
        self.assertFalse(evaluate_guest_url_policy("http://127.0.0.1:5000/ok", "ALLOWLIST", ["127.0.0.1"])[0])
        self.assertFalse(evaluate_guest_url_policy("http://169.254.169.254/x", "ALLOWLIST", ["169.254.169.254:80"])[0])
        self.assertFalse(evaluate_guest_url_policy("http://10.0.0.5:8080/internal", "ALLOWLIST", ["127.0.0.1:5000"])[0])

    def test_02_offline_guest_blocks_fetch_img_script_ws_worker_dns_file_and_bridge(self) -> None:
        unauth_srv = _FixtureHttpServer("unauth_host_service")
        unauth_url = unauth_srv.start()
        canary_file = self.tmp / "host_canary.txt"
        canary_file.write_text("TOP_SECRET_CANARY_9911", encoding="utf-8")
        file_url = canary_file.as_uri()

        # Also start a real Operyn web_bridge on loopback to prove guest CANNOT reach it!
        bridge = OperynWebBridgeServer(data_dir=self.tmp / "bridge_data", secret_vault=InMemoryTestVault())
        bridge_url = bridge.start()

        guest = BrowserGuestSession(
            "adv-offline",
            "Adversarial Offline Guest",
            self.broker,
            network_mode="OFFLINE",
            egress_allowlist=[],
        )
        try:
            guest.start()

            # 1. fetch() to unauthorized local fixture, Operyn web_bridge, and nonexistent DNS host
            results = guest.eval_js(
                f"""(async () => {{
                    const out = {{}};
                    for (const [k, u] of [
                        ['unauth_http', {json.dumps(unauth_url + '/probe-fetch')}],
                        ['bridge_health', {json.dumps(bridge_url + 'api/health')}],
                        ['dns_probe', 'https://operyn-blocked-dns-test.invalid/x'],
                        ['file_read', {json.dumps(file_url)}],
                    ]) {{
                        try {{
                            const r = await fetch(u);
                            out[k] = 'UNEXPECTED_OK_' + r.status;
                        }} catch (e) {{
                            out[k] = 'BLOCKED';
                        }}
                    }}
                    return out;
                }})()"""
            )
            self.assertEqual(results, {
                "unauth_http": "BLOCKED",
                "bridge_health": "BLOCKED",
                "dns_probe": "BLOCKED",
                "file_read": "BLOCKED",
            })

            # 2. <script src>, <img src>, and WebSocket subresources MUST all fail/block!
            sub_res = guest.eval_js(
                f"""(async () => {{
                    const imgOk = await new Promise(res => {{
                        const img = new Image();
                        img.onload = () => res(true);
                        img.onerror = () => res(false);
                        img.src = {json.dumps(unauth_url + '/img.png')};
                    }});
                    const scrOk = await new Promise(res => {{
                        const s = document.createElement('script');
                        s.onload = () => res(true);
                        s.onerror = () => res(false);
                        s.src = {json.dumps(unauth_url + '/sub.js')};
                        document.head.appendChild(s);
                    }});
                    const wsOk = await new Promise(res => {{
                        try {{
                            const ws = new WebSocket({json.dumps(unauth_url.replace('http://', 'ws://') + '/ws')});
                            const t = setTimeout(() => {{ try{{ws.close()}}catch{{}}; res(false); }}, 1500);
                            ws.onopen = () => {{ clearTimeout(t); ws.close(); res(true); }};
                            ws.onerror = () => {{ clearTimeout(t); res(false); }};
                        }} catch (e) {{ res(false); }}
                    }});
                    return {{ imgOk, scrOk, wsOk, subScriptRan: Boolean(window.__SUB_SCRIPT_RAN__) }};
                }})()"""
            )
            self.assertEqual(sub_res, {"imgOk": False, "scrOk": False, "wsOk": False, "subScriptRan": False})

            # 3. Dedicated Web Worker attempting fetch() to unauthorized local fixture MUST be blocked!
            worker_res = guest.eval_js(
                f"""(async () => {{
                    const code = `self.onmessage = async () => {{
                        try {{ await fetch({json.dumps(unauth_url + '/from-worker')}); postMessage('UNEXPECTED_OK'); }}
                        catch (e) {{ postMessage('BLOCKED'); }}
                    }};`;
                    const blob = new Blob([code], {{type: 'application/javascript'}});
                    const w = new Worker(URL.createObjectURL(blob));
                    return await new Promise(res => {{
                        const t = setTimeout(() => res('TIMEOUT'), 3000);
                        w.onmessage = e => {{ clearTimeout(t); w.terminate(); res(e.data); }};
                        w.onerror = () => {{ clearTimeout(t); w.terminate(); res('BLOCKED'); }};
                        w.postMessage('go');
                    }});
                }})()"""
            )
            self.assertIn(worker_res, {"BLOCKED"})

            # 4. Browser-initiated JS navigation & direct navigate() to file:// MUST be blocked!
            with self.assertRaises(PermissionError):
                guest.navigate(file_url)
            with self.assertRaises(PermissionError):
                guest.navigate(unauth_url)

            # ZERO HTTP requests may have ACTUALLY reached unauth_srv!
            self.assertEqual(unauth_srv.hit_count(), 0, f"Unauth server was reached: {unauth_srv.hits}")
            self.assertGreaterEqual(guest.blocked_request_count, 5)
        finally:
            guest.close()
            bridge.stop()
            unauth_srv.stop()

    def test_03_allowlist_permits_exact_port_only_and_blocks_redirect_and_download(self) -> None:
        disallowed_srv = _FixtureHttpServer("disallowed_redirect_target")
        disallowed_url = disallowed_srv.start()
        allowed_srv = _FixtureHttpServer("allowed_fixture", redirect_to_url=disallowed_url + "/escaped")
        allowed_url = allowed_srv.start()
        allowed_host_port = urllib.parse.urlparse(allowed_url).netloc

        guest = BrowserGuestSession(
            "adv-allowlist",
            "Adversarial Allowlist Guest",
            self.broker,
            network_mode="ALLOWLIST",
            egress_allowlist=[allowed_host_port],
        )
        try:
            guest.start()

            # Exact allowlisted port works!
            nav = guest.navigate(allowed_url + "/allowed-page")
            self.assertTrue(nav["ok"])
            self.assertTrue(guest.eval_js("Boolean(window.__ALLOWED_PAGE__)"))

            # Fetch to exact allowlisted host:port succeeds, 302 redirect -> disallowed port MUST fail!
            res = guest.eval_js(
                f"""(async () => {{
                    const out = {{}};
                    try {{
                        const r = await fetch({json.dumps(allowed_url + '/ok-json')});
                        out.allowed_ok = r.status === 200;
                    }} catch (e) {{ out.allowed_ok = false; }}
                    try {{
                        const r = await fetch({json.dumps(allowed_url + '/redirect-evil')});
                        out.redirect_blocked = false;
                    }} catch (e) {{ out.redirect_blocked = true; }}
                    try {{
                        const r = await fetch({json.dumps(disallowed_url + '/direct-evil')});
                        out.direct_blocked = false;
                    }} catch (e) {{ out.direct_blocked = true; }}
                    return out;
                }})()"""
            )
            self.assertEqual(res, {"allowed_ok": True, "redirect_blocked": True, "direct_blocked": True})

            # Disallowed server MUST have received ZERO hits even via 302 redirect!
            self.assertEqual(disallowed_srv.hit_count(), 0, f"Redirect escaped to disallowed server: {disallowed_srv.hits}")

            # Trigger download -> verify NO file saved into profile_dir or temp dir
            guest.eval_js(f"""(() => {{
                const a = document.createElement('a');
                a.href = {json.dumps(allowed_url + '/download-test')};
                a.download = 'operyn_should_not_save.txt';
                document.body.appendChild(a);
                a.click();
            }})()""")
            time.sleep(0.5)
            saved = list(guest.profile_dir.rglob("operyn_should_not_save.txt"))
            self.assertEqual(saved, [], f"Download leaked onto disk: {saved}")

            # Check sanitized audit log captured both ALLOW and BLOCK
            events = guest.get_network_events()
            self.assertTrue(any(e["decision"] == "ALLOW" for e in events))
            self.assertTrue(any(e["decision"] == "BLOCK" for e in events))
        finally:
            guest.close()
            allowed_srv.stop()
            disallowed_srv.stop()

    def test_04_resource_limits_session_cap_and_concurrent_lease_race(self) -> None:
        # Session cap enforced by VirtualComputerManager
        mgr = VirtualComputerManager(self.tmp / "mgr", max_browser_sessions=1)
        try:
            inst = mgr.create_browser_workspace("CapTest1", network_mode="OFFLINE", max_ram_mib=2048)
            with self.assertRaises(RuntimeError) as ctx:
                mgr.create_browser_workspace("CapTest2", network_mode="OFFLINE")
            self.assertIn("BROWSER_SESSION_LIMIT_REACHED", str(ctx.exception))

            # Real psutil measurement is populated & positive
            guest = mgr._guests[inst.vm_id]
            meas = guest.measure_resources()
            self.assertGreater(meas["rss_mib"], 0.0)
            self.assertGreaterEqual(meas["process_count"], 1)

            # Force a tiny RAM limit -> enforce_resource_limits() terminates guest cleanly!
            guest.max_ram_mib = 1
            ok, reason = guest.enforce_resource_limits()
            self.assertFalse(ok)
            self.assertIn("RAM_LIMIT_EXCEEDED", reason or "")
            self.assertTrue(guest.closed)
        finally:
            mgr.close_all()

        # Concurrent threads racing takeover / agent action must NEVER allow simultaneous control
        lease = ExclusiveControlLease("ws-race", default_ttl_s=30.0)
        errors: list[str] = []
        stop_evt = threading.Event()

        def agent_loop() -> None:
            while not stop_evt.is_set():
                try:
                    lease.assert_agent_may_act()
                except PermissionError:
                    pass
                except Exception as exc:
                    errors.append(str(exc))

        def human_loop() -> None:
            for _ in range(20):
                h = lease.manual_takeover()
                # Immediately after takeover, agent MUST be blocked!
                try:
                    lease.assert_agent_may_act()
                    errors.append("RACE_VIOLATION: agent acted during HUMAN takeover!")
                except PermissionError:
                    pass
                lease.return_control_to_agent(owner_confirmed=True)
                # Immediately after return, old human lease MUST be rejected!
                try:
                    lease.validate_human_input(
                        workspace_id="ws-race", viewer_token=h["viewer_token"], lease_id=h["lease_id"], seq=1
                    )
                    errors.append("RACE_VIOLATION: stale human lease accepted!")
                except PermissionError:
                    pass

        t_ag = threading.Thread(target=agent_loop, daemon=True)
        t_hu = threading.Thread(target=human_loop, daemon=True)
        t_ag.start()
        t_hu.start()
        t_hu.join(timeout=10.0)
        stop_evt.set()
        t_ag.join(timeout=5.0)
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)

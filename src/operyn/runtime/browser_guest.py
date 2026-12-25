#!/usr/bin/env python3
"""Hardened Isolated Visual Browser Workspace powered by Chrome DevTools Protocol (CDP).

Provides an authentic, interactive, visually streamed guest session on Windows/Baymax
with real browser-boundary enforcement (zero privileged installs, zero host desktop capture):
  - Dedicated throwaway Edge/Chrome `--user-data-dir` (zero host cookies/history/tabs)
  - Strictly loopback CDP debugging port (`127.0.0.1:0` -> ephemeral free port)
  - Real Chromium network/DNS/FS hardening flags:
      * `--host-resolver-rules` (`MAP * ~NOTFOUND` in OFFLINE; explicit non-wildcard EXCLUDE in ALLOWLIST)
      * `--disable-quic`, `--no-proxy-server`, `--disable-background-networking`
      * `--force-webrtc-ip-handling-policy=disable_non_proxied_udp`
      * `--disable-features=NetworkPrediction,DnsOverHttps,AudioServiceOutOfProcess,TranslateUI`
      * `--disable-extensions`, `--disable-sync`, `--block-new-web-contents`, `--deny-permission-prompts`
  - Real CDP `Fetch.enable` interception across main page, iframes, redirects, subresources,
    WebSockets, and auto-attached Workers / ServiceWorkers / SharedWorkers
  - Blocks `file://`, `filesystem:`, `chrome://`, `edge://`, `devtools://`, `ftp://`,
    cloud metadata (`169.254.169.254`), and unauthorized local/host loopback services
    (loopback/private allowlist entries require explicit `host:port` so allowing one test port
    NEVER exposes Operyn's own web_bridge or other local host services)
  - `Page.setDownloadBehavior(behavior="deny")` blocks browser downloads to host disk
  - Measured `psutil` process-tree RAM, temp profile disk usage & runtime limit enforcement
  - Bounded sanitized `network_events` ring buffer (origin/scheme/decision only; never query secrets)

Classification: BROWSER_WORKSPACE (NOT a kernel-isolated VM — always labeled honestly!).
"""
from __future__ import annotations

import asyncio
import base64
import ipaddress
import json
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from collections import deque
from pathlib import Path
from typing import Any

import psutil
import websockets

from operyn.runtime.backends import find_chromium_binary
from operyn.runtime.streaming import DesktopStreamBroker, StreamFrame

_BLOCKED_METADATA_HOSTS = {
    "169.254.169.254",
    "metadata.google.internal",
    "metadata.azure.com",
    "metadata.aws.internal",
}

_BLOCKED_SCHEMES = {
    "file",
    "filesystem",
    "chrome",
    "chrome-extension",
    "chrome-search",
    "edge",
    "devtools",
    "ftp",
    "view-source",
    "blob",
}


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _is_loopback_or_private(host: str) -> bool:
    low = (host or "").strip("[]").lower()
    if low in {"localhost", "127.0.0.1", "::1", "0.0.0.0"}:
        return True
    try:
        ip = ipaddress.ip_address(low)
        return ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_unspecified or ip.is_reserved
    except ValueError:
        return low.endswith(".local") or low.endswith(".internal")


def _default_port_for_scheme(scheme: str) -> int:
    return 443 if scheme in {"https", "wss"} else 80


def _sanitize_url_for_log(url: str) -> str:
    """Strip query strings, fragments, and userinfo before recording network audit events."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme in {"data", "about"}:
        return f"{parsed.scheme}:..."
    host = parsed.hostname or ""
    if parsed.port:
        return f"{parsed.scheme}://{host}:{parsed.port}{parsed.path[:48]}"
    return f"{parsed.scheme}://{host}{parsed.path[:48]}"


def _normalize_allowlist(allowlist: list[str] | None) -> list[str]:
    out: list[str] = []
    for raw in allowlist or []:
        s = str(raw).strip().lower()
        if not s:
            continue
        # Strip scheme if caller passed a URL
        if "://" in s:
            p = urllib.parse.urlparse(s)
            host = (p.hostname or "").lower()
            if not host:
                continue
            s = f"{host}:{p.port}" if p.port else host
        else:
            s = s.split("/", 1)[0]
        if s and s not in out:
            out.append(s)
    return out


def evaluate_guest_url_policy(
    url: str,
    network_mode: str = "OFFLINE",
    allowlist: list[str] | None = None,
    *,
    is_top_level_navigation: bool = False,
) -> tuple[bool, str]:
    """Single source of truth for ALL guest network/DNS/FS/navigation decisions.

    Returns (allowed: bool, reason: str).
    """
    clean = (url or "").strip()
    if not clean:
        return False, "EMPTY_URL"
    if clean == "about:blank":
        return True, "ABOUT_BLANK"
    if clean.startswith("data:"):
        # Never allow data: URLs to masquerade as file access; benign inline app HTML/assets allowed
        return True, "DATA_URL"

    parsed = urllib.parse.urlparse(clean)
    scheme = (parsed.scheme or "").lower()

    if scheme in _BLOCKED_SCHEMES:
        return False, f"BLOCKED_SCHEME:{scheme}"
    if scheme == "javascript" and is_top_level_navigation:
        return False, "BLOCKED_JS_NAV"
    if scheme not in {"http", "https", "ws", "wss"}:
        return False, f"UNSUPPORTED_SCHEME:{scheme or 'none'}"

    host = (parsed.hostname or "").strip("[]").lower()
    if not host:
        return False, "MISSING_HOST"
    if parsed.username or parsed.password:
        return False, "EMBEDDED_CREDENTIALS_BLOCKED"
    if host in _BLOCKED_METADATA_HOSTS:
        return False, f"BLOCKED_METADATA_HOST:{host}"

    # OFFLINE mode blocks ALL network origins including localhost/127.0.0.1!
    if network_mode != "ALLOWLIST":
        return False, f"OFFLINE_MODE_BLOCKED:{host}"

    port = parsed.port or _default_port_for_scheme(scheme)
    host_port = f"{host}:{port}"
    norm_allow = _normalize_allowlist(allowlist)

    if _is_loopback_or_private(host):
        # STRICT: loopback/private hosts REQUIRE an exact host:port match in allowlist!
        # Prevents allowing one local fixture from opening Operyn's web_bridge or other local services.
        if host_port in norm_allow:
            return True, f"ALLOWLIST_LOCAL_EXACT:{host_port}"
        return False, f"UNAUTHORIZED_LOCAL_SERVICE:{host_port}"

    # Public hostnames: allow exact host:port or exact hostname (no wildcard subdomains)
    if host_port in norm_allow or host in norm_allow:
        return True, f"ALLOWLIST_MATCH:{host}"
    return False, f"EGRESS_DENIED:{host_port}"


def build_host_resolver_rules(network_mode: str, allowlist: list[str] | None = None) -> str:
    """Build Chromium --host-resolver-rules blocking DNS resolution outside policy."""
    if network_mode != "ALLOWLIST":
        return "MAP * ~NOTFOUND"
    hosts: list[str] = []
    for item in _normalize_allowlist(allowlist):
        h = item.split(":", 1)[0].strip("[]")
        if h and h not in _BLOCKED_METADATA_HOSTS and h not in hosts:
            hosts.append(h)
    if not hosts:
        return "MAP * ~NOTFOUND"
    return "MAP * ~NOTFOUND, EXCLUDE " + ", EXCLUDE ".join(hosts)


def _guest_desktop_html(workspace_id: str, label: str, accent_hex: str = "#a78bfa") -> str:
    """Benign isolated guest desktop HTML app (no external URLs, zero host data)."""
    safe_label = label.replace("<", "&lt;").replace(">", "&gt;")
    safe_ws = workspace_id.replace("<", "&lt;").replace(">", "&gt;")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Operyn Guest — {safe_ws}</title>
<style>
  * {{ box-sizing: border-box; font-family: 'Cascadia Mono', Consolas, monospace; }}
  body {{ margin: 0; height: 100vh; overflow: hidden; background: #0c0c0f; color: #f3f3f5; display: flex; flex-direction: column; }}
  .topbar {{ height: 36px; background: #141418; border-bottom: 1px solid #2a2a32; display: flex; align-items: center; padding: 0 12px; gap: 10px; font-size: 12px; }}
  .dot {{ width: 9px; height: 9px; border-radius: 50%; background: {accent_hex}; box-shadow: 0 0 8px {accent_hex}; }}
  .badge {{ font-size: 10px; padding: 2px 6px; border-radius: 4px; background: #1c1b22; color: #d5b775; border: 1px solid #3a3426; }}
  .clock {{ margin-left: auto; color: #9a9aa4; font-size: 11px; }}
  .desk {{ flex: 1; display: grid; grid-template-columns: 220px 1fr; gap: 12px; padding: 12px; overflow: hidden; background: radial-gradient(circle at 18% 12%, {accent_hex}22, transparent 42%), #0b0b0e; }}
  .card {{ background: #141418; border: 1px solid #2a2a32; border-radius: 10px; display: flex; flex-direction: column; overflow: hidden; }}
  .card-h {{ padding: 8px 12px; font-size: 11px; color: #d5b775; border-bottom: 1px solid #23232a; display: flex; justify-content: space-between; align-items: center; }}
  .sidebar-body {{ padding: 10px; display: flex; flex-direction: column; gap: 8px; font-size: 11px; }}
  .kv {{ background: #0e0e12; padding: 8px; border-radius: 6px; border: 1px solid #22222a; }}
  .kv small {{ color: #8a8a96; display: block; font-size: 10px; }}
  .btn {{ background: #1d1d24; color: #f3f3f5; border: 1px solid #343440; border-radius: 6px; padding: 6px 10px; cursor: pointer; font-size: 11px; text-align: left; }}
  .btn:hover {{ border-color: {accent_hex}; }}
  .btn.active {{ background: {accent_hex}26; border-color: {accent_hex}; }}
  textarea {{ flex: 1; width: 100%; background: #0c0c10; color: #f5f4f6; border: 0; outline: none; padding: 14px; font-size: 13px; line-height: 1.55; resize: none; }}
  .status {{ height: 28px; background: #121216; border-top: 1px solid #262630; padding: 0 12px; display: flex; align-items: center; gap: 14px; font-size: 11px; color: #9a9aa4; }}
  #cursor-dot {{ position: fixed; width: 10px; height: 10px; border-radius: 50%; border: 2px solid {accent_hex}; pointer-events: none; transform: translate(-50%,-50%); z-index: 99; display: none; }}
</style>
</head>
<body>
  <div id="cursor-dot"></div>
  <div class="topbar">
    <span class="dot"></span>
    <strong>{safe_label}</strong>
    <span class="badge">BROWSER_WORKSPACE · NOT KERNEL VM</span>
    <span style="color:#8f8f9c">id={safe_ws}</span>
    <span class="clock" id="clk">--:--:--</span>
  </div>
  <div class="desk">
    <div class="card">
      <div class="card-h"><span>Guest Apps</span><span>isolated</span></div>
      <div class="sidebar-body">
        <button class="btn active" id="btn-notes" onclick="openApp('notes')">Notes Editor</button>
        <button class="btn" id="btn-clicks" onclick="clickCounter()">Click Test (<span id="cnt">0</span>)</button>
        <button class="btn" id="btn-clear" onclick="document.getElementById('editor').value=''">Clear Editor</button>
        <div class="kv"><small>Last pointer</small><span id="ptr">none</span></div>
        <div class="kv"><small>Scroll delta</small><span id="scr">0</span></div>
        <div class="kv"><small>Viewport</small><span id="vp">—</span></div>
        <div class="kv"><small>Hardening</small><span>CDP Fetch gate<br>DNS MAP * ~NOTFOUND<br>No downloads/files</span></div>
      </div>
    </div>
    <div class="card">
      <div class="card-h"><span>Isolated Notepad — {safe_ws}</span><span id="chars">0 chars</span></div>
      <textarea id="editor" autofocus placeholder="Click here and type to verify real isolated guest input..."></textarea>
      <div class="status">
        <span id="evt-log">Ready inside hardened isolated browser guest.</span>
        <span style="margin-left:auto" id="key-cnt">keys: 0</span>
      </div>
    </div>
  </div>
<script>
  let clicks = 0, keys = 0, scr = 0;
  const ed = document.getElementById('editor');
  const cd = document.getElementById('cursor-dot');
  const clk = document.getElementById('clk');
  const vp = document.getElementById('vp');
  function tick() {{
    const d = new Date();
    clk.textContent = d.toISOString().slice(11, 19) + '.' + String(d.getMilliseconds()).padStart(3,'0') + 'Z';
    vp.textContent = window.innerWidth + 'x' + window.innerHeight;
  }}
  setInterval(tick, 200); tick();
  function clickCounter() {{
    clicks++;
    document.getElementById('cnt').textContent = clicks;
    document.getElementById('evt-log').textContent = 'Button clicked #' + clicks;
  }}
  function openApp(name) {{
    ed.focus();
    document.getElementById('evt-log').textContent = 'Focused ' + name;
  }}
  ed.addEventListener('input', () => {{
    document.getElementById('chars').textContent = ed.value.length + ' chars';
  }});
  window.addEventListener('keydown', (e) => {{
    keys++;
    document.getElementById('key-cnt').textContent = 'keys: ' + keys;
    document.getElementById('evt-log').textContent = 'keyDown: ' + e.key;
  }});
  window.addEventListener('mousemove', (e) => {{
    cd.style.display = 'block';
    cd.style.left = e.clientX + 'px';
    cd.style.top = e.clientY + 'px';
    document.getElementById('ptr').textContent = Math.round(e.clientX) + ',' + Math.round(e.clientY);
  }});
  window.addEventListener('mousedown', (e) => {{
    document.getElementById('evt-log').textContent = 'mouseDown btn=' + e.button + ' @ ' + Math.round(e.clientX) + ',' + Math.round(e.clientY);
  }});
  window.addEventListener('wheel', (e) => {{
    scr += Math.round(e.deltaY);
    document.getElementById('scr').textContent = scr;
  }});
  window.__OPERYN_GUEST_STATE__ = () => ({{
    workspace: {json.dumps(workspace_id)},
    text: ed.value,
    clicks,
    keys,
    scroll: scr,
    width: window.innerWidth,
    height: window.innerHeight,
    href: location.href,
    is_host_screen: false,
  }});
</script>
</body>
</html>"""


class BrowserGuestSession:
    """One hardened isolated headless Chromium guest driven via loopback CDP WebSocket."""

    def __init__(
        self,
        workspace_id: str,
        label: str,
        broker: DesktopStreamBroker,
        *,
        width: int = 1024,
        height: int = 640,
        accent_hex: str = "#a78bfa",
        network_mode: str = "OFFLINE",
        egress_allowlist: list[str] | None = None,
        max_ram_mib: int = 1024,
        max_disk_mib: int = 256,
        max_runtime_s: int = 1800,
    ):
        self.workspace_id = workspace_id
        self.label = label
        self.broker = broker
        self.width = int(width)
        self.height = int(height)
        self.accent_hex = accent_hex
        self.network_mode = network_mode if network_mode in {"OFFLINE", "ALLOWLIST"} else "OFFLINE"
        self.egress_allowlist = _normalize_allowlist(egress_allowlist)
        self.max_ram_mib = int(max_ram_mib)
        self.max_disk_mib = int(max_disk_mib)
        self.max_runtime_s = int(max_runtime_s)
        self.started_monotonic: float = 0.0
        self.terminated_reason: str | None = None

        self.profile_dir = Path(tempfile.mkdtemp(prefix=f"operyn_guest_{workspace_id}_"))
        self.debug_port = _pick_free_port()
        self.proc: subprocess.Popen[bytes] | None = None
        self.ws_url: str = ""
        self.closed = False

        # Bounded sanitized network policy audit log (origin/scheme/decision ONLY)
        self._net_lock = threading.Lock()
        self._network_events: deque[dict[str, Any]] = deque(maxlen=200)
        self.blocked_request_count = 0
        self.allowed_request_count = 0

        # Dedicated background asyncio thread owning the CDP WebSocket cleanly
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name=f"cdp-{workspace_id}")
        self._ws: Any = None
        self._cmd_id = 0
        self._pending: dict[int, asyncio.Future[dict[str, Any]]] = {}
        self._reader_task: asyncio.Task[None] | None = None
        self._started = False

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _coro(self, coro: Any, timeout: float = 20.0) -> Any:
        fut = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return fut.result(timeout=timeout)

    def _record_net_event(self, url: str, resource_type: str, allowed: bool, reason: str, is_redirect: bool = False) -> None:
        with self._net_lock:
            if allowed:
                self.allowed_request_count += 1
            else:
                self.blocked_request_count += 1
            self._network_events.append({
                "url": _sanitize_url_for_log(url),
                "resource_type": resource_type,
                "decision": "ALLOW" if allowed else "BLOCK",
                "reason": reason,
                "is_redirect": is_redirect,
                "ts": time.strftime("%H:%M:%SZ", time.gmtime()),
            })

    def get_network_events(self) -> list[dict[str, Any]]:
        with self._net_lock:
            return list(self._network_events)

    def set_network_policy(self, mode: str, allowlist: list[str] | None = None) -> None:
        if mode not in {"OFFLINE", "ALLOWLIST"}:
            raise ValueError("network_mode must be OFFLINE or ALLOWLIST")
        self.network_mode = mode
        if allowlist is not None:
            self.egress_allowlist = _normalize_allowlist(allowlist)

    def start(self) -> dict[str, Any]:
        binary = find_chromium_binary()
        if not binary:
            raise RuntimeError("No Edge or Chrome binary available for BROWSER_WORKSPACE.")

        dns_rules = build_host_resolver_rules(self.network_mode, self.egress_allowlist)
        self._thread.start()
        args = [
            binary,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--disable-default-apps",
            "--disable-plugins-discovery",
            "--disable-sync",
            "--disable-background-networking",
            "--no-proxy-server",
            "--disable-quic",
            "--disable-component-update",
            "--disable-domain-reliability",
            "--block-new-web-contents",
            "--deny-permission-prompts",
            "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
            "--disable-features=NetworkPrediction,DnsOverHttps,AudioServiceOutOfProcess,TranslateUI",
            f"--host-resolver-rules={dns_rules}",
            "--disable-dev-shm-usage",
            f"--window-size={self.width},{self.height}",
            f"--user-data-dir={self.profile_dir}",
            f"--remote-debugging-port={self.debug_port}",
            "--remote-debugging-address=127.0.0.1",
            "about:blank",
        ]
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.started_monotonic = time.monotonic()

        deadline = time.monotonic() + 15.0
        target_ws = ""
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.debug_port}/json/list", timeout=1.5) as resp:
                    targets = json.loads(resp.read().decode("utf-8"))
                pages = [t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
                if pages:
                    target_ws = str(pages[0]["webSocketDebuggerUrl"])
                    break
            except Exception:
                time.sleep(0.2)
        if not target_ws:
            self.close()
            raise RuntimeError("Isolated browser guest CDP endpoint did not start in time.")

        self.ws_url = target_ws
        self._coro(self._connect_and_seed(), timeout=20.0)
        self._started = True
        frame = self.capture_frame()
        return {
            "ws_id": self.workspace_id,
            "width": self.width,
            "height": self.height,
            "dns_rules": dns_rules,
            "first_frame_seq": frame.seq,
            "first_frame_sha256": frame.sha256,
        }

    async def _connect_and_seed(self) -> None:
        self._ws = await websockets.connect(self.ws_url, max_size=16 * 1024 * 1024)
        self._reader_task = asyncio.create_task(self._read_events())
        await self._send_raw("Page.enable", {})
        await self._send_raw("Runtime.enable", {})
        await self._send_raw("Network.enable", {})
        # Block all browser downloads to host disk!
        await self._send_raw("Page.setDownloadBehavior", {"behavior": "deny"})
        # Intercept ALL requests, subresources, redirects, WebSockets & navigation at browser boundary
        await self._send_raw("Fetch.enable", {
            "patterns": [
                {"urlPattern": "*", "requestStage": "Request"},
                {"urlPattern": "ws://*", "requestStage": "Request"},
                {"urlPattern": "wss://*", "requestStage": "Request"},
            ]
        })
        # Auto-attach to iframes, Workers, SharedWorkers, ServiceWorkers so they CANNOT bypass Fetch gate!
        await self._send_raw("Target.setAutoAttach", {
            "autoAttach": True,
            "waitForDebuggerOnStart": True,
            "flatten": True,
        })
        await self._send_raw("Emulation.setDeviceMetricsOverride", {
            "width": self.width,
            "height": self.height,
            "deviceScaleFactor": 1,
            "mobile": False,
        })
        html = _guest_desktop_html(self.workspace_id, self.label, accent_hex=self.accent_hex)
        data_url = "data:text/html;charset=utf-8," + urllib.parse.quote(html)
        await self._send_raw("Page.navigate", {"url": data_url})
        await asyncio.sleep(0.25)

    async def _handle_cdp_event(self, msg: dict[str, Any]) -> None:
        method = msg.get("method", "")
        params = msg.get("params") or {}
        session_id = msg.get("sessionId")

        if method == "Target.attachedToTarget":
            sid = params.get("sessionId")
            tinfo = params.get("targetInfo") or {}
            ttype = str(tinfo.get("type", ""))
            if sid:
                # Immediately install Fetch interception on any newly spawned worker/iframe/target!
                try:
                    if ttype in {"page", "iframe", "worker", "shared_worker", "service_worker"}:
                        await self._send_fire("Fetch.enable", {
                            "patterns": [
                                {"urlPattern": "*", "requestStage": "Request"},
                                {"urlPattern": "ws://*", "requestStage": "Request"},
                                {"urlPattern": "wss://*", "requestStage": "Request"},
                            ]
                        }, session_id=sid)
                except Exception:
                    pass
                try:
                    await self._send_fire("Runtime.runIfWaitingForDebugger", {}, session_id=sid)
                except Exception:
                    pass
            return

        if method == "Fetch.requestPaused":
            req_id = params.get("requestId")
            req = params.get("request") or {}
            url = str(req.get("url", ""))
            rtype = str(params.get("resourceType", "Other"))
            is_redirect = bool(params.get("redirectedRequestId"))
            allowed, reason = evaluate_guest_url_policy(
                url,
                self.network_mode,
                self.egress_allowlist,
                is_top_level_navigation=(rtype == "Document"),
            )
            self._record_net_event(url, rtype, allowed, reason, is_redirect=is_redirect)
            if req_id:
                if allowed:
                    await self._send_fire("Fetch.continueRequest", {"requestId": req_id}, session_id=session_id)
                else:
                    await self._send_fire(
                        "Fetch.failRequest",
                        {"requestId": req_id, "errorReason": "BlockedByClient"},
                        session_id=session_id,
                    )

    async def _send_fire(self, method: str, params: dict[str, Any], session_id: str | None = None) -> None:
        self._cmd_id += 1
        payload: dict[str, Any] = {"id": self._cmd_id, "method": method, "params": params}
        if session_id:
            payload["sessionId"] = session_id
        await self._ws.send(json.dumps(payload))

    async def _read_events(self) -> None:
        try:
            async for raw in self._ws:
                msg = json.loads(raw)
                cid = msg.get("id")
                if cid is not None and cid in self._pending:
                    fut = self._pending.pop(cid)
                    if not fut.done():
                        if "error" in msg:
                            fut.set_exception(RuntimeError(str(msg["error"])))
                        else:
                            fut.set_result(msg.get("result") or {})
                elif msg.get("method"):
                    asyncio.create_task(self._handle_cdp_event(msg))
        except Exception:
            for fut in self._pending.values():
                if not fut.done():
                    fut.set_exception(RuntimeError("CDP socket closed"))
            self._pending.clear()

    async def _send_raw(self, method: str, params: dict[str, Any], session_id: str | None = None) -> dict[str, Any]:
        self._cmd_id += 1
        cid = self._cmd_id
        fut: asyncio.Future[dict[str, Any]] = self._loop.create_future()
        self._pending[cid] = fut
        payload: dict[str, Any] = {"id": cid, "method": method, "params": params}
        if session_id:
            payload["sessionId"] = session_id
        await self._ws.send(json.dumps(payload))
        return await asyncio.wait_for(fut, timeout=15.0)

    def eval_js(self, expression: str, timeout: float = 10.0) -> Any:
        """Evaluate a benign expression in the isolated guest context (used for authorized tools/tests)."""
        res = self._coro(self._send_raw("Runtime.evaluate", {
            "expression": expression,
            "awaitPromise": True,
            "returnByValue": True,
        }), timeout=timeout)
        return (res.get("result") or {}).get("value")

    def measure_resources(self) -> dict[str, Any]:
        """Measure actual Chromium process-tree RSS MiB, profile dir MiB, and elapsed seconds."""
        rss_bytes = 0
        proc_count = 0
        if self.proc is not None and self.proc.poll() is None:
            try:
                root_p = psutil.Process(self.proc.pid)
                procs = [root_p, *root_p.children(recursive=True)]
                for p in procs:
                    try:
                        rss_bytes += p.memory_info().rss
                        proc_count += 1
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        disk_bytes = 0
        if self.profile_dir.exists():
            for fp in self.profile_dir.rglob("*"):
                if fp.is_file():
                    try:
                        disk_bytes += fp.stat().st_size
                    except OSError:
                        pass
        elapsed_s = round(max(0.0, time.monotonic() - self.started_monotonic), 1) if self.started_monotonic else 0.0
        return {
            "rss_mib": round(rss_bytes / (1024 * 1024), 1),
            "max_ram_mib": self.max_ram_mib,
            "process_count": proc_count,
            "profile_disk_mib": round(disk_bytes / (1024 * 1024), 2),
            "max_disk_mib": self.max_disk_mib,
            "elapsed_s": elapsed_s,
            "max_runtime_s": self.max_runtime_s,
            "blocked_requests": self.blocked_request_count,
            "allowed_requests": self.allowed_request_count,
            "terminated_reason": self.terminated_reason,
        }

    def enforce_resource_limits(self) -> tuple[bool, str | None]:
        """Enforce measured RAM, profile-disk, and runtime limits by closing guest cleanly on breach."""
        m = self.measure_resources()
        if m["rss_mib"] > self.max_ram_mib:
            self.terminated_reason = f"RAM_LIMIT_EXCEEDED ({m['rss_mib']} MiB > {self.max_ram_mib} MiB)"
            self.close()
            return False, self.terminated_reason
        if m["profile_disk_mib"] > self.max_disk_mib:
            self.terminated_reason = f"DISK_LIMIT_EXCEEDED ({m['profile_disk_mib']} MiB > {self.max_disk_mib} MiB)"
            self.close()
            return False, self.terminated_reason
        if m["elapsed_s"] > self.max_runtime_s:
            self.terminated_reason = f"RUNTIME_LIMIT_EXCEEDED ({m['elapsed_s']}s > {self.max_runtime_s}s)"
            self.close()
            return False, self.terminated_reason
        return True, None

    def capture_frame(self, fmt: str = "jpeg", quality: int = 72) -> StreamFrame:
        if self.closed or not self._started:
            raise RuntimeError("Browser guest session is not running.")
        t0 = time.perf_counter()
        res = self._coro(self._send_raw("Page.captureScreenshot", {"format": fmt, "quality": quality} if fmt == "jpeg" else {"format": "png"}))
        raw = base64.b64decode(res["data"])
        lat = (time.perf_counter() - t0) * 1000.0
        mime = "image/jpeg" if fmt == "jpeg" else "image/png"
        return self.broker.push_encoded_frame(
            self.workspace_id, raw, self.width, self.height,
            mime_type=mime, latency_ms=lat, source_kind="BROWSER_CDP",
        )

    def resize(self, width: int, height: int) -> StreamFrame:
        w = max(320, min(2560, int(width)))
        h = max(240, min(1440, int(height)))
        self.width, self.height = w, h
        self._coro(self._send_raw("Emulation.setDeviceMetricsOverride", {
            "width": w, "height": h, "deviceScaleFactor": 1, "mobile": False,
        }))
        return self.capture_frame()

    def navigate(self, url: str) -> dict[str, Any]:
        clean = (url or "").strip()
        allowed, reason = evaluate_guest_url_policy(
            clean,
            self.network_mode,
            self.egress_allowlist,
            is_top_level_navigation=True,
        )
        if not allowed:
            self._record_net_event(clean, "Document", False, reason)
            raise PermissionError(f"Guest navigation blocked ({reason})")
        self._coro(self._send_raw("Page.navigate", {"url": clean}))
        time.sleep(0.2)
        frame = self.capture_frame()
        return {"ok": True, "url": clean, "frame_seq": frame.seq}

    def dispatch_input(self, event: dict[str, Any]) -> dict[str, Any]:
        """Inject a real mouse/wheel/keyboard/text event strictly into this isolated guest."""
        etype = str(event.get("type", ""))
        if etype in {"mousePressed", "mouseReleased", "mouseMoved", "mouseWheel"}:
            x = float(max(0, min(self.width, float(event.get("x", 0)))))
            y = float(max(0, min(self.height, float(event.get("y", 0)))))
            params: dict[str, Any] = {
                "type": etype,
                "x": x,
                "y": y,
                "modifiers": int(event.get("modifiers", 0)),
            }
            if etype in {"mousePressed", "mouseReleased"}:
                params["button"] = str(event.get("button", "left"))
                params["clickCount"] = int(event.get("clickCount", 1))
            if etype == "mouseWheel":
                params["deltaX"] = float(event.get("deltaX", 0))
                params["deltaY"] = float(event.get("deltaY", 0))
            self._coro(self._send_raw("Input.dispatchMouseEvent", params))
            return {"ok": True, "type": etype}

        if etype in {"keyDown", "keyUp"}:
            key = str(event.get("key", ""))
            params = {"type": etype, "key": key, "modifiers": int(event.get("modifiers", 0))}
            if event.get("code"):
                params["code"] = str(event["code"])
            if etype == "keyDown" and len(key) == 1:
                params["text"] = key
            self._coro(self._send_raw("Input.dispatchKeyEvent", params))
            return {"ok": True, "type": etype}

        if etype == "insertText":
            txt = str(event.get("text", ""))
            if event.get("source") == "clipboard" and not event.get("clipboard_allowed", False):
                raise PermissionError("Clipboard paste requires explicit clipboard permission.")
            self._coro(self._send_raw("Input.insertText", {"text": txt}))
            return {"ok": True, "type": "insertText", "chars": len(txt)}

        raise ValueError(f"Unsupported guest input event type: {etype!r}")

    def read_guest_state(self) -> dict[str, Any]:
        """Read benign guest page state for verification & authorized accessibility tools."""
        val = self.eval_js(
            "typeof window.__OPERYN_GUEST_STATE__ === 'function' ? window.__OPERYN_GUEST_STATE__() : {url: location.href, title: document.title}"
        )
        return dict(val or {})

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            if self._ws is not None and self._loop.is_running():
                asyncio.run_coroutine_threadsafe(self._ws.close(), self._loop).result(timeout=2.0)
        except Exception:
            pass
        try:
            if self._loop.is_running():
                self._loop.call_soon_threadsafe(self._loop.stop)
            if self._thread.is_alive():
                self._thread.join(timeout=2.0)
            if not self._loop.is_running() and not self._loop.is_closed():
                self._loop.close()
        except Exception:
            pass
        if self.proc is not None:
            try:
                root_p = psutil.Process(self.proc.pid)
                for child in root_p.children(recursive=True):
                    try:
                        child.terminate()
                    except Exception:
                        pass
                root_p.terminate()
                self.proc.wait(timeout=4.0)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
        self.broker.clear(self.workspace_id)
        shutil.rmtree(self.profile_dir, ignore_errors=True)

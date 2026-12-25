#!/usr/bin/env python3
"""REAL Isolated Visual Browser Workspace powered by Chrome DevTools Protocol (CDP).

Provides an authentic, interactive, visually streamed guest session on Baymax RIGHT NOW
with zero privileged installs and ZERO host desktop capture:
  - Dedicated throwaway Edge/Chrome `--user-data-dir` (never reads host cookies/history/tabs)
  - Strictly loopback CDP debugging port (`127.0.0.1:0` -> ephemeral free port)
  - Real viewport frame capture (`Page.captureScreenshot` -> JPEG/PNG bytes pushed into DesktopStreamBroker)
  - Real mouse/wheel/drag/click/keyboard/modifier/text/resize injection ONLY into this isolated guest
  - Built-in benign isolated guest desktop app (interactive Text Editor, File Notes, Calculator, URL bar)
  - Egress policy enforced BEFORE navigation (`OFFLINE` allows only `data:`/`about:`/`127.0.0.1`)
  - Clean teardown kills browser process & deletes temp profile directory

Classification: BROWSER_WORKSPACE (NOT a kernel-isolated VM — always labeled honestly!).
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import websockets

from operyn.runtime.backends import find_chromium_binary
from operyn.runtime.egress import check_egress
from operyn.runtime.streaming import DesktopStreamBroker, StreamFrame


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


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
        <button class="btn active" id="btn-notes" onclick="openApp('notes')">📝 Notes Editor</button>
        <button class="btn" id="btn-clicks" onclick="clickCounter()">🖱 Click Test (<span id="cnt">0</span>)</button>
        <button class="btn" id="btn-clear" onclick="document.getElementById('editor').value=''">🧹 Clear Editor</button>
        <div class="kv"><small>Last pointer</small><span id="ptr">none</span></div>
        <div class="kv"><small>Scroll delta</small><span id="scr">0</span></div>
        <div class="kv"><small>Viewport</small><span id="vp">—</span></div>
        <div class="kv"><small>Isolation</small><span>No host cookies<br>No host screen<br>No home mount</span></div>
      </div>
    </div>
    <div class="card">
      <div class="card-h"><span>Isolated Notepad — {safe_ws}</span><span id="chars">0 chars</span></div>
      <textarea id="editor" autofocus placeholder="Click here and type to verify real isolated guest input..."></textarea>
      <div class="status">
        <span id="evt-log">Ready inside isolated browser guest.</span>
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
    is_host_screen: false,
  }});
</script>
</body>
</html>"""


class BrowserGuestSession:
    """One isolated headless Chromium guest driven via loopback CDP WebSocket."""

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
    ):
        self.workspace_id = workspace_id
        self.label = label
        self.broker = broker
        self.width = int(width)
        self.height = int(height)
        self.accent_hex = accent_hex
        self.network_mode = network_mode
        self.egress_allowlist = list(egress_allowlist or [])

        self.profile_dir = Path(tempfile.mkdtemp(prefix=f"operyn_guest_{workspace_id}_"))
        self.debug_port = _pick_free_port()
        self.proc: subprocess.Popen[bytes] | None = None
        self.ws_url: str = ""
        self.closed = False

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

    def start(self) -> dict[str, Any]:
        binary = find_chromium_binary()
        if not binary:
            raise RuntimeError("No Edge or Chrome binary available for BROWSER_WORKSPACE.")

        self._thread.start()
        args = [
            binary,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--disable-sync",
            "--disable-background-networking",
            "--disable-dev-shm-usage",
            f"--window-size={self.width},{self.height}",
            f"--user-data-dir={self.profile_dir}",
            f"--remote-debugging-port={self.debug_port}",
            "--remote-debugging-address=127.0.0.1",
            "about:blank",
        ]
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        # Wait up to 15s for loopback CDP endpoint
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
        return {"ws_id": self.workspace_id, "width": self.width, "height": self.height, "first_frame_seq": frame.seq, "first_frame_sha256": frame.sha256}

    async def _connect_and_seed(self) -> None:
        self._ws = await websockets.connect(self.ws_url, max_size=16 * 1024 * 1024)
        self._reader_task = asyncio.create_task(self._read_events())
        await self._send_raw("Page.enable", {})
        await self._send_raw("Runtime.enable", {})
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
        except Exception:
            for fut in self._pending.values():
                if not fut.done():
                    fut.set_exception(RuntimeError("CDP socket closed"))
            self._pending.clear()

    async def _send_raw(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self._cmd_id += 1
        cid = self._cmd_id
        fut: asyncio.Future[dict[str, Any]] = self._loop.create_future()
        self._pending[cid] = fut
        await self._ws.send(json.dumps({"id": cid, "method": method, "params": params}))
        return await asyncio.wait_for(fut, timeout=15.0)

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
        if clean.startswith(("data:", "about:")):
            pass
        else:
            parsed = urllib.parse.urlparse(clean)
            host = (parsed.hostname or "").lower()
            if parsed.scheme not in {"http", "https"} or not host:
                raise ValueError(f"Unsupported guest navigation URL: {clean!r}")
            if host not in {"127.0.0.1", "localhost", "::1"}:
                if not check_egress(host, set(self.egress_allowlist), offline_mode=(self.network_mode == "OFFLINE")):
                    raise PermissionError(f"Guest egress blocked to host '{host}' (network_mode={self.network_mode}).")
        self._coro(self._send_raw("Page.navigate", {"url": clean}))
        time.sleep(0.15)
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
        res = self._coro(self._send_raw("Runtime.evaluate", {
            "expression": "typeof window.__OPERYN_GUEST_STATE__ === 'function' ? window.__OPERYN_GUEST_STATE__() : {url: location.href, title: document.title}",
            "returnByValue": True,
        }))
        return dict((res.get("result") or {}).get("value") or {})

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
        except Exception:
            pass
        if self.proc is not None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=4.0)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
        self.broker.clear(self.workspace_id)
        shutil.rmtree(self.profile_dir, ignore_errors=True)

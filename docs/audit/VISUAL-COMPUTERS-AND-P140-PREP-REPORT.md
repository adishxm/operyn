# Operyn Elite — Real Visual Computers & Provisional P140–P156 Prep Report

- **Date:** 2026-12-25
- **Branch:** `feat/visual-computers-and-p140-prep` (branched from `main` @ `6af7a04`)
- **Founder:** Aditya Kumar Sharma (`crafted by adishxm.`)
- **Official `.brain` Governance:** Preserved completely untouched — **`122 PASS`, `17 TEST_PASS_REVIEW_PENDING` (`B1`–`B5`), `17 LOCKED` (`P140`–`P156`)**. `release-check` remains **`RELEASE_BLOCKED`**. Zero fabricated reviews or unlocked gates.

## 1. Real Visual Virtual Computer Implementation

Replaced the old metadata-only/flag-only stubs with an authentic, interactive, isolated visual guest viewer inside the approved Operyn Elite UI v4:

- **Typed Backend Registry ([src/operyn/runtime/backends.py](../../src/operyn/runtime/backends.py)):**
  - Honestly classifies all 5 tiers: `BROWSER_WORKSPACE` (`READY` on Baymax via Edge/Chrome + CDP), `KERNEL_VM` (`qemu_vm` & `virtualbox_vm` — `HOST_BLOCKED`), `ISOLATED_GUI_SANDBOX` (`wsl2_gui_sandbox` — `HOST_BLOCKED`), and `PROCESS_SANDBOX_NOT_VM` (`READY`, CLI only).
  - Never silently falls back from `require_kernel_vm=True` to a process sandbox (`vm_backend.py` raises `KERNEL_VM_UNAVAILABLE` even if a binary exists without an approved signed guest image).
- **Real Hardened Isolated Visual Guest ([src/operyn/runtime/browser_guest.py](../../src/operyn/runtime/browser_guest.py)):**
  - Dedicated throwaway Chromium `--user-data-dir` (zero host cookies, zero host screen capture, zero home mounts), loopback-only CDP port (`127.0.0.1:0`).
  - Browser-boundary hardening flags: `--host-resolver-rules` (`MAP * ~NOTFOUND` in `OFFLINE`; explicit non-wildcard `EXCLUDE` in `ALLOWLIST`), `--disable-quic`, `--no-proxy-server`, `--disable-background-networking`, `--force-webrtc-ip-handling-policy=disable_non_proxied_udp`, `--disable-features=NetworkPrediction,DnsOverHttps,AudioServiceOutOfProcess,TranslateUI`, `--block-new-web-contents`, `--deny-permission-prompts`.
  - Real CDP `Fetch.enable` interception across main page, iframes, redirects, subresources, `ws://`/`wss://`, and auto-attached Workers / ServiceWorkers / SharedWorkers via `Target.setAutoAttach`.
  - Single-source-of-truth `evaluate_guest_url_policy()` blocks `file://`, `filesystem:`, `chrome://`, `edge://`, `devtools://`, `ftp://`, cloud metadata (`169.254.169.254`), and unauthorized local/host loopback services (**loopback/private allowlist entries require exact `host:port` match** so one test fixture port never exposes Operyn's `web_bridge`).
  - `Page.setDownloadBehavior(behavior="deny")` blocks downloads to host disk; `psutil` enforces process-tree RAM, profile disk, runtime caps, and `VirtualComputerManager.max_browser_sessions`.
  - Bounded sanitized `network_events` log (origin/scheme/decision only; never query secrets).
  - Clean event-loop shutdown (`self._loop.close()`) with zero `ResourceWarning`.
- **Bounded Frame Broker ([src/operyn/runtime/streaming.py](../../src/operyn/runtime/streaming.py)):**
  - Preserves P079 metadata compatibility while adding SHA-256-digested encoded frames, ring-buffer back-pressure (`dropped` counter), measured FPS/latency, and clear-on-disconnect/stop (`204 NO_LIVE_STREAM`).
- **Race-Safe Exclusive Control Lease ([src/operyn/runtime/takeover.py](../../src/operyn/runtime/takeover.py)):**
  - Preserves P080 `ControlHandoff` compatibility while adding `ExclusiveControlLease`: atomic `AGENT <-> HUMAN` transitions, short-lived per-viewer tokens, monotonic `seq` replay protection, cross-workspace input rejection, clipboard permission check, held-key release on disconnect (fail-closed), emergency stop enforcement, and explicit owner confirmation to return control.
- **Authenticated Bridge & UI v4 Live Viewer ([web_bridge.py](../../src/operyn/desktop/web_bridge.py), [app.js](../../src/operyn/desktop/ui_web/app.js), [style.css](../../src/operyn/desktop/ui_web/style.css)):**
  - New endpoints: `/api/vm/registry`, `/api/vm/browser/create`, `/api/vm/viewer/open`, `/api/vm/viewer/frame` (real binary JPEG + telemetry headers), `/api/vm/viewer/input`, `/api/vm/viewer/resize`, `/api/vm/viewer/navigate`, `/api/vm/viewer/heartbeat`, `/api/vm/viewer/disconnect`, `/api/vm/agent-input`, `/api/vm/guest-state`.
  - Added `blob:` to `img-src` in `CSP_HEADER` after visual screenshot audit caught CSP blocking `URL.createObjectURL(blob)`.
  - Embedded `Live Desktop` primary viewport with workspace tabs, `Take over` / `Return control` modal confirmation, `Console & Logs` tab, `Runtime Backends (5)` registry tab, measured FPS/latency/SHA-256 telemetry, clipboard opt-in, resize presets, and fullscreen.

## 2. Verification Evidence (Real Runs, Zero Fake Frames)

- **Adversarial Isolation & Lease Race Suite ([test_browser_isolation_adversarial.py](../../tests/integration/test_browser_isolation_adversarial.py)):** **`4/4 OK` (`13.836s`, zero warnings)**
  - `OFFLINE` blocked `fetch()`, `<img src>`, `<script src>`, `new WebSocket()`, dedicated `new Worker()`, DNS (`*.invalid`), `file://` host canary, and Operyn's own `web_bridge` (`/api/health`) — **0 hits reached the unauthorized server**.
  - `ALLOWLIST` permitted exact `127.0.0.1:<allowed_port>` while blocking `302` redirect to disallowed port (**0 hits**), direct disallowed port, and `download` attribute (`0` files saved to disk).
  - Enforced `BROWSER_SESSION_LIMIT_REACHED` cap, real `psutil` RSS measurement, `RAM_LIMIT_EXCEEDED` clean termination, and concurrent `AGENT`/`HUMAN` takeover race checks (`0` violations).
- **Visual Computer E2E ([test_visual_computers.py](../../tests/integration/test_visual_computers.py)):** **`3/3 OK` (`18.500s`)**
  - Receipt: [visual_computer_acceptance.json](evidence/visual_computer_acceptance.json)
  - Two distinct isolated Chromium guests rendered distinct SHA-256 JPEG images (`vc_live_guest_alpha.jpg`, `vc_live_guest_beta.jpg`).
  - Verified `OPERYN_VISUAL_OK_7421` typed input, button click (`1`), wheel scroll (`120`), resize (`1024×640 → 1280×720`), pixel digest change, zero cross-session leakage, agent blocked during human control, clipboard opt-in enforced, offline egress blocked, stale human lease rejected, agent resumed after owner confirmation, and `204 NO_LIVE_STREAM` after stop.
- **UI v4 Live Viewer Screenshot:** [vc_ui_v4_viewer.png](evidence/vc_ui_v4_viewer.png) (`118,331` bytes) — visually inspected showing live `1024×640` guest (`OPERYN_LIVE_VIEWER_INSIDE_UI_V4`, `HUMAN CONTROLLING`, `35.8 ms`, `seq #2`, `Release blocked · 17 locked`) inside approved Operyn Elite UI v4.
- **Provisional P140–P156 Prep Harness ([test_p140_p156_prep.py](../../tests/provisional/test_p140_p156_prep.py)):** **`6/6 OK` (`2.394s`)**
  - Generated real SBOM & source hash manifest: [provisional_p144_sbom.json](evidence/provisional_p144_sbom.json) (`155` installed packages, `120` source files).
  - Verified legacy schema migration, backup/restore digest, credential redaction, cross-workspace isolation, emergency stop, and official release gate still strictly `BLOCKED`.
- **Full Regressions (`OVERALL_FAIL=0`):**
  - `test_real_autonomous_engine.py`: **`5/5 OK` (`18.033s`)**
  - `test_web_bridge_ui.py`: **`2/2 OK` (`9.897s`)**
  - `test_providers_vault_vm.py`: **`5/5 OK` (`9.600s`)**
  - `P075`–`P082` (upgraded `P079` and `P080`) + `P131`: **ALL OK**

## 3. Complete 156-Phase Honest Matrix & Remaining Blockers

See [ALL-156-PHASE-MATRIX.md](ALL-156-PHASE-MATRIX.md) (generated directly from live read-only `python .brain/brain.py status`).

### Exact Genuine Remaining Blockers
1. **Kernel VM Backend (`P141` / `KERNEL_VM`):** Baymax (`Windows 11 Home`, `16 GB` RAM, `~719 MiB` free above `2048 MiB` owner reserve in latest probe) has no QEMU / VirtualBox / WSL2 distro / Docker / Hyper-V / Windows Sandbox. Owner must approve installing a hypervisor and free RAM before a dedicated Linux kernel VM can boot.
2. **Independent Human Reviews (`B1`–`B5`):** 17 `TEST_PASS_REVIEW_PENDING` phases (`P007`, `P026`, `P036`, `P045`, `P050`, `P060`, `P071`, `P072`, `P082`, `P087`, `P094`, `P103`, `P110`, `P117`, `P124`, `P134`, `P139`) require genuine human `REVIEW.json` approvals to legally unlock `P140`–`P156`.
3. **Live Paid Provider Key:** Real API acceptance requires owner entering an authorized key in Settings with explicit billing consent.
4. **Live Browser/Email OAuth & Real Multi-Device Mesh (`P095`–`P103`, `P111`–`P139`, `P150`):** Require real authorized accounts and ≥2 consenting paired devices.
5. **Code-Signing & Release Go/No-Go (`P152`, `P155`, `P156`):** Require trusted signing infrastructure and genuine independent approval.

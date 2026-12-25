# Live Model Providers, OS Vault & Virtual Computer Runtime Report

- **Date:** 2026-12-25
- **Founder / Owner:** Aditya Kumar Sharma
- **Base commit:** `2a68cb189add4609bdfcc3b2e0cad918cfd9281b` (`main`)
- **Version:** `0.2.0-local-alpha`

## 1. Summary of Completed Work

### A. Real OS-Backed Secret Vault (`src/operyn/identity/win_vault.py`)
- Primary backend: **Windows Credential Manager** (`advapi32.dll` `CredWriteW` / `CredReadW` / `CredDeleteW`, `CRED_TYPE_GENERIC`, target prefix `OperynElite/Provider/`).
- Fallback backend: **Windows DPAPI** (`crypt32.dll` `CryptProtectData` / `CryptUnprotectData`).
- Verified live on Baymax (`test_01_real_windows_credential_manager_and_dpapi_roundtrip` — stored synthetic canary, read back exact value, verified ciphertext contains no plaintext, deleted cleanly).
- Only opaque references (`credman://`, `dpapi://`) are stored in SQLite `provider_profiles`. Zero plaintext keys in SQLite, `settings.json`, Git, logs, screenshots, prompts, or artifacts.
- `redact_secrets()` strips known key values plus `sk-`, `sk-ant-`, `AIza`, `nvapi-`, Bearer, and `x-api-key` patterns across audit logs, build logs, prompts, and error messages.

### B. Provider Profiles & Live HTTP/SSE Adapters (`src/operyn/models/providers.py`)
- Supports **OpenAI, Anthropic, Gemini, NVIDIA NIM, Ollama (loopback), and Custom OpenAI-compatible** endpoints using Python stdlib `urllib` (zero new dependencies).
- Strict endpoint validation: requires `https://` for remote hosts; permits `http://` only for loopback (`127.0.0.1`, `localhost`, `::1`); blocks `file://`, embedded URL credentials, and cloud metadata endpoints (`169.254.169.254`).
- Real `Test Connection` executes one minimal authorized request (`"Reply with exactly: OK"`, `max_tokens=16`), requires explicit owner billing confirmation dialog for non-local providers, displays latency ms, token usage, HTTP status, and redacted response.
- Verified over a real ephemeral loopback HTTP/SSE server (`test_03_live_loopback_http_streaming_errors_and_billing_guard`): `200 OK`, SSE streaming, billing-consent refusal, `401 INVALID_CREDENTIALS`, `429 RATE_LIMITED`, `404 MODEL_INCOMPATIBLE`, and unreachable endpoint `OFFLINE_OR_UNREACHABLE`.

### C. Multi-Role Model Routing (`src/operyn/models/router.py` + `app_service.py`)
- Separate provider/model + fallback priority assignments persisted in SQLite `role_routing` for `chat`, `planner`, `orchestrator`, `worker`, and `finalizer`.
- Enforces offline mode, private-context guard (`allow_private_context=False` blocks sending flagged private context to remote providers), RPM rate limiting, USD spending cap (`QUOTA_EXCEEDED`), bounded retry on transient errors, cancellation, and explicit `LIVE` (`simulated=False`) vs `FIXTURE` (`simulated=True`) tagging.

### D. Honest Virtual Computer Runtime (`src/operyn/runtime/vm_backend.py` + `Virtual Computers` Panel)
- Live read-only Baymax probe measured:
  - **OS:** `Microsoft Windows 11 Home Single Language (Build 26300)`
  - **Headroom:** `16087.9 MiB` total RAM (`~1330–2027 MiB` free), **`~8.98–9.29 GB` free disk** (below `15 GB` owner reserve!)
  - **Hypervisors / Runtimes:** `wsl.exe` stub only (no WSL2 platform/distro installed); `Docker`, `Podman`, `VirtualBox`, `QEMU`, `VMware`, `Hyper-V`, `Windows Sandbox` all absent.
  - **Result:** `kernel_vm_supported = False`, `kernel_vm_capacity_now = 0`, `gpu_passthrough_supported = False` (`CPU_ONLY`).
- Operyn makes **zero privileged host changes** and refuses to fake a kernel VM (`require_kernel_vm=True` raises `KERNEL_VM_UNAVAILABLE (capacity=0)`).
- Provides an explicitly labeled **`PROCESS_SANDBOX_NOT_VM`** (`kernel_vm_isolated=False`) local workspace lifecycle with quotas, offline/allowlist egress enforcement, hash-verified snapshots/restore, manual owner takeover/return control, safe teardown, and sanitized live console logs.

### E. Upgraded 13-View Native Desktop UI (`src/operyn/desktop/app.py`)
- Added **Virtual Computers** panel (`vms`).
- Upgraded **Settings & Providers** into a 3-tab `ttk.Notebook`:
  1. `Model Providers & API Keys` (masked entry cleared immediately on save, dropdown + manual model ID, `Test Connection (may bill credits)`, `Scan Local Ollama`, delete key/profile)
  2. `Role Routing & Budgets` (per-role primary/fallback selectors + live usage/errors/cost/mode table)
  3. `General, Reserves & Help` (owner reserves, offline mode, adapter & OS vault status)
- Green `LIVE` / `LIVE_LOCAL` badge in top header when a configured provider is active vs amber `FIXTURE · OFFLINE`.

## 2. Verification Results

- `python tests/integration/test_providers_vault_vm.py` → **`5/5 OK`** (includes real Windows Credential Manager + DPAPI round-trips, real loopback HTTP/SSE server, secret redaction, privacy guard, honest VM probe & sandbox lifecycle, and GUI Settings/VMs smoke).
- `python tests/integration/test_desktop_e2e_gui.py` → **`3/3 OK`** (full disposable-project vertical slice + close/relaunch resume + failure/retry/cancel/emergency stop/disconnected model).
- Regressions: `P002`, `P013`, `P014`, `P019`, `P050`, `P075`, `P082` → **all PASS**.
- Exact launcher: `cmd.exe /c launch_operyn.bat` opened the full `1280x816` 13-view workbench cleanly (fresh v2 screenshot omitted from Git because it displayed the owner's local app-data path; sanitized isolated-vault screenshots saved under `docs/audit/evidence/10_settings_providers.png`, `11_settings_routing.png`, and `12_virtual_computers.png`).

## 3. Precise Real-World Blockers (Completed vs Remaining)

| Item | Status | Blocker / Next Action |
| --- | --- | --- |
| Windows Credential Manager & DPAPI vault | **COMPLETE & TESTED** | Live round-trip verified on Baymax |
| Provider profile CRUD, endpoint validation, redaction | **COMPLETE & TESTED** | Zero plaintext keys in SQLite/settings/logs |
| Real HTTP/SSE adapter & error taxonomy | **TESTED (loopback HTTP)** | No live paid provider key entered/confirmed yet; owner may enter key in Settings and click `Test Connection` (note: env var name `GOOGLE_API_KEY` was detected, value never read or called silently) |
| Local Ollama server | **READY (offline)** | Ollama is not installed/running on `127.0.0.1:11434` |
| Kernel-isolated Virtual Computer VM | **BLOCKED (host limits)** | Needs: (1) free disk >= 19 GB (`~9 GB` free now), (2) >= 3.1 GiB free RAM, (3) owner-approved install of WSL2 (`wsl --install`), VirtualBox, or QEMU |
| Remote Team/Mesh compute | **SIMULATION ONLY** | Real pairing, NAT traversal & security reviews pending |
| `P140`–`P156` hard security/release gates | **LOCKED** | Preserved; `brain.py release-check` remains `RELEASE_BLOCKED` |

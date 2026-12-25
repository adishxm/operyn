# Operyn Elite

**Desktop-first, Windows-first, local-first (cloud optional) personal assistant and multi-agent software-building workbench.**

- **Founder:** Aditya Kumar Sharma (`crafted by adishxm.` — https://github.com/adishxm)
- **Historical name:** Forge (audited in `P003` — source unavailable in authorized scope → `CLEAN_ROOM_BUILD`)
- **Repository:** https://github.com/adishxm/operyn
- **Branch:** `main` (includes merged `feat/native-elite-ui-v4` — complete approved Operyn Elite UI v4)
- **Governance mode:** `provisional_solo_dev` ([ADR-0008](.brain/.decisions/ADR-0008-PROVISIONAL-SOLO-DEV-GOVERNANCE.md)) — release gate strictly **`BLOCKED`** (`150 phase(s) not final PASS`)

## Honest Product Status

Operyn Elite launches as a **real, integrated, local-first native Windows desktop workbench** backed by a typed SQLite WAL service facade ([src/operyn/app_service.py](src/operyn/app_service.py)).

> **Important distinction:** `.brain` phase counts measure **local implementation/evidence receipts**, NOT production readiness or live external activation. Live paid provider calls, kernel-isolated VMs, live browser/email automation, remote multi-device compute mesh, and signed installers remain unactivated until their prerequisites, security reviews (`P140`–`P156`), and explicit owner consent are complete.

| Category | Verified Reality |
| --- | --- |
| **Native Desktop UI (`v4`)** | Launched by `launch_operyn.bat` and [src/operyn/desktop/shell.py](src/operyn/desktop/shell.py) via Edge/WebView2 `--app` window mode over a loopback-only (`127.0.0.1:0`), session-token-authenticated (`X-Operyn-Token`), CSP-hardened bridge ([web_bridge.py](src/operyn/desktop/web_bridge.py)). Exact approved `operyn.` wordmark + golden `ELITE` badge, `crafted by adishxm.`, bundled `DMMono-Regular.ttf`, pure-black/graphite shell, glass-and-grain composer, 4px arrow-free scrollbars, centered collapsed icon rail, `Execution Trace` (`Waterfall` & `Console`), bottom-right toasts, persistent `Smooth`/`Reduced`/`Off` motion, and **23 real routes** wired to `OperynService` (stdlib `tkinter` fallback preserved in [app.py](src/operyn/desktop/app.py)). |
| **OS-Backed Secret Vault** | Real **Windows Credential Manager** (`advapi32.dll`) + **DPAPI** fallback (`crypt32.dll`) in [win_vault.py](src/operyn/identity/win_vault.py), live round-trip verified on Baymax. Only opaque refs (`credman://`, `dpapi://`) persist in SQLite; zero plaintext keys in SQLite, `settings.json`, Git, logs, or screenshots. `FixtureVault` is retained only for isolated unit/legacy tests. |
| **Model Providers & Routing** | Real stdlib HTTP/SSE adapters ([providers.py](src/operyn/models/providers.py)) and multi-role router ([router.py](src/operyn/models/router.py)) for **OpenAI, Anthropic, Gemini, NVIDIA NIM, Ollama (loopback), and Custom OpenAI-compatible** endpoints (`chat`, `planner`, `orchestrator`, `worker`, `finalizer`). Enforces HTTPS/loopback-only URLs, privacy guard, RPM/USD caps, explicit billing-consent prompt before `Test Connection`, and `LIVE` vs `FIXTURE` labeling. Verified against an ephemeral loopback HTTP/SSE server (no live paid key tested without owner entry & consent). |
| **Virtual Computer Runtime** | Live read-only Baymax probe ([vm_backend.py](src/operyn/runtime/vm_backend.py)) reports **`kernel_vm_supported = False`, `kernel_vm_capacity_now = 0`** (Win 11 Home; no WSL2/Docker/VirtualBox/QEMU/Hyper-V). Provides explicitly labeled `PROCESS_SANDBOX_NOT_VM` (`kernel_vm_isolated = False`) workspaces with quotas, egress policy, hash-verified snapshots, manual takeover, and sanitized console logs — never misrepresented as a kernel VM. |
| **Verified Integration Suites** | `test_web_bridge_ui.py` (**`2/2`** PASS — auth/CSP, branding, all 23 routes, redaction, disposable `calc.py` E2E + `worker/*` commit + audit hash chain + motion persistence), `test_providers_vault_vm.py` (**`5/5`** PASS — real CredMan/DPAPI, loopback HTTP/SSE + errors, redaction, privacy guard, honest VM probe & sandbox lifecycle), `test_desktop_e2e_gui.py` (**`3/3`** PASS — full Tk workbench E2E + restart/resume). |
| **Simulation / Offline-Only** | Default model mode (`FIXTURE`), browser/email automation (`SIMULATION ONLY`), automations scheduler (offline), and team/mesh multi-node compute (`SIMULATION ONLY`). |
| **Hard-Locked Release Gates** | **`P140`–`P156` are strictly `LOCKED`** (non-deferrable `B6` security assurance and `B7` release readiness gates + transitive phases). |

## `.brain` Governance Status (`139 / 156` Local Receipts — Stopped at `P140`)

| Status | Count | Phases & Notes |
| --- | --- | --- |
| **`PASS`** *(local finalized; provisional ancestors tracked by `release-check`)* | **122** | `P001`–`P006` final `PASS` (`P006` flagged for optional independent batch re-confirmation in `B1-GOVERNANCE`); `P008`–`P138` non-review phases finalized locally |
| **`TEST_PASS_REVIEW_PENDING`** | **17** | Awaiting genuine independent human review in [REVIEW-QUEUE.md](.brain/REVIEW-QUEUE.md): `P007` (`B1`), `P026`, `P036`, `P045`, `P050` (`B2`), `P060`, `P071`, `P072`, `P082`, `P087` (`B3`), `P094`, `P103`, `P110` (`B4`), `P117`, `P124`, `P134`, `P139` (`B5`) |
| **`LOCKED`** | **17** | `P140`–`P156`: `B6-HARD-SECURITY-ASSURANCE` (`P140`–`P147`), `B7-HARD-RELEASE-READINESS` (`P151`, `P152`, `P155`, `P156`), plus transitively locked `P148`–`P150`, `P153`, `P154` |

Live controller checks:

```bash
python .brain/brain.py validate
python .brain/brain.py status
python .brain/brain.py next           # -> ALL_IMPLEMENTED_OR_AWAITING_BATCH_REVIEW
python .brain/brain.py review-queue
python .brain/brain.py release-check  # -> EXIT 2 (RELEASE_BLOCKED: 150 phase(s) not final PASS)
```

### What Unlocks `P140`–`P156`
1. Genuine independent human `REVIEW.json` approvals for pending batches **`B1`–`B5`** (no fabricated or self-approved reviews).
2. Real-world prerequisites before `B6`/`B7`: owner-entered live API key tested in Settings (never shared in chat), owner-approved hypervisor install (`wsl --install`, VirtualBox, or QEMU) for kernel VM isolation (`P141`), real multi-device pairing (`P150`), code-signing/installer pipeline (`P152`), and independent security review (`P147`).

## Quick Start

Double-click **`launch_operyn.bat`** (Windows) or run:

```bash
# Launch the full native Operyn Elite v4 desktop workbench
python src/operyn/desktop/shell.py

# Run integration test suites (isolated temp dirs & disposable worker/* repos)
python tests/integration/test_web_bridge_ui.py
python tests/integration/test_providers_vault_vm.py
python tests/integration/test_desktop_e2e_gui.py

# Run desktop shell headless lifecycle smoke test
python src/operyn/desktop/shell.py --smoke-test

# Probe live local CPU/RAM/disk/RTX 4050 headroom
python src/operyn/spikes/p009_capacity_probe.py
```

Local runtime state persists safely under `%LOCALAPPDATA%\OperynElite` (SQLite WAL `cce.db`, `jobs.db`, `settings.json`, `artifacts/`, and `sandbox_workspaces/`). Test runs always use isolated temporary directories and disposable `worker/*` Git branches.

## Modules (`src/operyn/`)

| Package | Phases | Status & Contents |
| --- | --- | --- |
| `src/operyn/engine/` | Autonomous Engine | Real evidence binding & `NOT_VERIFIED` gate (`evidence.py`), live CCE context injection & token telemetry (`context_engine.py`), model-assisted DAG planner & replanner (`planner_engine.py`), ownership-enforced worker tools (`tool_protocol.py`), isolated Git worktrees (`worktree.py`), concurrent wave runner + Finalizer repair loop (`parallel_runner.py`) |
| `src/operyn/app_service.py` | Corrective Integration | Typed local service facade connecting desktop UI to SQLite WAL, autonomous engine, planner, orchestrator, worker runner, finalizer, CCE, audit, OS vault, provider router, VM sandbox manager, team sim, and `.brain` governance reader |
| `src/operyn/desktop/` | `P013`–`P019` + UI `v4` | Authenticated loopback bridge (`web_bridge.py`) + exact approved UI (`ui_web/` with `DMMono-Regular.ttf`, 23 routes), native launcher (`shell.py`), `tkinter` fallback workbench (`app.py`, `theme.py`, `components.py`, `design_system.py`), streaming session, secret-safe explorer, settings & emergency stop (`Ctrl+Shift+Escape`), lifecycle supervisor |
| `src/operyn/spikes/` | `P008`–`P012` | Scoped sandbox spike, live CPU/RAM/disk/RTX 4050 probe, normalized tool-calling fixture adapters, loopback IPC streaming, pairing/NAT simulation |
| `src/operyn/identity/` & `storage/` | `P020`–`P026` + Live Vault | Real **Windows Credential Manager & DPAPI** vault (`win_vault.py`) + secret redaction; profiles & TTL sessions, workspace isolation, SQLite WAL migrations, deterministic permission center + one-shot approvals, hash-chained audit log (`FixtureVault` kept for tests) |
| `src/operyn/cce/` | `P027`–`P036` | Continuous Context Engine: canonical schemas, event-sourced history & SHA-256 checkpoints, artifact registry, decision ledger, secret-filtering indexer, AST symbol retrieval, token packer, compactor, correction store |
| `src/operyn/models/` | `P037`–`P045` + Live Routing | Real HTTP/SSE provider adapters (`providers.py`) & `MultiRoleModelRouter` (`router.py`) with billing-consent guard, privacy checks, caps & `LIVE`/`FIXTURE` modes; unified adapter contract, local VRAM registry, quota tracker, failover & token meter |
| `src/operyn/builder/` | `P046`–`P050` | Prompt-to-spec, scoped editor + Git checkpoints, controlled subprocess runner (blocks `rm`/`del`/`format`/`shutdown`/`curl`/`wget`), build-test-fix loop |
| `src/operyn/orchestrator/` | `P051`–`P060` | DAG wave planner, worker plan contracts, deterministic planner adapter, SQLite WAL leased job queue, scheduler, exclusive file/branch ownership (blocks `main`/`master`), progress board, replanning, bounded retry/reassignment |
| `src/operyn/engineering/` | `P061`–`P072` | Authorized HTTPS import, stack discovery, unified diff patcher, `worker/` branch guard, syntax/test runner, Finalizer conflict blocker & disjoint merge, zero-skip pipeline gate, protected-main guard |
| `src/operyn/runtime/` & `gpu/` | `P073`–`P087` + Honest VM | Live Baymax VM capability probe & `VirtualComputerManager` (`vm_backend.py`, explicitly labeled `PROCESS_SANDBOX_NOT_VM`), owner-reserve capacity calculator, takeover/snapshots, RTX 4050 compat probe w/ `CPU_ONLY` fallback, VRAM check & scheduler |
| `src/operyn/assistant/` & `browser_email/` | `P088`–`P103` | Local assistant tools & approval gate; browser/email modules are **fixture/simulation only** (no live accounts, CAPTCHA/MFA pause-for-human) |
| `src/operyn/durability/` | `P104`–`P110` | Idempotent leases, failure classification, offline resume, bounded retries/cancel, trace events, hash-verified backup/restore |
| `src/operyn/team/`, `mesh/`, `cluster/` | `P111`–`P139` | **Simulation only:** team creation, expiring invites, separate device opt-in consent, revocation, `MeshNetworkSim`, multi-node scheduler, hackathon simulation |

## Key Governance & Audit Docs

- **Autonomous Engine & Audit Reports:** [MASTER-DIRECTIVE-IMPLEMENTATION-REPORT.md](docs/audit/MASTER-DIRECTIVE-IMPLEMENTATION-REPORT.md) · [UI-V4-NATIVE-IMPLEMENTATION-REPORT.md](docs/audit/UI-V4-NATIVE-IMPLEMENTATION-REPORT.md) · [UI-REDESIGN-PURPLE-MONO-REPORT.md](docs/audit/UI-REDESIGN-PURPLE-MONO-REPORT.md) · [LIVE-INTEGRATION-AND-VM-REPORT.md](docs/audit/LIVE-INTEGRATION-AND-VM-REPORT.md) · [CORRECTIVE-INTEGRATION-AUDIT.md](docs/audit/CORRECTIVE-INTEGRATION-AUDIT.md) · [CORRECTIVE-INTEGRATION-REPORT.md](docs/audit/CORRECTIVE-INTEGRATION-REPORT.md) · [ADR-0010](.brain/.decisions/ADR-0010-CORRECTIVE-DESKTOP-INTEGRATION.md)
- **Governance:** [OPERYN-LOOP.md](.brain/OPERYN-LOOP.md) · [REVIEW-QUEUE.md](.brain/REVIEW-QUEUE.md) · [ADR-0008](.brain/.decisions/ADR-0008-PROVISIONAL-SOLO-DEV-GOVERNANCE.md) · [ADR-0009](.brain/.decisions/ADR-0009-P013-LIGHTWEIGHT-NATIVE-SHELL-BASELINE.md)
- **Product, Platform & Security:** [P001 Charter](docs/product/P001-PRODUCT-CHARTER.md) · [P002 Platform Decision Record](docs/platform/P002-PLATFORM-DECISION-RECORD.md) · [P002 Hardware Baseline](docs/platform/P002-HARDWARE-BASELINE.json) · [P003 Forge Audit](docs/product/P003-FORGE-AUDIT-REPORT.md) · [P004 Architecture](docs/architecture/P004-ARCHITECTURE-AND-TRUST-BOUNDARIES.md) · [P005 Workflow](docs/governance/P005-BRAIN-WORKFLOW-AND-OWNERSHIP.md) · [P006 Threat Model](docs/security/P006-THREAT-MODEL-AND-PRIVACY.md) · [P007 Release & Test Policy](docs/governance/P007-TEST-STRATEGY-AND-RELEASE-POLICY.md)

## Honest Boundaries & Measured Host Constraints

- **Measured host (Baymax):** Windows 11 Home Single Language (`Build 26300`), `Intel Core 5 210H` (12 logical cores), `16087.9 MiB` RAM (`~1.2–2.0 GiB` free during live probes), `475.42 GB` disk (`~9.0–9.3 GB` free in earlier probes; `25.82–25.9 GB` free in latest v4 probes), `NVIDIA GeForce RTX 4050 Laptop GPU` (`6141 MiB` VRAM, CC `8.9`, optional acceleration only with mandatory `CPU_ONLY` fallback).
- **Unavailable / not yet enabled:** No Hyper-V, Windows Sandbox, WSL2 distro, Docker, VirtualBox, QEMU, or local Ollama server installed on Baymax (`kernel_vm_capacity_now = 0`). Zero privileged OS changes have been made.
- **UI v4 screenshots:** `docs/audit/evidence/v4_01`–`v4_12` document all major v4 views, including fresh `v4_01_workspace_1440x900.png` and `v4_04_workspace_1024x680.png` captures verifying the pinned `Computers` inspector and breadcrumb truncation.
- **Note on secrets:** Only the environment variable *name* `GOOGLE_API_KEY` was detected; its value is never read, logged, or called silently.

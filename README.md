# Operyn Elite

**Desktop-first, Windows-first, local-first (cloud optional) personal assistant and multi-agent software-building workbench.**

- **Founder:** Aditya Kumar Sharma
- **Historical name:** Forge (audited in `P003` — source unavailable in authorized scope → `CLEAN_ROOM_BUILD`)
- **Repository:** https://github.com/adishxm/operyn
- **Governance mode:** `provisional_solo_dev` ([ADR-0008](.brain/.decisions/ADR-0008-PROVISIONAL-SOLO-DEV-GOVERNANCE.md)) — release gate strictly **`BLOCKED`** until all 156 phases pass final human review

## Honest Product Status (Post-Corrective Integration Pass)

Operyn Elite now launches a **real, integrated, offline-first native Windows desktop workbench** ([src/operyn/desktop/app.py](src/operyn/desktop/app.py)) wired to existing local modules via a typed SQLite WAL service layer ([src/operyn/app_service.py](src/operyn/app_service.py)).

> **Important distinction:** `.brain` phase counts below measure **implementation/evidence receipts**, NOT production readiness or live external activation. Real hosted LLM keys, OS DPAPI vault, live browser/email automation, kernel VM sandboxes, multi-device remote compute mesh, and signed installers remain unactivated until their security reviews (`P140`–`P156`) and owner consent are complete.

| Category | Verified Reality |
| --- | --- |
| **Real Integrated Desktop UI** | Native Windows desktop workbench (`v4` — exact `Operyn_Elite_Latest_Complete_UI_Source.zip` implementation) launched by `launch_operyn.bat` and `src/operyn/desktop/shell.py` via Edge/WebView2 `--app` mode + loopback authenticated bridge ([web_bridge.py](src/operyn/desktop/web_bridge.py)), with bundled `DMMono-Regular.ttf`, pure-black/graphite shell, golden `ELITE` wordmark, `crafted by adishxm.`, Waterfall/Console `Execution Trace`, glass-and-grain composer, Smooth/Reduced/Off motion, and 23 real routes backed by `OperynService` (stdlib `tkinter` fallback preserved in [app.py](src/operyn/desktop/app.py)). |
| **OS-Backed Secret Vault & Providers** | Real **Windows Credential Manager** + **DPAPI** fallback ([win_vault.py](src/operyn/identity/win_vault.py)) verified live on Baymax; zero plaintext keys in SQLite/settings/logs. Real HTTP/SSE adapters ([providers.py](src/operyn/models/providers.py)) & multi-role router ([router.py](src/operyn/models/router.py)) for OpenAI, Anthropic, Gemini, NVIDIA, Ollama & Custom OpenAI-compatible endpoints verified against an ephemeral loopback HTTP/SSE server (no live paid key tested without owner entry & consent). |
| **Virtual Computer Runtime** | Live read-only Baymax probe ([vm_backend.py](src/operyn/runtime/vm_backend.py)) reports **`kernel_vm_supported = False`, `kernel_vm_capacity_now = 0`** (Win 11 Home, no WSL2/Docker/VirtualBox/QEMU/Hyper-V, `~9 GB` free disk < `15 GB` reserve). Provides explicitly labeled `PROCESS_SANDBOX_NOT_VM` workspaces with quotas, egress policy, snapshots, takeover & sanitized console logs — never misrepresented as a kernel VM. |
| **Real End-to-End Local Workflow** | Verified via [tests/integration/test_desktop_e2e_gui.py](tests/integration/test_desktop_e2e_gui.py) (`3/3` PASS) driving real Tk widgets against an isolated disposable Git repo on a `worker/*` branch: empty state → prompt → plan → approve → SQLite WAL queue → baseline failing `unittest` → scoped `calc.py` edit → passing `unittest` (`rc=0`) → finalizer report & unified diff → `worker/*` commit → close & relaunch resume → intact hash-chained audit log. |
| **Unit / Fixture-Tested Modules** | `P001`–`P139` modules exist under `src/operyn/` with saved `.brain` evidence receipts. |
| **Fixture / Simulation-Only** | Model responses (`FIXTURE`), credential vault (`FixtureVault`), browser/email automation (`SIMULATION ONLY`), team/mesh multi-node compute (`SIMULATION ONLY`). |
| **Locked / Blocked for Release** | `P140`–`P156` remain strictly **`LOCKED`** (including hard non-deferrable batches `B6`/`B7`). |

## `.brain` Governance Status (`139 / 156` Local Evidence Receipts)

| Status | Count | Notes |
| --- | --- | --- |
| **`PASS`** *(local finalized; provisional ancestors tracked by `release-check`)* | **122** | `P001`–`P006` finalized (`P006` flagged for optional batch re-confirmation in `B1-GOVERNANCE`); `P008`–`P138` non-review phases finalized locally |
| **`TEST_PASS_REVIEW_PENDING`** | **17** | Batched for human review in [REVIEW-QUEUE.md](.brain/REVIEW-QUEUE.md): `P007`, `P026`, `P036`, `P045`, `P050`, `P060`, `P071`, `P072`, `P082`, `P087`, `P094`, `P103`, `P110`, `P117`, `P124`, `P134`, `P139` |
| **`LOCKED`** | **17** | `P140`–`P156` (includes hard non-deferrable release gates `P140`–`P147`, `P151`, `P152`, `P155`, `P156`) |

Run the governance controller to verify live state:

```bash
python .brain/brain.py validate
python .brain/brain.py status
python .brain/brain.py next
python .brain/brain.py review-queue
python .brain/brain.py release-check
```

## Quick Start

Double-click **`launch_operyn.bat`** (Windows) or run:

```bash
# Launch the full native Windows desktop workbench (no web service required)
python src/operyn/desktop/shell.py

# Run the real GUI end-to-end integration test suite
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
| `src/operyn/app_service.py` | Corrective Integration | Typed local service facade connecting desktop UI to SQLite WAL, planner, orchestrator, worker runner, finalizer, CCE, audit, resources, team sim, and `.brain` governance reader |
| `src/operyn/desktop/` | `P013`–`P019` + Corrective | Native `tkinter`/`ttk` 12-view workbench (`app.py`, `shell.py`), design tokens & router (`design_system.py`), streaming session, secret-safe explorer, settings & emergency stop (`Ctrl+Shift+Escape`), lifecycle supervisor |
| `src/operyn/spikes/` | `P008`–`P012` | Scoped sandbox spike, live CPU/RAM/disk/RTX 4050 probe, normalized tool-calling fixture adapters, loopback IPC streaming, pairing/NAT simulation |
| `src/operyn/identity/` & `storage/` | `P020`–`P026` | Profiles & TTL sessions, workspace isolation, SQLite WAL migrations, fixture-only vault & key rotation, deterministic permission center + one-shot approvals, hash-chained audit log |
| `src/operyn/cce/` | `P027`–`P036` | Continuous Context Engine: canonical schemas, event-sourced history & SHA-256 checkpoints, artifact registry, decision ledger, secret-filtering indexer, AST symbol retrieval, token packer, compactor, correction store |
| `src/operyn/models/` | `P037`–`P045` | Unified model adapter contract, hosted/Nemotron fixture (`vault://` refs only), local VRAM registry, quota tracker, selector, failover & token meter |
| `src/operyn/builder/` | `P046`–`P050` | Prompt-to-spec, scoped editor + Git checkpoints, controlled subprocess runner (blocks `rm`/`del`/`format`/`shutdown`/`curl`/`wget`), build-test-fix loop |
| `src/operyn/orchestrator/` | `P051`–`P060` | DAG wave planner, worker plan contracts, deterministic planner adapter, SQLite WAL leased job queue, scheduler, exclusive file/branch ownership (blocks `main`/`master`), progress board, replanning, bounded retry/reassignment |
| `src/operyn/engineering/` | `P061`–`P072` | Authorized HTTPS import, stack discovery, unified diff patcher, `worker/` branch guard, syntax/test runner, Finalizer conflict blocker & disjoint merge, zero-skip pipeline gate, protected-main guard |
| `src/operyn/runtime/` & `gpu/` | `P073`–`P087` | Live inventory, isolated workspaces (`kernel_vm_isolated: False`), owner-reserve capacity calculator, takeover/snapshots, RTX 4050 compat probe w/ `CPU_ONLY` fallback, VRAM check & scheduler |
| `src/operyn/assistant/` & `browser_email/` | `P088`–`P103` | Local assistant tools & approval gate; browser/email modules are **fixture/simulation only** (no live accounts, CAPTCHA/MFA pause-for-human) |
| `src/operyn/durability/` | `P104`–`P110` | Idempotent leases, failure classification, offline resume, bounded retries/cancel, trace events, hash-verified backup/restore |
| `src/operyn/team/`, `mesh/`, `cluster/` | `P111`–`P139` | **Simulation only:** team creation, expiring invites, separate device opt-in consent, revocation, `MeshNetworkSim`, multi-node scheduler, hackathon simulation |

## Key Governance & Audit Docs

- **Live Integration & VM Pass:** [LIVE-INTEGRATION-AND-VM-REPORT.md](docs/audit/LIVE-INTEGRATION-AND-VM-REPORT.md) · [CORRECTIVE-INTEGRATION-AUDIT.md](docs/audit/CORRECTIVE-INTEGRATION-AUDIT.md) · [CORRECTIVE-INTEGRATION-REPORT.md](docs/audit/CORRECTIVE-INTEGRATION-REPORT.md) · [ADR-0010](.brain/.decisions/ADR-0010-CORRECTIVE-DESKTOP-INTEGRATION.md)
- **Governance:** [OPERYN-LOOP.md](.brain/OPERYN-LOOP.md) · [REVIEW-QUEUE.md](.brain/REVIEW-QUEUE.md) · [ADR-0008](.brain/.decisions/ADR-0008-PROVISIONAL-SOLO-DEV-GOVERNANCE.md) · [ADR-0009](.brain/.decisions/ADR-0009-P013-LIGHTWEIGHT-NATIVE-SHELL-BASELINE.md)
- **Product, Platform & Security:** [P001 Charter](docs/product/P001-PRODUCT-CHARTER.md) · [P002 Platform Decision Record](docs/platform/P002-PLATFORM-DECISION-RECORD.md) · [P002 Hardware Baseline](docs/platform/P002-HARDWARE-BASELINE.json) · [P003 Forge Audit](docs/product/P003-FORGE-AUDIT-REPORT.md) · [P004 Architecture](docs/architecture/P004-ARCHITECTURE-AND-TRUST-BOUNDARIES.md) · [P005 Workflow](docs/governance/P005-BRAIN-WORKFLOW-AND-OWNERSHIP.md) · [P006 Threat Model](docs/security/P006-THREAT-MODEL-AND-PRIVACY.md) · [P007 Release & Test Policy](docs/governance/P007-TEST-STRATEGY-AND-RELEASE-POLICY.md)

## Honest Boundaries & Measured Host Constraints

- **Measured host (Baymax):** Windows 11 Home Single Language (`10.0.26300`, Build `26300`), `Intel Core 5 210H` (12 logical cores), `16087.9 MiB` RAM (`~1.2–1.3 GiB` free, `91–92%` load during live probe), `475.42 GB` disk (`~9.1–9.2 GB` free during live probe, earlier `P009` snapshot `32.19 GiB` free), `NVIDIA GeForce RTX 4050 Laptop GPU` (`6141 MiB` VRAM, CC `8.9`, optional acceleration only with mandatory `CPU_ONLY` fallback). No Hyper-V / Windows Sandbox / WSL2 / Docker installed.
- **Fixture / simulation scope:** Browser/email automation and remote multi-device mesh remain simulation-only. Real **Windows Credential Manager / DPAPI** vault is now live-verified, and real HTTP/SSE provider adapters are implemented and loopback-tested (awaiting owner-entered key + billing confirmation in Settings for any live paid call). Kernel VM isolation remains **unavailable (`capacity=0`)** on Baymax until disk/RAM headroom increases and an owner-approved hypervisor (WSL2/VirtualBox/QEMU) is installed.

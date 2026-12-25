<p align="center">
  <img src="docs/assets/operyn-wordmark.svg" alt="operyn. ELITE" width="380" />
</p>

<p align="center">
  <strong>Local-first multi-agent software workbench and persistent context engine for Windows.</strong><br/>
  <sub>crafted by <a href="https://github.com/adishxm"><strong>adishxm.</strong></a> · Aditya Kumar Sharma</sub>
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> ·
  <a href="#how-operyn-works-under-the-hood">Architecture</a> ·
  <a href="#verified-results">Results</a> ·
  <a href="docs/audit/MASTER-DIRECTIVE-IMPLEMENTATION-REPORT.md">Audit Report</a> ·
  <a href=".brain/REVIEW-QUEUE.md">Review Queue</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/platform-Windows%2011-09090b?style=flat-square&logo=windows&logoColor=f5f4f6" alt="Windows 11" />
  <img src="https://img.shields.io/badge/python-3.10%2B-09090b?style=flat-square&logo=python&logoColor=d5b775" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/execution-parallel%20worktrees-a78bfa?style=flat-square" alt="Parallel Worktrees" />
  <img src="https://img.shields.io/badge/release%20gate-BLOCKED%20(P140--P156)-c9272f?style=flat-square" alt="Release Gate Blocked" />
</p>

<p align="center">
  <strong>2,162.87 ms verified parallel worker overlap · 36.7% measured CCE token savings · 15/15 integration tests passing.</strong><br/>
  <sub>Measured on an unseen multi-file project over local loopback HTTP tool-calling mock server · <a href="docs/audit/evidence/autonomous_engine_acceptance.json">Inspect raw receipt →</a></sub>
</p>

---

Operyn Elite is a **desktop-first, Windows-first, local-first** (cloud optional) autonomous software-building workbench built in Python with zero heavy Electron or cloud lock-in.

Most AI coding tools either forget your project across sessions or take turns inside one shared folder. Operyn Elite fixes that with a **Continuous Context Engine (CCE)**, a **model-assisted DAG Master Planner**, **truly concurrent workers running in isolated Git worktrees**, and a **cryptographically bound Finalizer with automated repair**.

| | |
|---|---|
| 🧠 **Continuous Context Engine** | SQLite WAL event store, incremental AST/symbol index, compaction with verbatim critical facts, explicit user correction overrides, inline secret filtering, and real measured token savings. |
| 🗺️ **Master Planner** | Model-assisted DAG decomposition with exclusive per-wave file ownership, command/path security checks, `.brain`-compatible plan export, and dynamic replanning when requirements shift. |
| ⚡ **Parallel Workers** | Runs independent tasks simultaneously in isolated `git worktree` branches (`worker/*`) — the **56-bhog biryani** model instead of taking turns — with leases, retries, and crash recovery. |
| 🛡️ **Finalizer & Repair Loop** | Merges worker commits into an isolated integration worktree, runs the real test suite, attributes failures to the responsible source module, dispatches bounded repair workers, and rejects missing/stale evidence (`NOT_VERIFIED`). |
| 🔐 **OS Vault & Multi-Provider** | Native **Windows Credential Manager** + **DPAPI** fallback (zero plaintext keys in SQLite/logs/Git). Supports OpenAI, Anthropic, Gemini, NVIDIA NIM, Ollama, and custom OpenAI-compatible endpoints with tool calls, failover, budgets, and circuit breakers. |
| 🖥️ **Approved Native UI v4** | Pure-black/graphite shell, `DMMono-Regular.ttf`, golden `ELITE` agent accents, white human identities, glass-and-grain composer, Waterfall/Console `Execution Trace`, and 23 live routes via a CSP-hardened loopback bridge (`tkinter` fallback preserved). |

<p align="center">
  <img src="docs/audit/evidence/v4_01_workspace_1440x900.png" alt="Operyn Elite Desktop Workbench UI v4" width="100%" />
</p>

---

## Use Operyn Elite

<table>
<tr>
<td width="50%" valign="top">

<h3>🖥️ Launch the Desktop App</h3>

Double-click **`launch_operyn.bat`** on Windows or run the native launcher directly. Opens in Edge/WebView2 `--app` window mode with zero separate web server setup and a `tkinter` fallback.

**[→ Quickstart](#quickstart)**

</td>
<td width="50%" valign="top">

<h3>⚡ Run Autonomous Builds</h3>

Give Operyn a project goal and let `OperynService` retrieve scoped CCE context, plan a parallel DAG, execute concurrent isolated worktrees, run real tests, repair failures, and deliver on a `worker/*` branch.

**[→ Architecture](#how-operyn-works-under-the-hood)**

</td>
</tr>
<tr>
<td colspan="2" valign="top">

<h3>🧪 Verify Everything Locally</h3>

Zero paid API keys required to verify the vault, HTTP/SSE adapters, parallel worktree runner, Finalizer repair loop, GUI, and `.brain` governance gates.

```powershell
python tests/integration/test_real_autonomous_engine.py
python tests/integration/test_desktop_e2e_gui.py
python tests/integration/test_web_bridge_ui.py
python tests/integration/test_providers_vault_vm.py
```

**[→ See Measured Results](#verified-results)**

</td>
</tr>
</table>

---

## Quickstart

### 1. Launch on Windows

```powershell
# Recommended: double-click launch_operyn.bat, or run:
python src/operyn/desktop/shell.py

# Headless desktop lifecycle smoke test
python src/operyn/desktop/shell.py --smoke-test

# Read-only Baymax CPU/RAM/disk/RTX 4050 capacity probe
python src/operyn/spikes/p009_capacity_probe.py
```

Local state persists under `%LOCALAPPDATA%\OperynElite` (`cce.db`, `jobs.db`, `settings.json`, `artifacts/`, `worktrees/`, and `sandbox_workspaces/`). All tests execute inside isolated temporary directories and disposable `worker/*` branches.

### 2. Inspect `.brain` Governance State

```powershell
python .brain/brain.py validate
python .brain/brain.py status
python .brain/brain.py next           # -> ALL_IMPLEMENTED_OR_AWAITING_BATCH_REVIEW
python .brain/brain.py review-queue
python .brain/brain.py release-check  # -> EXIT 2 (RELEASE_BLOCKED: 150 phase(s) not final PASS)
```

---

## Verified Results

All numbers below are measured directly from executable test runs in this repository — **no fabricated benchmarks, no fake `exit_code=0`, no synthetic passes**.

### Integration Test Suites

| Suite | Result | What It Proves |
| --- | --- | --- |
| [`test_real_autonomous_engine.py`](tests/integration/test_real_autonomous_engine.py) | **`5/5 OK`** (`34.7s`) | `NOT_VERIFIED` enforcement, stale/skipped evidence rejection, path-traversal/ownership security, CCE savings & corrections, unseen-project parallel HTTP build + failover + repair, crash recovery & circuit breaker |
| [`test_desktop_e2e_gui.py`](tests/integration/test_desktop_e2e_gui.py) | **`3/3 OK`** (`33.0s`) | Full interactive Tk workbench vertical slice, isolated worktree Finalizer commit, close/relaunch resume, failure/retry/cancel/emergency stop |
| [`test_web_bridge_ui.py`](tests/integration/test_web_bridge_ui.py) | **`2/2 OK`** (`20.4s`) | Session-token auth, strict CSP, `DMMono-Regular.ttf`, all 23 UI v4 routes, zero secret leakage, motion persistence, full disposable E2E |
| [`test_providers_vault_vm.py`](tests/integration/test_providers_vault_vm.py) | **`5/5 OK`** (`15.1s`) | Live Windows Credential Manager + DPAPI round-trips, real loopback HTTP/SSE + error taxonomy, privacy guard, honest Baymax VM probe & sandbox lifecycle |
| Phase regressions (`P002`, `P013`, `P014`, `P050`, `P060`, `P071`, `P072`) | **All OK** | Hardware baseline, desktop shell, design tokens, single-agent & parallel gates |

### Unseen-Project Acceptance Run (`inventory_tracker`)

Recorded in [`docs/audit/evidence/autonomous_engine_acceptance.json`](docs/audit/evidence/autonomous_engine_acceptance.json) against an unfamiliar multi-file repo over real loopback HTTP `/v1/chat/completions` with OpenAI `tool_calls` (deterministic local mock server; no paid key used):

| Metric | Measured Result |
| --- | --- |
| **Parallel Wave 1 Overlap (`T1` `ledger.py` ∥ `T2` `formatter.py`)** | **`2,162.87 ms`** (`overlap_verified: true`) |
| **Provider Failover** | Primary `HTTP 500` → compatible authorized fallback (`true`) |
| **Automated Finalizer Repair** | Caught deliberate `total() -> 0` bug in `T3` → attributed to `T1` (`ledger.py`) → repaired in **`1` round** |
| **Final Integration Gate** | **`PASS`** (`exit_code=0`, `skipped_count=0`, `worker/*` commit, protected `main` enforced) |
| **Measured CCE Token Savings** | **`6,631`** scoped vs **`10,028`** full baseline (**`3,680` saved · `36.7%`** across 5 calls) |
| **Hash-Chained Audit Log** | `intact: true` |

---

## How Operyn works under the hood

```text
User Prompt (Approved UI v4 · launch_operyn.bat)
                     ↓
      OperynService (SQLite WAL + Audit Chain)
                     │
                     ├── CCE (context_engine.py)       Scoped symbol/dep retrieval, compaction,
                     │                                 user corrections, secret filtering, telemetry
                     ├── Master Planner                Model-assisted DAG, exclusive ownership,
                     │   (planner_engine.py)           security validation, .brain export, replan
                     ├── Parallel Workers              ThreadPoolExecutor + isolated git worktrees
                     │   (parallel_runner.py)          (worker/*), scoped tools, retries, heartbeats
                     ├── Finalizer & Repair            Isolated integration worktree, real test suite,
                     │   (evidence.py + worktree.py)   traceback->module repair, hash-bound PASS/NOT_VERIFIED
                     └── OS Vault & Router             Windows CredMan/DPAPI, tool-calls, failover,
                         (win_vault.py + router.py)    RPM/USD caps, circuit breakers, honest FIXTURE mode
```

**Not another chat wrapper.** Every agent call receives bounded, provenance-tagged context from the Continuous Context Engine instead of blindly resending the whole repository. Independent tasks run simultaneously inside separate `git worktree` checkouts with exclusive file ownership — zero stepping on each other's edits, zero accidental commits to `main`.

**Honest verification.** If no executable test command ran, Operyn records **`NOT_VERIFIED` (`exit_code=None`)** and blocks promotion — it never fabricates `exit_code=0` or placeholder `operyn_note.md` edits. Every `PASS` is bound to `project_id`, `plan_id`, `plan_revision`, `source_tree_hash`, `commit_sha`, `command_argv`, and `skipped_count == 0`.

---

## Feature Status & Honest Boundaries

> **Release status:** **`BLOCKED`** — `.brain` counts (`122` local `PASS` / `17` `TEST_PASS_REVIEW_PENDING` / `17` `LOCKED` `P140`–`P156`) measure local evidence receipts, **not** production readiness.

| Area | Status | Notes / Prerequisites |
| --- | --- | --- |
| Honest Evidence & `NOT_VERIFIED` Gate | **VERIFIED** | Rejects missing, stale, mismatched, and skipped evidence (`evidence.py`) |
| Live CCE Injection & Token Telemetry | **VERIFIED** | Wired into `chat`, `planner`, and `worker` (`context_engine.py`) |
| DAG Master Planner, Parallel Worktrees & Finalizer Repair | **VERIFIED** *(mock HTTP)* | Live paid API acceptance awaits owner-entered key + cost cap in Settings |
| OS Secret Vault & HTTP/SSE/Tool-Call Adapters | **PARTIAL** | CredMan/DPAPI live-verified; HTTP/SSE loopback-verified; live paid key & Ollama pending |
| Virtual Computers & Adaptive Compute | **BLOCKED** *(host limits)* | Baymax (`Win 11 Home`, `16 GB` RAM, `RTX 4050 6 GB`, no WSL2/Hyper-V/Docker/VirtualBox/QEMU) reports **`kernel_vm_capacity_now = 0`**. Labeled `PROCESS_SANDBOX_NOT_VM` only |
| Personal Assistant, Browser, Email & Automations | **PARTIAL / SIM ONLY** | Local CCE & tools exist; live browser/OAuth/SMTP & scheduler not enabled |
| Team Compute Mesh & Hackathon Radar | **SIMULATION ONLY** | Local sim modules exist; real ≥2-device encrypted pairing pilot pending |
| Approved Desktop UI v4 | **VERIFIED** | Preserved across `v4_01`–`v4_12`; `/api/plan/replan`, `/api/autonomous/run`, `/api/cce/telemetry` exposed on bridge |
| Hard Security & Release Gates (`P140`–`P156`) | **LOCKED** | Requires genuine independent human `REVIEW.json` approvals for batches `B1`–`B5` (17 pending phases) + real security/signing/go-no-go gates |

---

## Repository Map

| Path | Role |
| --- | --- |
| `src/operyn/engine/` | Real autonomous engine: `evidence.py`, `context_engine.py`, `planner_engine.py`, `tool_protocol.py`, `worktree.py`, `parallel_runner.py` |
| `src/operyn/app_service.py` | Typed SQLite WAL facade connecting UI, CCE, planner, parallel workers, Finalizer, vault, routing, VM sandbox, and `.brain` |
| `src/operyn/desktop/` | Native launcher (`shell.py`), CSP-hardened loopback bridge (`web_bridge.py`), approved UI v4 (`ui_web/`), `tkinter` fallback (`app.py`) |
| `src/operyn/identity/` · `models/` | Windows CredMan/DPAPI vault (`win_vault.py`), secret redaction, multi-provider HTTP/SSE/tool-call adapters (`providers.py`), circuit-breaking router (`router.py`) |
| `src/operyn/runtime/` · `gpu/` | Honest Baymax capability probe & `PROCESS_SANDBOX_NOT_VM` manager (`vm_backend.py`), RTX 4050 compat probe (`CPU_ONLY` fallback) |
| `src/operyn/cce/` · `orchestrator/` · `engineering/` · `builder/` · `durability/` | Core domain primitives reused by the engine |
| `src/operyn/team/` · `mesh/` · `cluster/` · `assistant/` · `browser_email/` | Local & simulation-only modules pending live consent/pairing |
| `.brain/` | Governance (`ADR-0008`), controller (`brain.py`), requirements, review queue (`REVIEW-QUEUE.md`), phase reports |

---

## Links

- 📘 [Master Directive Report & Full Gap Matrix](docs/audit/MASTER-DIRECTIVE-IMPLEMENTATION-REPORT.md)
- 🎨 [UI v4 Native Implementation Report](docs/audit/UI-V4-NATIVE-IMPLEMENTATION-REPORT.md)
- 🔐 [OS Vault, Providers & Honest VM Report](docs/audit/LIVE-INTEGRATION-AND-VM-REPORT.md)
- 🧪 [Acceptance Evidence JSON (Unseen Project)](docs/audit/evidence/autonomous_engine_acceptance.json)
- 🏛️ [Governance Review Queue (`B1`–`B5` / `P140`–`P156`)](.brain/REVIEW-QUEUE.md) · [ADR-0008](.brain/.decisions/ADR-0008-PROVISIONAL-SOLO-DEV-GOVERNANCE.md) · [ADR-0010](.brain/.decisions/ADR-0010-CORRECTIVE-DESKTOP-INTEGRATION.md)
- 🛡️ [Threat Model (`P006`)](docs/security/P006-THREAT-MODEL-AND-PRIVACY.md) · [Platform Baseline (`P002`)](docs/platform/P002-PLATFORM-DECISION-RECORD.md) · [Requirements](.brain/REQUIREMENTS.md)

---

<p align="center">
  <strong>Stop taking turns. Build in parallel.</strong><br/>
  <sub><a href="https://github.com/adishxm/operyn">github.com/adishxm/operyn</a></sub>
</p>

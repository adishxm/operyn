# Corrective Desktop Integration Report

- **Date:** 2026-12-25
- **Founder / Owner:** Aditya Kumar Sharma
- **Base commit:** `60b983204f221e86fcaa4146758c727468b68611` (`main`)
- **Decision record:** [.brain/.decisions/ADR-0010-CORRECTIVE-DESKTOP-INTEGRATION.md](../../.brain/.decisions/ADR-0010-CORRECTIVE-DESKTOP-INTEGRATION.md)
- **Audit matrix:** [docs/audit/CORRECTIVE-INTEGRATION-AUDIT.md](CORRECTIVE-INTEGRATION-AUDIT.md)

## 1. Root Cause Resolved

Launching `launch_operyn.bat` previously opened `src/operyn/desktop/shell.py`'s `run_interactive()`, which displayed a `960x640` Tkinter placeholder window containing only two static labels and a close handler. None of the existing `src/operyn/*` modules were integrated into the interactive app.

## 2. What Was Implemented

1. **`src/operyn/app_service.py` (`OperynService`)** — Typed local-first service facade wiring existing modules without duplicating them:
   - `operyn.cce`: `EventSourcedStore` (SQLite WAL), `ArtifactRegistry`, `DecisionLedger`, `IncrementalIndexer`, `retrieve_related`, `compact_history`, `pack_context`, `estimate_tokens`.
   - `operyn.models`: `SimulatedAdapter` (`FIXTURE`), `ModelRequest`, `TokenMeter`, `QuotaTracker` (hosted providers honestly marked `DISCONNECTED — vault:// refs only`).
   - `operyn.builder`: `draft_spec`, `ScopedRepoEditor`, `run_controlled_command` (blocks `rm`, `del`, `format`, `shutdown`, `curl`, `wget`).
   - `operyn.orchestrator`: `LocalDeterministicPlanner`, `run_planner`, `topological_waves`, `build_worker_plan`, `DurableJobQueue` (SQLite WAL), `OwnershipRegistry`, `ProgressBoard`, `reassign_failed_task`.
   - `operyn.engineering`: `create_worker_branch`, `make_unified_diff`, `detect_merge_conflicts`, `integrate_disjoint`, `evaluate_pipeline_gate`, `authorize_main_merge`.
   - `operyn.runtime` & `operyn.gpu`: `get_live_inventory`, `compute_max_workspaces`, `check_gpu_compatibility`, `fits_vram`.
   - `operyn.identity`: `PermissionCenter`, `AuditLog` (hash-chained, persisted & verified across restarts), `FixtureVault` (`vault://` refs only, never exposes plaintext secrets).
   - `operyn.durability.core`: `IdempotentLeaseManager`, `classify_failure`, `resume_from_offline`, `bounded_retry_policy`, `make_trace_event`, `backup_and_verify_restore`.
   - `operyn.team` / `mesh` / `cluster`: `TeamManager`, `MeshNetworkSim`, `choose_route`, `DistributedScheduler` (all visibly labeled `SIMULATION ONLY — NO REMOTE COMPUTE CONNECTED`).
   - `operyn.desktop`: `WorkbenchSession`, `ProjectExplorer`, `AppSettings`, `LocalServiceSupervisor`.
   - Live `.brain` governance reader reading `GOVERNANCE-MODE.json`, `REVIEW-QUEUE.json`, and `FINALIZED.json` receipts directly (reports `122` local finalized / `17` `TEST_PASS_REVIEW_PENDING` / `17` `LOCKED` / `release_allowed: false`).
   - Safe runtime data path: `%LOCALAPPDATA%\OperynElite` (overrideable via `data_dir` for isolated tests).
2. **`src/operyn/desktop/app.py` (`OperynWorkbenchApp`)** — Lightweight, dark-themed, high-DPI-aware native Windows `tkinter`/`ttk` workbench using `design_system.TOKENS` with 12 real interactive views:
   - Chat & Tasks, Master Planner, Orchestrator & Queue, Workers & Build Output, Finalizer & Safe Commit, Context / CCE, Explorer & Diff, Live Baymax Resources, Approvals & Audit, Team / Mesh (`SIMULATION ONLY`), `.brain` Governance, Settings & Help.
   - Keyboard shortcuts (`Ctrl+1..9`, `Ctrl+Enter`, `Ctrl+Shift+Escape` Emergency Stop), min size `1024x680`, background-threaded live hardware probe, and clean close handler.
3. **`src/operyn/desktop/shell.py`** — Updated `run_interactive()` to launch `OperynWorkbenchApp` directly while preserving `DesktopAppState`, `run_smoke_test()`, and `--smoke-test` for backwards compatibility with `P013` and `P019`.
4. **`launch_operyn.bat`** — Unchanged exact owner entry point; verified to launch the full integrated workbench cleanly without debug flags.

## 3. Verification Results

### A. Real GUI End-to-End Tests (`tests/integration/test_desktop_e2e_gui.py`)
Command: `python tests/integration/test_desktop_e2e_gui.py` → **`Ran 3 tests in 6.399s — OK`**
- `test_01_full_vertical_slice_and_relaunch_resume`:
  - Verifies empty-state guidance, creates an isolated disposable Git repo on a `worker/demo-fix-*` branch, confirms baseline `calc.py` **fails** real `unittest`.
  - Rejects empty prompt, submits real prompt via `prompt_entry` + `btn_send.invoke()`, creates DAG plan (`3` tasks / `3` waves), approves plan via real button, executes all tasks (`T1` baseline fail, `T2` scoped edit + diff, `T3` passing real `unittest` `rc=0`), confirms duplicate-execution guard (`ALL_DONE`), runs Finalizer (`PASS`) + unified diff + safe `worker/*` commit.
  - Verifies `.env` is excluded & blocked by `ProjectExplorer`, CCE search returns AST symbol `calc.py`, backup/restore digest verifies, and hash-chained audit trail verifies intact.
  - Destroys the entire Tk app & service, relaunches against the same isolated `data_dir`, and confirms active project, plan, `DONE` task states, chat transcript, artifacts, and intact audit chain all resume cleanly.
- `test_02_failure_retry_cancel_emergency_stop_and_disconnected_model`:
  - Verifies `DISCONNECTED` hosted model refusal (zero external calls), plan rejection, failure injection (`model_timeout`), retry + worker reassignment, run cancellation, emergency stop halt & reset, blocked `rm -rf /` runner command, and protected `main` refusal.
- `test_03_team_sim_governance_resize_and_settings`:
  - Verifies `SIMULATION ONLY` team creation/invite/consent/revocation, live `.brain` governance counts (`156` total, `17` pending, `17` locked, `release_allowed: False`), settings save without exposing vault secrets, and window resize (`1024x680` and `1440x900`).

### B. Exact Owner Launcher & Rendered Screenshots (`docs/audit/evidence/`)
Verified via `cmd.exe /c launch_operyn.bat` (exact owner launcher), captured with Windows `PrintWindow(PW_RENDERFULLCONTENT)` and `PIL.ImageGrab`, and visually inspected:
- `09_exact_bat_launch.png` (`1280x816`) — exact `launch_operyn.bat` startup window (empty state, crisp unclipped sidebar & `LOCAL GOVERNANCE` footer).
- `01_chat_tasks.png` — prompt submitted to local `FIXTURE` model.
- `02_planner.png` — 3-wave DAG plan awaiting approval with acceptance criteria.
- `03_orchestrator_done.png` — 3/3 tasks `DONE`, 100% progress bar, recovery controls.
- `04_workers_logs.png` — real subprocess `unittest` output (`Ran 3 tests in 0.001s — OK`) with SHA-256 log hash.
- `05_finalizer_diff.png` — `Gate: READY TO FINALIZE / PASS`, protected-main notice, real unified diff (`return a - b` → `return a + b`).
- `06_resources_live.png` — live Baymax hardware telemetry (`16087.9 MiB` RAM / `1250.0 MiB` free, `9.14 GB` free disk, RTX 4050 `5655/6141 MiB` free VRAM, `43 C`, `max sandboxes = 0` owner-reserve warning).
- `07_team_mesh_sim.png` — `SIMULATION ONLY — NO REMOTE COMPUTE CONNECTED` banner, 5 simulated cluster nodes, team & separate device consent state.
- `08_governance.png` — live `.brain` counts (`122` local finalized, `17` `TEST_PASS_REVIEW_PENDING`, `17` `LOCKED`, `Release Allowed: False`) and batch table.

### C. Regression Tests
| Test | Result | Notes |
| --- | --- | --- |
| `tests/phases/P002/test_p002_platform.py` | **PASS** | Platform docs & links intact |
| `tests/phases/P013/test_p013_desktop_shell.py` | **PASS** | `DesktopAppState` & `--smoke-test` preserved |
| `tests/phases/P014/test_p014_design_system.py` | **PASS** | `TOKENS` & `WorkspaceRouter` preserved |
| `tests/phases/P019/test_p019_baseline_smoke.py` | **PASS** | Baseline smoke contract preserved |
| `tests/phases/P050/test_p050.py` | **PASS** | Builder vertical slice preserved |
| `tests/governance/test_provisional_mode.py` | **2/3 PASS, 1 expected historical assertion** | Fixture tests (`provisional` & `strict`) PASS. `test_live_repo_validate_and_p007_provisional_state` asserts `P008 READY` from the pre-`P008` snapshot; `P008`–`P138` are now completed locally (`P140`–`P156` remain strictly `LOCKED`). |
| `python .brain/brain.py release-check` | **BLOCKED (exit 2)** | Expected — release remains blocked pending human reviews |

## 4. Remaining Gaps & Next Controlled Steps

The local desktop prototype is now genuinely usable for offline disposable-workspace workflows. The following real-world capabilities remain intentionally **unactivated** until independent reviews (`B1`–`B7`) and owner consent are complete:
1. **OS DPAPI / Windows Credential Manager vault** (currently `FixtureVault` only).
2. **Real hosted / local LLM adapters** (currently `FIXTURE` deterministic or `DISCONNECTED`).
3. **Kernel-grade VM / sandbox isolation** (Baymax runs Windows 11 Home without Hyper-V/WSL2/Docker and currently shows `~9.1 GB` free disk and `~1.25 GiB` free RAM).
4. **Live browser / email automation with OAuth** (currently simulation-only; CAPTCHA/MFA pause-for-human enforced).
5. **Real cross-device LAN/overlay mesh compute** (currently `MeshNetworkSim` only).
6. **Signed Windows installer & auto-update** (`P152`, `LOCKED`).
7. **Human review batches `B1`–`B7`** (`P006` optional re-confirmation, `17` `TEST_PASS_REVIEW_PENDING` phases, `17` `LOCKED` `P140`–`P156` gates).
8. **Note on `.brain/.report/P006/20261223T182456129808Z/REVIEW.json`:** Pre-existing untracked file left untouched per scope rules.

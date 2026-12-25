# Corrective Integration Audit — Real Entry Point vs Phase Claims

- **Audit date:** 2026-12-25
- **Base commit:** `60b983204f221e86fcaa4146758c727468b68611`
- **Reason:** Owner launched `launch_operyn.bat` and saw only two static labels in `src/operyn/desktop/shell.py` (`run_interactive()`).
- **Root cause:** Stages 3–18 built isolated Python modules and unit tests without integrating them into the interactive desktop application entry point. Previous `P019` and `P050` tests exercised standalone classes / headless smoke state rather than real interactive UI workflows.

## Honest Status Classification Key

- **`REAL_INTEGRATED`** — Wired into the live interactive `launch_operyn.bat` desktop workbench and exercised through real UI controls & persisted SQLite/WAL state.
- **`STANDALONE_TESTED`** — Module exists with passing unit tests, not yet wired into interactive runtime (upgraded to `REAL_INTEGRATED` by this corrective pass where applicable).
- **`SIMULATION_ONLY`** — Uses deterministic fixture/simulated adapter; visibly labeled in the UI; zero real external credentials/network/hardware claims.
- **`UNIMPLEMENTED_REAL_WORLD`** — Requires real OS DPAPI, live model API keys, kernel VM/AppContainer, real browser/email OAuth, multi-device network, or signed Windows installer.
- **`BLOCKED_FOR_REVIEW`** — Requires genuine independent human review (`P140`–`P156` hard gates strictly locked; `B1`–`B5` batches pending).

## Functional Traceability Matrix (Pre-Fix → Post-Corrective Target)

| Stage / Phases | Subsystem | Pre-Fix Status | Post-Fix Target | Notes / Remaining Gap |
| --- | --- | --- | --- | --- |
| `P001`–`P007` | Governance, charter, measured Baymax baseline, clean-room Forge, ADRs, threat model, release policy | `PASS` (`P007` `TEST_PASS_REVIEW_PENDING`) | Unchanged (`P006`/`P007` in `B1` review) | Live `.brain` state now displayed inside desktop app Status/Governance view |
| `P008`–`P012` | Spikes (sandbox, live probe, tool calls, IPC, pairing) | `STANDALONE_TESTED` (`P010`/`P012` `SIMULATION_ONLY`) | `P008`/`P009` `REAL_INTEGRATED`; `P010`/`P012` `SIMULATION_ONLY` | Live Baymax probe wired to Resource Monitor; non-VM sandbox caveat explicit |
| `P013`–`P019` | Desktop shell, design system, workbench, explorer, settings, lifecycle, smoke | **GAP:** `shell.py` only had 2 static labels | **`REAL_INTEGRATED`** | Full responsive multi-view desktop app launched by `launch_operyn.bat`; real GUI E2E + screenshots required |
| `P020`–`P026` | Identity, isolation, SQLite WAL DB, vault, permissions, audit | `STANDALONE_TESTED` (`P023` `SIMULATION_ONLY`, `P026` `BLOCKED_FOR_REVIEW`) | **`REAL_INTEGRATED`** (`P023` upgraded via OS `win_vault.py`) | Real **Windows Credential Manager** + **DPAPI** fallback live-verified on Baymax; `P026` human review still pending |
| `P027`–`P036` | Continuous Context Engine (history, checkpoints, registry, decisions, indexer, retrieval, packer, compactor, corrections) | `STANDALONE_TESTED` (`P036` `BLOCKED_FOR_REVIEW`) | **`REAL_INTEGRATED`** | Persisted in `%LOCALAPPDATA%\OperynElite\cce.db` (WAL) with restart/resume |
| `P037`–`P045` | Model runtime (adapters, hosted, local, quota, selector, failover, meter) | `SIMULATION_ONLY` (`P045` `BLOCKED_FOR_REVIEW`) | **`REAL_INTEGRATED`** (`providers.py` + `router.py` + `FIXTURE` retained) | Real HTTP/SSE adapters verified on loopback; live paid provider test awaits owner key + billing confirmation |
| `P046`–`P050` | Vertical slice builder (requirements, editor, runner, build-test-fix loop) | **GAP:** `P050` used prewritten code & standalone classes | **`REAL_INTEGRATED`** | Full interactive UI workflow on disposable git workspace with real subprocess tests & artifacts |
| `P051`–`P060` | Master Planner & Orchestrator (DAG waves, worker plans, SQLite queue, ownership, board, replan, recovery) | `STANDALONE_TESTED` (`P060` `BLOCKED_FOR_REVIEW`) | **`REAL_INTEGRATED`** | Interactive plan approval, queue, pause/cancel/retry, worker ownership & progress views |
| `P061`–`P072` | Engineering tools & Finalizer (diffs, branches, test automation, conflict detection, pipeline gate, protected main) | `STANDALONE_TESTED` (`P071`–`P072` `BLOCKED_FOR_REVIEW`) | **`REAL_INTEGRATED`** | Real diff viewer, real test runner, conflict check, evidence bundle, safe branch commit (never `main`) |
| `P073`–`P082` | Local virtual computer runtime (quotas, capacity, takeover, snapshots) | `STANDALONE_TESTED` (`P075` non-VM, `P082` `BLOCKED_FOR_REVIEW`) | **`REAL_INTEGRATED`** Virtual Computers panel (`vm_backend.py`) | Honest probe reports `kernel_vm_supported=False`, `capacity=0` on Baymax; `PROCESS_SANDBOX_NOT_VM` only until hypervisor + headroom exist |
| `P083`–`P087` | Optional GPU capability (live RTX 4050 probe, VRAM budget, CPU fallback) | `STANDALONE_TESTED` (`P087` `BLOCKED_FOR_REVIEW`) | **`REAL_INTEGRATED`** in Resource Monitor | Live `nvidia-smi` probe with explicit `CPU_ONLY` fallback |
| `P088`–`P094` | Personal assistant (profiles, executor, research, docs, scheduler, preferences) | `STANDALONE_TESTED` (`P094` `BLOCKED_FOR_REVIEW`) | Integrated via Chat/Tasks & Settings | Real scheduling daemon deferred |
| `P095`–`P103` | Browser/email/accounts/MFA/CAPTCHA/injection | `SIMULATION_ONLY` (`P103` `BLOCKED_FOR_REVIEW`) | Visibly labeled `DISCONNECTED / SIMULATION` | Real browser/OAuth/email strictly deferred pending review & consent |
| `P104`–`P110` | Durable leases, errors, offline mode, retries, telemetry, backup/restore | `STANDALONE_TESTED` (`P110` `BLOCKED_FOR_REVIEW`) | **`REAL_INTEGRATED`** in Orchestrator & Audit | Restart/resume & idempotent execution verified through UI |
| `P111`–`P139` | Team, mesh, 5-node scheduler, hackathon radar | `SIMULATION_ONLY` (`P117`/`P124`/`P134`/`P139` `BLOCKED_FOR_REVIEW`) | Integrated Team/Mesh view labeled **`SIMULATION ONLY`** | Real multi-device LAN/NAT mesh strictly `UNIMPLEMENTED_REAL_WORLD` |
| `P140`–`P156` | Security assurance & controlled release | `BLOCKED_FOR_REVIEW` (`LOCKED`) | **`LOCKED` (preserved)** | Hard non-deferrable release gates untouched |

## Reopened / Re-verified Acceptance Gaps
- **`GAP-01` (`P013`–`P019`):** Desktop shell had only two static labels; must launch full interactive multi-panel workbench via `launch_operyn.bat` and pass real GUI E2E + rendered screenshot verification.
- **`GAP-02` (`P046`–`P050`):** Vertical slice lacked interactive UI execution; must run end-to-end from typed prompt through plan approval, orchestration, real worker edits/tests, finalizer, artifacts, close/relaunch, and state resume.
- **`GAP-03` (`README.md`):** Must distinguish unit-test/evidence counts from interactive desktop usability and real-world unactivated capabilities.

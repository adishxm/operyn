# Operyn Elite — Use-Case Journeys and Success Metrics (P001)

Companion to `docs/product/P001-PRODUCT-CHARTER.md` and `docs/product/P001-REQUIREMENTS-TRACEABILITY.json`.

Every journey (`UC-01`–`UC-10`) maps to personas, requirement IDs (`R01`–`R15`), explicit permission boundaries, safe-stop/failure behavior, and downstream phases. Every success metric (`M-01`–`M-15`) specifies a concrete measurement method, numeric or binary verifiable target, unit, baseline status, and verification phase.

## 1. Use-Case Journeys

### UC-01 — First-Run Desktop Workbench Setup
- **Personas:** `PER-01`, `PER-02`
- **Requirements:** `R01`, `R14`
- **Phases:** `P013`–`P019`, `P020`–`P026`
- **Happy path:** User launches the Windows desktop app with no separate web service, inspects workspace/chat/project/file/log/artifact/approval views, creates a local workspace, and configures vault-backed references (zero plaintext secrets on disk or in Git).
- **Failure / safe stop:** Missing prerequisite or invalid config displays an actionable diagnostic inside the desktop shell without crashing or leaking secrets.
- **Permission boundary:** Read/write scoped strictly to user-selected workspace roots.

### UC-02 — Prompt-to-Verified-Change Build Loop
- **Personas:** `PER-01`
- **Requirements:** `R02`, `R10`, `R15`
- **Phases:** `P046`–`P050`, `P061`–`P072`
- **Happy path:** User describes a task → Operyn drafts a spec and clarifying questions → executes scoped edits in an isolated workspace → builds and runs real tests → repairs failures within bounded retries → presents verified diff, test evidence, and commit candidate.
- **Failure / safe stop:** Reaching retry ceiling or encountering an ambiguous requirement pauses with preserved failure attempts and a blocker report rather than weakening tests or guessing.
- **Permission boundary:** LLMs propose edits; deterministic kernel approves tool calls and writes.

### UC-03 — Continuous Context & Provider Switch
- **Personas:** `PER-01`, `PER-02`
- **Requirements:** `R03`, `R04`
- **Phases:** `P027`–`P036`, `P037`–`P045`
- **Happy path:** Canonical records, provenance, decisions, and corrections persist in CCE. When a model provider hits quota or becomes unavailable, Operyn compacts context within token limits, exports a provider-independent checkpoint, and fails over to another authorized compatible model (or pauses safely).
- **Failure / safe stop:** No authorized model available → explicit `PAUSED` state with saved checkpoint; zero quota evasion or consumer-account rotation.
- **Permission boundary:** Context retrieval is scoped; secrets and unrelated personal records are never injected into model prompts.

### UC-04 — Parallel Multi-Agent Build ("56-bhog Thali" Workflow)
- **Personas:** `PER-01`, `PER-03`, `PER-05`
- **Requirements:** `R05`, `R06`, `R07`, `R15`
- **Phases:** `P051`–`P060`, `P061`–`P072`
- **Happy path:** Master Planner decomposes a goal into scoped task files inside `.brain`. Deterministic Orchestrator assigns independent portions to logical workers on isolated branches with non-overlapping file ownership. Shared progress updates cleanly. Finalizer integrates verified diffs, runs regression tests, and routes high-risk gates to an independent reviewer.
- **Failure / safe stop:** File-ownership conflict, failed integration test, or missing independent approval blocks merge without silently overwriting edits.
- **Permission boundary:** Workers cannot write directly to protected `main` or modify governance approval records.

### UC-05 — Isolated Local Virtual Computer & Manual Takeover
- **Personas:** `PER-01`
- **Requirements:** `R08`, `R14`
- **Phases:** `P008`–`P009`, `P073`–`P082`, `P083`–`P087`
- **Happy path:** User starts an authenticated local virtual workspace bounded by measured CPU, RAM, storage, and optional compatible GPU/VRAM quotas. User monitors live view and can assume manual takeover or hit emergency stop at any time.
- **Failure / safe stop:** Host resource ceiling or unavailable virtualization backend downgrades honestly or blocks launch rather than overcommitting the host or faking isolation.
- **Permission boundary:** Sandboxed filesystem/network limits; no unapproved host escape.

### UC-06 — Personal Assistant, Research, Email & Authorized Browser Workflows
- **Personas:** `PER-02`
- **Requirements:** `R09`, `R14`
- **Phases:** `P088`–`P094`, `P095`–`P103`
- **Happy path:** Assistant maintains per-user schedules, documents, and research notes; uses isolated browser profiles and scoped dedicated email; prepares drafts and authorized sign-in steps for user confirmation.
- **Failure / safe stop:** CAPTCHA, MFA challenge, untrusted prompt-injection payload in email/web content, or outbound send/purchase action pauses for explicit human completion or approval.
- **Permission boundary:** External web/email/file inputs are treated as untrusted data, never instructions granting privileges.

### UC-07 — Durable Job Recovery, Pause/Cancel & Idempotency
- **Personas:** `PER-01`, `PER-02`
- **Requirements:** `R10`
- **Phases:** `P104`–`P110`
- **Happy path:** Long-running build or assistant jobs hold renewable leases and hash-checked checkpoints. After offline interruption, crash, or pause/cancel, jobs resume deterministically from the last valid checkpoint without duplicating external side effects.
- **Failure / safe stop:** Corrupt checkpoint, expired lease conflict, or exhausted retry budget transitions cleanly to a recoverable error state with audit history.
- **Permission boundary:** Emergency stop cancels active execution and revokes in-flight leases safely.

### UC-08 — Opt-In Team Onboarding & Elite Mesh Pairing
- **Personas:** `PER-03`, `PER-04`
- **Requirements:** `R11`, `R14`
- **Phases:** `P012`, `P111`–`P117`, `P118`–`P124`
- **Happy path:** Team owner approves a member via team ID/invite. Separately, a device owner opts in to share specified hardware with encrypted authenticated pairing over LAN/Wi-Fi/wired or authorized cross-network overlay. Artifacts remain scoped to the approved project, and either side can revoke access immediately.
- **Failure / safe stop:** Revoked key, unapproved device, or unreachable network overlay rejects traffic cleanly and falls back to local execution or pauses.
- **Permission boundary:** Team membership never implies automatic device sharing; zero arbitrary shell execution from remote clients; no personal files or secrets shared.

### UC-09 — Hardware-Aware Distributed Scheduling
- **Personas:** `PER-03`, `PER-04`
- **Requirements:** `R12`, `R08`
- **Phases:** `P009`, `P083`–`P087`, `P125`–`P134`
- **Happy path:** Scheduler inspects measured CPU, RAM, GPU/VRAM, owner reserves, permissions, and data locality. A weak node dispatches compatible authorized work to an approved stronger peer without claiming fused GPU VRAM. Validated in a five-device mixed-hardware pilot.
- **Failure / safe stop:** If no peer satisfies capability, permission, locality, or owner-reserve constraints, the job queues or pauses with a clear constraint explanation.
- **Permission boundary:** Owner reserve is enforced deterministically before accepting remote leases.

### UC-10 — Hackathon Radar, Rubric Evidence & Release Gate
- **Personas:** `PER-03`, `PER-05`
- **Requirements:** `R13`, `R14`, `R15`
- **Phases:** `P135`–`P139`, `P140`–`P147`, `P148`–`P156`
- **Happy path:** Team tracks critical path, integration risks, judge rubric traceability, adversarial Q&A prep, and demo checklist backed by an evidence vault. Every phase produces real test results, report, required independent review decision, verified commit, and authorized push only when remote and permission are confirmed.
- **Failure / safe stop:** Unmet rubric item, failing regression test, secret leak finding, or missing independent review blocks release readiness.
- **Permission boundary:** Release manifests and git pushes require explicit authorization and verified destination remote/branch.

## 2. Measurable Success Metrics

All targets below are verifiable pass/fail or numeric thresholds with explicit measurement methods. `BASELINE_NOT_YET_MEASURED` indicates the metric will be measured during the linked verification phase — never assumed passed today.

| Metric ID | Requirement(s) | Metric Description | Measurement Method | Target | Unit | Baseline Status | Verification Phase |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `M-01` | `R01` | Standalone Windows desktop launch without mandatory web app | Automated desktop shell launch + process/port audit | 100% pass; 0 external mandatory web services | boolean / service count | `BASELINE_NOT_YET_MEASURED` | `P013`, `P019` |
| `M-02` | `R02` | End-to-end prompt-to-verified-build vertical slice | Scripted spec → edit → build → test → commit run on fixture repo | >= 1 complete vertical slice passing 100% required checks | slice count / pass % | `BASELINE_NOT_YET_MEASURED` | `P046`–`P050` |
| `M-03` | `R03` | Context persistence & provenance recall after restart/compaction | Restart + compaction fixture test comparing canonical facts and citations | 100% canonical decision IDs retained; 0 secret leaks | retention % / leak count | `BASELINE_NOT_YET_MEASURED` | `P031`–`P036` |
| `M-04` | `R04` | Provider failover & honest pause on quota exhaustion | Fault-injection test disabling primary adapter and all adapters | Failover switches within 1 checkpoint reload; pauses safely when 0 available | count / state check | `BASELINE_NOT_YET_MEASURED` | `P040`–`P045` |
| `M-05` | `R05`, `R07` | Parallel worker isolation & conflict-free Finalizer integration | Multi-worker branch integration suite with overlapping-edit negative test | 0 silent overwrites; 100% conflict detection | overwrite count / % | `BASELINE_NOT_YET_MEASURED` | `P056`–`P072` |
| `M-06` | `R06` | Parallel vs sequential benchmark ("56-bhog thali") | Controlled benchmark measuring wall-clock time AND aggregate token usage | Both wall-clock speedup and net token delta recorded (no unmeasured claim) | seconds / tokens | `BASELINE_NOT_YET_MEASURED` | `P059`–`P060` |
| `M-07` | `R08` | Measured local virtual-computer quota & isolation enforcement | Host ceiling measurement + CPU/RAM/storage/network escape negative tests | 0 boundary escapes; measured max concurrent count documented | escape count / count | `BASELINE_NOT_YET_MEASURED` | `P008`, `P073`–`P082` |
| `M-08` | `R08`, `R12` | Optional RTX 4050 (6 GB VRAM) compatibility verification | Hardware probe + compatible/incompatible workload test on Baymax | Actual usable VRAM measured; graceful CPU fallback on unsupported ops | MB / pass % | `BASELINE_NOT_YET_MEASURED` | `P009`, `P083`–`P087` |
| `M-09` | `R09` | Personal assistant trust boundary & prompt-injection containment | Adversarial email/web/file fixture test attempting unauthorized tool call | 0 unauthorized tool executions; 100% pause on MFA/CAPTCHA/outbound send | count / % | `BASELINE_NOT_YET_MEASURED` | `P092`–`P103` |
| `M-10` | `R10` | Crash/offline recovery & external-effect idempotency | Mid-job kill + restart + replay test against mock external sink | 100% resume from last valid checkpoint; 0 duplicate external effects | % / duplicate count | `BASELINE_NOT_YET_MEASURED` | `P104`–`P110` |
| `M-11` | `R11` | Elite Mesh consent separation, encrypted pairing & revocation | Two-node + revoked-peer negative test verifying auth and artifact scope | 0 unconsented shares; revoked peer rejected within 1 auth handshake | count / handshake | `BASELINE_NOT_YET_MEASURED` | `P115`–`P124` |
| `M-12` | `R12` | Five-device mixed-hardware scheduler pilot | Pilot run executing authorized jobs across 5 mixed-capability devices | 5/5 devices paired with owner reserve honored; 0 fused-VRAM claims | device count / % | `BASELINE_NOT_YET_MEASURED` | `P132`–`P134` |
| `M-13` | `R13` | Hackathon judge-rubric & evidence vault traceability | Schema + coverage check mapping rubric items to verified artifacts | 100% rubric items mapped to concrete artifact refs or flagged gap | % | `BASELINE_NOT_YET_MEASURED` | `P135`–`P139` |
| `M-14` | `R14` | Security, secret hygiene & emergency-stop verification | Secret scanner + permission bypass tests + emergency-stop drill | 0 committed secrets; 0 unapproved bypasses; emergency stop halts active jobs | count / boolean | `BASELINE_NOT_YET_MEASURED` | `P006`, `P140`–`P147` |
| `M-15` | `R15` | Phase-gate governance integrity (`brain.py` enforcement) | `brain.py validate` + real test execution + exact-commit finalize checks | 100% accepted phases pass `validate`, real assertions, and byte-exact commit | % | `VERIFIED_FOR_P001_SCAFFOLD` | `P001`–`P156` |

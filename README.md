# Operyn Elite

**Desktop-first, Windows-first, local-first (cloud optional) personal assistant and multi-agent software-building workbench.**

- **Founder:** Aditya Kumar Sharma
- **Historical name:** Forge (audited in `P003` — source unavailable in authorized scope → `CLEAN_ROOM_BUILD`)
- **Repository:** https://github.com/adishxm/operyn
- **Governance mode:** `provisional_solo_dev` ([ADR-0008](.brain/.decisions/ADR-0008-PROVISIONAL-SOLO-DEV-GOVERNANCE.md)) — release gate strictly **`BLOCKED`** until all 156 phases pass final human review

## Current Progress (`110 / 156` Phases Built & Verified — `70.5%`)

| Status | Count | Notes |
| --- | --- | --- |
| **`PASS`** *(provisional ancestor tracked by `release-check`)* | **97** | `P001`–`P006` finalized; `P008`–`P109` finalized locally against provisional `P007` |
| **`TEST_PASS_REVIEW_PENDING`** | **13** | Batched for human review in [REVIEW-QUEUE.md](.brain/REVIEW-QUEUE.md): `P007`, `P026`, `P036`, `P045`, `P050`, `P060`, `P071`, `P072`, `P082`, `P087`, `P094`, `P103`, `P110` |
| **`READY`** | **1** | `P111` (Stage 15: Team Onboarding & Collaboration) |
| **`LOCKED`** | **45** | `P112`–`P156` (includes hard non-deferrable release gates `P140`–`P147`, `P151`, `P152`, `P155`, `P156`) |

Run the governance controller to verify live state:

```bash
python .brain/brain.py validate
python .brain/brain.py status
python .brain/brain.py next
python .brain/brain.py review-queue
python .brain/brain.py release-check
```

## Implemented Modules (`src/operyn/`)

| Package | Phases | What's Built |
| --- | --- | --- |
| `src/operyn/spikes/` | `P008`–`P012` | Scoped Windows sandbox spike, live CPU/RAM/disk/RTX 4050 probe, normalized tool-calling adapters (fixtures), authenticated `127.0.0.1` IPC streaming, pairing consent/revocation/NAT fallback simulation |
| `src/operyn/desktop/` | `P013`–`P019` | Zero-bloat stdlib `tkinter` native shell ([ADR-0009](.brain/.decisions/ADR-0009-P013-LIGHTWEIGHT-NATIVE-SHELL-BASELINE.md), swappable to Tauri 2 later), WCAG AA tokens & router, streaming workbench, secret-safe explorer, settings/emergency-stop shortcut, stale-lock supervisor |
| `src/operyn/identity/` & `storage/` | `P020`–`P026` | Profiles & TTL sessions, cross-tenant workspace isolation, SQLite **WAL** DB + v1–v3 migrations, **fixture-only** credential vault & key rotation, deterministic permission center + one-shot approvals, hash-chained audit log |
| `src/operyn/cce/` | `P027`–`P036` | Continuous Context Engine: canonical schemas, SQLite WAL event-sourced history & SHA-256 checkpoints, artifact registry, decision ledger, incremental secret-filtering indexer, AST symbol retrieval, token-budget packer, provenance-preserving compactor, conflict/correction store |
| `src/operyn/models/` | `P037`–`P045` | Unified model adapter contract, hosted/Nemotron **fixture** adapter (`vault://` refs only), local VRAM registry, quota accounting, cost/latency selector, limit recovery & backoff, checkpointed failover + honest `PAUSED`, bounded JSON parser & token meter |
| `src/operyn/builder/` | `P046`–`P050` | Prompt-to-spec & clarification flow, scoped repo editor + Git checkpoints, controlled runner, bounded build-test-fix loop, end-to-end `P050` vertical slice |
| `src/operyn/orchestrator/` | `P051`–`P060` | DAG wave planner, worker plan contracts, replaceable planner interface, SQLite WAL leased job queue, capability-aware scheduler, exclusive file/branch ownership (blocks `main`/`master`), progress/heartbeat board, replanning impact analysis, bounded failure reassignment |
| `src/operyn/engineering/` | `P061`–`P072` | Authorized HTTPS repo import, stack discovery, unified diff patcher, dependency allowlist, `worker/` branch guard, syntax/test runner, UI contract harness, regression guard, Finalizer disjoint merge/conflict blocker, zero-skip pipeline gate, protected-main guard, parallel vs sequential benchmark (`token_savings_claimed: false`) |
| `src/operyn/runtime/` & `gpu/` | `P073`–`P087` | Local node enrollment, live inventory, isolated workspaces (`kernel_vm_isolated: False`), offline-first egress allowlist, quotas, adaptive owner-reserve concurrency, stream broker, manual takeover, hash-verified snapshots, live RTX 4050 compat probe w/ `CPU_ONLY` fallback, VRAM budgeting, slot contention scheduler |
| `src/operyn/assistant/` | `P088`–`P094` | Cross-project assistant profile, approval-gated executor, HTTPS attributed research capture, markdown/CSV artifact tools, scheduler/cancel, explicit user-intent preferences |
| `src/operyn/browser_email/` | `P095`–`P103` | **Fixture/simulation only:** origin-restricted browser profile, transfer approvals, consented email stub, `vault://` OAuth, owner-gated account creation, **CAPTCHA/MFA pause-for-human** (no bypass), idempotent draft-review-approve outbox, prompt-injection & secret redaction |
| `src/operyn/durability/` | `P104`–`P110` | Lease & duplicate-action prevention, failure classification, offline local resume, bounded retries/cancel, trace/cost events, hash-verified backup/restore drill |

## Key Governance & Architecture Docs

- **Governance:** [START-HERE.md](.brain/START-HERE.md) · [PROJECT.md](.brain/PROJECT.md) · [REQUIREMENTS.md](.brain/REQUIREMENTS.md) · [ARCHITECTURE.md](.brain/ARCHITECTURE.md) · [SECURITY.md](.brain/SECURITY.md) · [TESTING.md](.brain/TESTING.md) · [OPERYN-LOOP.md](.brain/OPERYN-LOOP.md) · [REVIEW-QUEUE.md](.brain/REVIEW-QUEUE.md)
- **Product & Platform:** [P001 Product Charter](docs/product/P001-PRODUCT-CHARTER.md) · [P001 Use Cases & Metrics](docs/product/P001-USE-CASES-AND-METRICS.md) · [P002 Platform Decision Record](docs/platform/P002-PLATFORM-DECISION-RECORD.md) · [P002 Hardware Baseline](docs/platform/P002-HARDWARE-BASELINE.json) · [P003 Forge Audit](docs/product/P003-FORGE-AUDIT-REPORT.md)
- **Architecture & Security:** [P004 Architecture & Trust Boundaries](docs/architecture/P004-ARCHITECTURE-AND-TRUST-BOUNDARIES.md) · [P005 Workflow & Ownership](docs/governance/P005-BRAIN-WORKFLOW-AND-OWNERSHIP.md) · [P006 Threat Model](docs/security/P006-THREAT-MODEL-AND-PRIVACY.md) · [P007 Release & Test Policy](docs/governance/P007-TEST-STRATEGY-AND-RELEASE-POLICY.md)
- **Decision Records:** [ADR-0001](.brain/.decisions/ADR-0001-P001-PRODUCT-SCOPE-BASELINE.md) · [ADR-0002](.brain/.decisions/ADR-0002-P002-PLATFORM-AND-HARDWARE-BASELINE.md) · [ADR-0003](.brain/.decisions/ADR-0003-P003-CLEAN-ROOM-REUSE-DECISION.md) · [ADR-0004](.brain/.decisions/ADR-0004-P004-DESKTOP-STACK-AND-MODULAR-MONOLITH.md) · [ADR-0005](.brain/.decisions/ADR-0005-P005-GOVERNANCE-AND-GATE-RULES.md) · [ADR-0006](.brain/.decisions/ADR-0006-P006-THREAT-MODEL-AND-PRIVACY-POSTURE.md) · [ADR-0007](.brain/.decisions/ADR-0007-P007-RELEASE-AND-EVIDENCE-STANDARDS.md) · [ADR-0008](.brain/.decisions/ADR-0008-PROVISIONAL-SOLO-DEV-GOVERNANCE.md) · [ADR-0009](.brain/.decisions/ADR-0009-P013-LIGHTWEIGHT-NATIVE-SHELL-BASELINE.md)

## Quick Start

```bash
# Run desktop shell headless smoke test (no web service required)
python src/operyn/desktop/shell.py --smoke-test

# Run reproducible desktop build manifest generator
python scripts/build_desktop.py

# Probe live local CPU/RAM/disk/RTX 4050 headroom
python src/operyn/spikes/p009_capacity_probe.py
```

## Honest Boundaries & Measured Constraints

- **Fixture / simulation scope:** Real secret storage (OS DPAPI), live hosted/local LLM APIs, real browser cookies/email/accounts, kernel-grade VM isolation, multi-device NAT mesh, and signed Windows installers are **not yet live-activated** — they stay simulated until the corresponding security reviews (`P140`–`P147`, `P151`–`P156`) and owner consent are complete.
- **Measured baseline host (Baymax):** Windows 11 Home Single Language (Build `26300`, no built-in Hyper-V, WSL/Docker not installed), `Intel Core 5 210H`, `~1.1 GiB` free RAM snapshot (`93%` load), `~32 GiB` free disk, `NVIDIA RTX 4050 Laptop GPU` (`6141 MiB` VRAM, CC `8.9`, optional acceleration only with mandatory `CPU_ONLY` fallback).
- **Non-goals:** No separate mandatory web app, no unlimited tokens or quota evasion, no fused multi-device VRAM, no frontier model training, no CAPTCHA/MFA bypass, no unconsented compute sharing, and no fake `PASS` or self-approved reviews.

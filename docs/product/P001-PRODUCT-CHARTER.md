# Operyn Elite — Product Charter (P001)

- **Product:** Operyn Elite
- **Founder:** Aditya Kumar Sharma
- **Historical name:** Forge (reported prototype; **not independently audited** — audited in P003)
- **Intended Git remote:** `https://github.com/adishxm/operyn` (existence, access, and visibility **not yet verified**; no push authorized by P001)
- **Phase:** P001 — Operyn Elite Product Vision, Use Cases and Success Criteria
- **Contract reference:** `.brain/.contracts/P001-PRODUCT-SCOPE.json`
- **Decision record:** `.brain/.decisions/ADR-0001-P001-PRODUCT-SCOPE-BASELINE.md`
- **Traceability matrix:** `docs/product/P001-REQUIREMENTS-TRACEABILITY.json`
- **Journeys & metrics:** `docs/product/P001-USE-CASES-AND-METRICS.md`

## 1. Problem Statement

Individual builders, small engineering teams, and hackathon squads currently stitch together fragmented AI chat apps, editors, terminals, virtual environments, ad-hoc context notes, and manual task trackers. That fragmentation creates four measurable failure modes:

1. **Context loss and provider lock-in:** Project history, corrections, and architecture decisions vanish across sessions or break when switching model providers.
2. **Unverified automation:** Coding agents propose or modify code without deterministic permission checks, isolated execution workspaces, real test evidence, or independent review gates.
3. **Uncontrolled parallel work:** Splitting a project across multiple agents without file ownership, branch isolation, and a finalizer produces conflicting edits and unverified merges.
4. **Underutilized mixed hardware:** Teams with uneven local machines lack an opt-in, encrypted, owner-controlled mechanism to run authorized jobs across approved devices without exposing secrets or unrelated personal files.

## 2. Product Vision

Operyn Elite is a **desktop-first, Windows-first, local-first** (cloud optional) personal and team software-building environment. It combines:

- A user-owned personal assistant (`R09`) inside a native desktop shell with no separate mandatory web app (`R01`).
- Prompt-to-specification, clarification, coding, build, test, and bounded repair loops backed by real acceptance checks (`R02`).
- A **Continuous Context Engine (CCE)** storing canonical records, provenance, scoped retrieval, compaction, corrections, and provider-independent checkpoints (`R03`).
- Replaceable hosted and local model adapters with quota/cost observability, compatible failover, and safe pause when no model is available (`R04`).
- A `.brain` multi-agent engineering workflow — Master Planner, deterministic Orchestrator, scoped parallel workers (the "56-bhog chicken-biryani thali" analogy: one shared project thali, distinct scoped task portions), branch isolation, Finalizer integration, and independent release gates (`R05`, `R06`, `R07`).
- Local authenticated virtual computers with measured dynamic capacity, CPU/RAM/storage quotas, optional compatible GPU/VRAM allocation, live view, and manual takeover (`R08`).
- Durable job leases, checkpoints, bounded retries, audit logs, pause/cancel, and idempotent external effects (`R10`).
- **Elite Mesh:** opt-in team onboarding, separate per-device consent, encrypted authenticated pairing across LAN/Wi-Fi/wired or cross-network overlays, revocation, and hardware-aware scheduling without magically fusing GPUs (`R11`, `R12`).
- Hackathon critical-path, judge-rubric traceability, adversarial Q&A, evidence vault, and demo coordination (`R13`).
- Deterministic permission boundaries, secret vaulting, threat modeling, supply-chain and privacy review, emergency stop, safe updates, and evidence-backed commits/releases (`R14`, `R15`).

**Roadmap honesty:** Operyn Elite is the complete long-horizon roadmap (`P001`–`P156` baseline, needs-based and amendable via reviewed decisions), **not an MVP promise**. Delivery progresses in verified increments starting with risk-reduction spikes (`P008`–`P012`) and the first working vertical slice (`P046`–`P050`).

## 3. Target Platform & Baseline Hardware

- **Primary OS:** Windows-first native desktop shell; additional OS targets are scoped and evaluated in `P002`.
- **Deployment posture:** Local-first; cloud providers and overlays are optional and explicitly authorized.
- **User-reported baseline hardware (Baymax):** Intel Core i5, 16 GB DDR5 RAM, NVIDIA RTX 4050 (6 GB VRAM), 512 GB SSD.
- **Measurement status:** `USER_REPORTED_UNMEASURED`. Real CPU, RAM, VRAM, disk, and virtualization headroom must be measured in `P002`, `P008`, and `P009` before committing to concurrent sandbox or local-model counts.
- **Hardware realism boundary:** The GPU accelerates compatible compute workloads only; it is not an independent general-purpose OS and VRAM from separate machines is not transparently pooled.

## 4. Target Personas

| Persona ID | Persona | Core Goal | Key Trust Boundary |
| --- | --- | --- | --- |
| `PER-01` | **Solo Builder / Founder** | Turn ideas into tested, committed desktop software with continuous context and minimal manual glue. | Approves external actions, model credentials, git pushes, and releases; emergency stop always available. |
| `PER-02` | **Personal Assistant User** | Manage research, documents, schedules, scoped dedicated email, and authorized browser workflows privately. | Local-first private context; explicit sign-in and approval before outbound sends, purchases, or account creation. |
| `PER-03` | **Hackathon Team Lead & Member** | Coordinate time-boxed parallel workstreams, critical path, judge rubric evidence, and live demo readiness. | Scoped branch/task ownership; only Finalizer integrates verified work; no unreviewed direct writes to protected main. |
| `PER-04` | **Mesh Node Owner** | Voluntarily lend spare CPU/RAM/GPU capacity to an approved team while protecting personal files and headroom. | Team membership is separate from device-sharing consent; owner reserve enforced; instant revocation; no arbitrary remote shell. |
| `PER-05` | **Independent Reviewer / Gate Approver** | Inspect immutable attempt evidence, test semantics, security boundaries, and diffs to record genuine gate decisions. | Reviewer identity and independence verified; agents must never fabricate or impersonate review approvals. |

## 5. Explicit Scope Boundaries & Non-Goals

Operyn Elite explicitly **excludes** the following claims and behaviors:

1. **No frontier model training:** Operyn orchestrates authorized hosted/local models; workers are logical scoped assignments, not newly trained LLMs.
2. **No unlimited tokens or quota evasion:** Provider quotas, rate limits, and costs are observed honestly; the system pauses when no authorized model is available.
3. **No magical GPU fusion:** Separate GPUs across devices are scheduled by capability, memory, locality, and owner reserve — not presented as a single unified VRAM pool.
4. **No CAPTCHA/MFA or access-control bypass:** Browser and account workflows use authorized sign-in paths only and pause for human completion when challenged.
5. **No unconsented compute sharing or remote arbitrary shell:** Device sharing requires explicit per-device owner opt-in and can be revoked immediately.
6. **No autonomous unapproved external side effects:** New accounts, outbound messages, purchases, uploads, production changes, protected-main merges, and public releases require explicit approval.
7. **No mandatory separate web app:** UI technologies may be embedded inside the desktop shell, without requiring users to host or depend on a separate web service.
8. **No fabricated evidence or fake PASS:** Tests must execute real assertions, preserve failed attempts, and never skip silently or self-approve independent review gates.
9. **No assumption of unverified Forge prototype or remote access:** Historical Forge code (`P003`) and remote `adishxm/operyn` (`P005`/`P148+`) must be independently verified before reuse or push.
10. **No fixed-forever phase count:** `P001`–`P156` is a conservative baseline; splits or merges require a documented decision record and dependency revalidation.

## 6. Governance & Rollback Note

`P001` modifies only versioned product-planning documentation, traceability JSON, scope contract, ADR, worker/finalizer records, and read-only validation tests. It performs **no** runtime installation, credential access, remote push, external network call, or product-code mutation.

- **Rollback / recovery:** Revert the `P001` commit(s) via `git revert <commit>` (or inspect `git diff` prior to commit). Because `P001` has zero external side effects and zero persistent runtime state mutations, rollback leaves `.brain/` at its initial `P001 READY` baseline without data loss.
- **Preservation rule:** Failed test attempts under `.brain/.report/P001/` are preserved verbatim and never overwritten.

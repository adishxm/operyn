# ADR-0008 — Provisional Solo-Developer Governance Mode & Batched Review

- **Date:** 2026-12-24
- **Status:** Authorized by sole founder/developer **Aditya Kumar Sharma**
- **Impacted phases:** P006–P156 (historical `P001`–`P006` evidence preserved untouched)
- **Config:** `.brain/GOVERNANCE-MODE.json`
- **Controller:** `.brain/brain.py`
- **Review queue:** `.brain/REVIEW-QUEUE.json`, `.brain/REVIEW-QUEUE.md`

## Context
The original strict linear `.brain` chain halts all downstream local development whenever a milestone review phase (`requires_independent_review: true`) awaits an external human reviewer (30 such phases across `P001`–`P156`). For token-efficient solo development, waiting between every design-stage phase stalls reversible local implementation and wastes context re-loading.

## Decision
Introduce an explicit, opt-in **`provisional_solo_dev`** mode in `.brain/GOVERNANCE-MODE.json` while keeping original acceptance criteria, tests, security rules, and final `PASS` gates completely intact:

1. **New state — `TEST_PASS_REVIEW_PENDING`:** When a non-hard-gate phase requiring independent review passes automated checks and has a completed factual `REPORT.md` (with no `REVIEW.json` yet), `brain.py` reports **`TEST_PASS_REVIEW_PENDING`** — explicitly **not** `PASS`.
2. **Provisional downstream eligibility:** Reversible local development phases may proceed when their prerequisites are `PASS` or `TEST_PASS_REVIEW_PENDING`. If an upstream review records `"decision": "REJECTED"` or `"CHANGES_REQUESTED"`, its state becomes **`REVIEW_REJECTED`** and **all** downstream phases are immediately **`LOCKED` / invalidated** until fixed and re-tested.
3. **Final approval never bypassed:** `brain.py finalize` continues to **reject** any phase with `requires_independent_review: true` that lacks a valid `"decision": "APPROVED"` `REVIEW.json`. No provisional phase may ever be reported as final `PASS`.
4. **Hard boundaries preserved (non-deferrable):**
   - `P140`–`P147` (Security & Independent Assurance) and `P151`, `P152`, `P155`, `P156` (Controlled Release) are designated **`hard_release_gate_phases`** — they stay in strict `REVIEW` (never auto-deferred as provisional).
   - Capabilities involving real account/email access, real secrets, external communications, financial actions, unrestricted host execution, remote device sharing, or public/production release are built **only with isolated fixtures/simulations** until their review and owner consent are complete.
5. **Batched human review:** `.brain/REVIEW-QUEUE.json` and `.brain/REVIEW-QUEUE.md` group pending reviews into milestone batches (`B1-GOVERNANCE` through `B7-HARD-RELEASE-READINESS`), listing phase, tested commit, attempt ID, evidence path, open risks, and exact decision required. `P006` retains its historical finalized receipt untouched and is flagged in `B1-GOVERNANCE` for optional independent re-confirmation.
6. **Final release gate:** New `python .brain/brain.py release-check` blocks release (`exit 2`) unless **all** 156 phases are final `PASS` (zero `TEST_PASS_REVIEW_PENDING`, `REVIEW`, `REVIEW_REJECTED`, `FAIL`, `STALE`, `READY`, or `LOCKED`).
7. **Token-efficient tree verification:** `brain.py verify_tree` is optimized to use a single `git cat-file --batch` subprocess while verifying the exact same SHA-256 bytes of every file in `manifest`.

## Alternatives Considered
- **Auto-approve or fabricate `REVIEW.json`:** Rejected — violates `SECURITY.md`, `TESTING.md`, and owner trust.
- **Remove `requires_independent_review` flags from `PHASE-INDEX.json`:** Rejected — silently weakens original gates and destroys release auditability.
- **Remain blocked in strict mode at `P007`:** Rejected by founder for solo local development phase throughput; strict mode remains available immediately by setting `"mode": "strict"` in `.brain/GOVERNANCE-MODE.json` (or deleting the file).

## Consequences & Rollback
Reversible local development proceeds cleanly through Stage 2–18 while accumulating an honest, auditable review queue. Revert cleanly to strict mode by changing `"mode"` to `"strict"` (or `git revert` the ADR-0008 commit).

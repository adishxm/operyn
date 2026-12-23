# P005 — Project `.brain` Contracts, Ownership and Phase-Gate Workflow

- **Phase:** P005
- **Founder:** Aditya Kumar Sharma
- **Date:** 2026-12-23
- **Workflow contract:** `.brain/.contracts/P005-GOVERNANCE-WORKFLOW.json`
- **Procedure JSON:** `docs/governance/P005-PHASE-CHANGE-PROCEDURE.json`
- **Decision record:** `.brain/.decisions/ADR-0005-P005-GOVERNANCE-AND-GATE-RULES.md`

## 1. Canonical `.brain` Layout & Ownership

| Path | Owner Role | Mutability Rule |
| --- | --- | --- |
| `.brain/PHASE-INDEX.json` | Governance / Owner | Versioned contiguous `P001`–`P156` DAG; amendments require ADR + `brain.py validate`. |
| `.brain/brain.py` | Governance controller | Deterministic verifier only — never writes product code or grants human approvals. |
| `.brain/schemas/TESTS.schema.json` | Governance | Schema for executable `TESTS.json` argv arrays, cwd, timeouts, criteria. |
| `.brain/.contracts/*.json` | Phase author / Finalizer | Versioned cross-phase interface & scope contracts (`secrets_allowed: false`). |
| `.brain/.decisions/ADR-*.md` | Decision owner | Immutable architectural/scope decisions; changes add a new superseding ADR. |
| `.brain/.phases/Pxxx/` | Planner / Verifier | `PLAN.md`, `ACCEPTANCE.yaml`, `DEPENDENCIES.json`, `TASKS.yaml`, `TESTS.json`; `STATUS.json` is informational only (ignored for eligibility). |
| `.brain/.worker/Pxxx/` | Scoped worker | One handoff file per `TASKS.yaml` work package; workers never write `main` directly. |
| `.brain/.finalizer/Pxxx/` | Finalizer | Integration checklist, conflict resolution, regression refs. |
| `.brain/.report/Pxxx/<attempt>/` | Controller / Verifier | **Immutable** attempt evidence (`RESULTS.json`, command JSON logs, `REPORT.md`, optional `REVIEW.json`). Failed attempts are never overwritten or deleted. |
| `.brain/.report/Pxxx/FINALIZED.json` | Controller | Exact commit receipt referencing `attempt`, `commit`, `result_sha256`, `report_sha256`. Committed separately. |

## 2. Phase-Gate State Machine

`LOCKED` → `READY` → (`FAIL` | `TEST_PASS` | `REVIEW`) → `PASS` (or `STALE` if plan/acceptance/tests change after check/finalize).

- Eligibility is **computed exclusively by `brain.py`** from dependency `FINALIZED.json` proofs, valid `plan_key`, intact `log_hashes`, passing exit codes, valid commit ancestry, and `REVIEW.json` when `requires_independent_review: true`.
- Editing `STATUS.json` manually **cannot** unlock downstream phases or fake `PASS`.

## 3. Phase Change / Amendment Procedure

1. Open an ADR in `.brain/.decisions/` describing the split, merge, dependency change, or scope amendment, impacted phases, rationale, and owner approval.
2. Update affected `.brain/.phases/Pxxx/` and `.brain/PHASE-INDEX.json` atomically.
3. Run `python .brain/brain.py validate` to confirm contiguous IDs, acyclic DAG, and intact file paths.
4. Any previously `PASS` phase whose `plan_key` changes becomes `STALE` and **must** be re-tested, re-reported, and re-finalized (never silently carried forward).

## 4. Rollback & Recovery Note

`P005` adds governance documentation, JSON procedure/contract, `ADR-0005`, handoff records, and isolated `tempfile` controller tests — it does **not** weaken or mutate `.brain/brain.py`. Rollback via `git revert <commit>`.

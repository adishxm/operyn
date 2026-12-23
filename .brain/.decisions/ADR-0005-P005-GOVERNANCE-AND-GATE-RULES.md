# ADR-0005 — P005 `.brain` Governance Contracts & Enforcement Rules

- **Date:** 2026-12-23
- **Status:** Accepted for P005 baseline
- **Phase:** P005
- **Founder / Decision owner:** Aditya Kumar Sharma
- **Impacted phases:** P006–P156
- **Evidence:** `docs/governance/P005-BRAIN-WORKFLOW-AND-OWNERSHIP.md`, `docs/governance/P005-PHASE-CHANGE-PROCEDURE.json`, `.brain/.contracts/P005-GOVERNANCE-WORKFLOW.json`

## Context
Phases `P001`–`P004` are verified and `P006+` introduce mandatory independent review gates (`requires_independent_review: true`). We must formally verify that `.brain/brain.py` rejects missing evidence, failing tests, stale checkpoints, forged `STATUS.json`, locked execution, and missing independent reviews.

## Decision
Keep `.brain/brain.py` unmodified as the deterministic gate controller, document exact role ownership and phase-change procedures, and verify all negative rejection paths live against isolated disposable `tempfile` Git repositories.

## Alternatives Considered
- **Manual checklist tracking in Markdown:** Rejected; permits accidental stale PASS or skipped prerequisites.
- **Rewriting `brain.py` in P005:** Rejected; existing controller is already verified and modifying it would invalidate prior governance expectations without need.

## Consequences & Rollback
Every downstream phase inherits verified gate semantics, including hard stops at `requires_independent_review: true` (`P006`, `P007`, etc.). Rollback via `git revert <commit>`.

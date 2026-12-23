# ADR-0007 — P007 Release Gates, Test Layers & Evidence Standards

- **Date:** 2026-12-24
- **Status:** Proposed — **PENDING INDEPENDENT HUMAN REVIEW** (`P007` requires `REVIEW.json`)
- **Phase:** P007
- **Owner:** Aditya Kumar Sharma
- **Impacted phases:** P008–P156
- **Evidence:** `docs/governance/P007-TEST-STRATEGY-AND-RELEASE-POLICY.md`, `docs/governance/P007-RELEASE-AND-TEST-MATRIX.json`, `docs/governance/P007-EVIDENCE-TEMPLATE.md`

## Context
With `P001`–`P006` complete, Operyn Elite transitions next into risky feasibility spikes (`P008`–`P012`) and product implementation (`P013+`). Every high-risk requirement and `P006` security control (`SEC-01`–`SEC-12`) needs explicit positive/negative test layers, provenance rules, no-go criteria, and rollback procedures.

## Decision
Standardize 7 test layers (`L1-STATIC` through `L7-UI-SMOKE`), 6 automatic no-go criteria (`NG-01`–`NG-06`), exact-byte Git provenance (`* -text`), lockfiles starting in `P013`, immutable attempt folders with separate `FINALIZED.json` commits, and mandatory rollback notes.

## Alternatives Considered
- **Ad-hoc per-phase unit tests only:** Rejected; misses cross-layer security, hardware, and recovery negative cases.
- **Allowing skipped tests in release gates:** Rejected; violates `TESTING.md` and `R15`.

## Consequences & Rollback
`P007` remains in state **`REVIEW`** awaiting genuine independent human review (`REVIEW.json`). Rollback via `git revert <commit>`.

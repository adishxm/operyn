# ADR-0006 — P006 Threat Model, Privacy Posture & Residual Risk Ownership

- **Date:** 2026-12-23
- **Status:** Proposed — **PENDING INDEPENDENT HUMAN REVIEW** (`P006` requires `REVIEW.json`)
- **Phase:** P006
- **Risk owner:** Aditya Kumar Sharma
- **Impacted phases:** P007–P156
- **Evidence:** `docs/security/P006-THREAT-MODEL-AND-PRIVACY.md`, `docs/security/P006-THREAT-REGISTER.json`, `.brain/.contracts/P006-SECURITY-BASELINE.json`

## Context
Before release/test strategy (`P007`) and risky feasibility spikes (`P008`–`P012`), Operyn Elite must model adversaries, sensitive assets, misuse cases (`prompt injection`, `secret leakage`, `malicious worker`, `rogue mesh peer`, `forged review`), and explicit risk-acceptance ownership.

## Decision
Adopt `THR-01`–`THR-12` mapped to security acceptance IDs `SEC-01`–`SEC-12` and privacy rules `PRIV-01`–`PRIV-05`. Every residual risk stays `OPEN_PENDING_IMPLEMENTATION_AND_OWNER_REVIEW` until mitigated, tested, and accepted by the owner.

## Alternatives Considered
- **Defer threat modeling until release (`P140`):** Rejected; violates `SECURITY.md` and leaves spikes/architecture exposed to unmodeled trust gaps.
- **Agent self-approving P006 review:** Rejected; strictly forbidden by `SECURITY.md`, `TESTING.md`, and `brain.py`.

## Consequences & Rollback
`P006` stops at state **`REVIEW`** awaiting a genuine independent human reviewer recording `REVIEW.json` against the attempt. Rollback via `git revert <commit>`.

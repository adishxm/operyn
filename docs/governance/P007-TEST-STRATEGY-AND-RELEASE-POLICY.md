# P007 — Release Strategy, Test Strategy and Evidence Standards

- **Phase:** P007 (**Independent review: REQUIRED**)
- **Evidence stage:** `DESIGN_STAGE_STATIC_VALIDATION` *(policy/matrix checks only — future runtime releases must pass live gates)*
- **Founder / Release owner:** Aditya Kumar Sharma
- **Date:** 2026-12-24
- **Machine-readable matrix:** `docs/governance/P007-RELEASE-AND-TEST-MATRIX.json`
- **Evidence template:** `docs/governance/P007-EVIDENCE-TEMPLATE.md`
- **Contract reference:** `.brain/.contracts/P007-RELEASE-EVIDENCE-STANDARD.json`
- **Decision record:** `.brain/.decisions/ADR-0007-P007-RELEASE-AND-EVIDENCE-STANDARDS.md`

## 1. Test Layers

| Layer | Scope | Determinism | Mandatory For |
| --- | --- | --- | --- |
| `L1-STATIC` | Schema, ID uniqueness, cross-document parity, secret/PII regex, LF line endings | Deterministic | Every phase |
| `L2-UNIT` | Pure policy, scheduler, context, parser, and adapter contracts (with negative tests) | Deterministic | Every code phase |
| `L3-CONTRACT` | IPC, model-adapter, checkpoint, and `.brain` contract compatibility | Deterministic | Interface changes |
| `L4-INTEGRATION` | Real local SQLite/WAL, isolated branch Finalizer, sandbox quotas, crash/replay recovery | Seeded / isolated fixtures | `P020+` runtime phases |
| `L5-SECURITY-ADV` | Prompt injection, path traversal, secret leakage, unauthorized mesh peer, forged review | Deterministic negative suite | `R08`, `R09`, `R11`, `R14`, `P140+` |
| `L6-HARDWARE-PILOT` | Measured Baymax probes (Win 11 Home, RTX 4050 VRAM, disk/RAM reserve) & 5-device mesh | Real hardware (explicitly logged) | `P008`–`P012`, `P083`–`P087`, `P132`–`P134` |
| `L7-UI-SMOKE` | Windows desktop shell launch, no mandatory web service, emergency stop, manual takeover | Automated + owner check | `P013`–`P019`, `P046`–`P050`, `P148+` |

## 2. Build Reproducibility & Artifact Provenance

1. **Exact-byte Git identity:** `.gitattributes` enforces `* -text` and `core.autocrlf false` so `brain.py verify_tree` hashes match working-tree bytes across Windows and Linux.
2. **Pinned toolchains & lockfiles:** Starting in `P013`, commit lockfiles (`Cargo.lock`, `package-lock.json`, Python pinned requirements) and record toolchain versions (`Rust`, `Node`, `Python`).
3. **Immutable attempt receipts:** Every test run writes a timestamped folder under `.brain/.report/Pxxx/<attempt>/` containing `RESULTS.json`, command SHA-256 hashes, `REPORT.md`, and optional `REVIEW.json`. Failed attempts are **never** overwritten or deleted.
4. **Separate finalization receipt:** `FINALIZED.json` references the exact tested commit SHA and is committed in a separate follow-up commit (no self-reference).
5. **SBOM & license check:** Required before importing any external repository or shipping any release artifact (`P003` clean-room baseline + `P147`–`P156`).

## 3. Release Gates & Rollback Flow

```mermaid
flowchart LR
    BUILD["Reproducible Build + Lockfiles"] --> TEST["L1-L7 Required Tests (0 skips)"]
    TEST --> SEC["Secret/PII Scan + Negative Security Checks"]
    SEC --> EVID["Attempt Evidence + Factual REPORT.md"]
    EVID --> REV{"Independent Review Required?"}
    REV -->|Yes| HUMAN["Genuine Human REVIEW.json"]
    REV -->|No| COMMIT["Exact-Byte Commit + finalize Receipt"]
    HUMAN --> COMMIT
    COMMIT --> PUSH["Authorized Push (Verified Remote Only)"]
    TEST -.fail.-> RB["Stop / Revert Commit / Preserve Attempt"]
    SEC -.fail.-> RB
    HUMAN -.reject.-> RB
```

- **No-Go criteria (automatic release block):**
  1. Any failing test, timeout, or silently skipped required test.
  2. Any committed secret, private key, credential, cookie, or unredacted PII.
  3. Any unaccepted `CRITICAL` or `HIGH` residual security risk (`P006` register).
  4. Any stale `plan_key`, forged `STATUS.json`, or missing required `REVIEW.json`.
  5. Unverified remote destination or missing owner push/release authorization.
  6. Missing rollback/recovery instructions for persistent changes.
- **Rollback flow:**
  - Planning/governance phases (`P001`–`P007`): `git revert <commit>`.
  - Runtime/installer phases (`P013+`): stop active jobs via emergency stop, restore last hash-checked checkpoint, reinstall prior verified signed build manifest, and record post-rollback attempt report.

## 4. High-Risk Requirement Traceability

See `docs/governance/P007-RELEASE-AND-TEST-MATRIX.json` for 1:1 mapping of high-risk requirements (`R02`, `R04`, `R05`, `R06`, `R08`, `R09`, `R10`, `R11`, `R12`, `R14`, `R15`) and all 12 `P006` threats (`SEC-01`–`SEC-12`) to deterministic **positive** and **negative** tests and release gates.

## 5. Rollback & Recovery Note

`P007` adds release/test policy documents, matrix JSON, evidence template, contract, `ADR-0007`, handoff records, and validation tests only. Rollback via `git revert <commit>`.

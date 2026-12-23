# P006 — Threat Model, Privacy Requirements and Risk Register

- **Phase:** P006 (**Independent review: REQUIRED**)
- **Evidence stage:** `DESIGN_STAGE_STATIC_VALIDATION` *(automated P006 checks validate documentation/schema consistency only — **not** runtime security enforcement)*
- **Founder / Risk owner:** Aditya Kumar Sharma
- **Date:** 2026-12-24 (revised after AI-assisted review of attempt `20261223T182456129808Z`)
- **Threat register JSON:** `docs/security/P006-THREAT-REGISTER.json`
- **Contract reference:** `.brain/.contracts/P006-SECURITY-BASELINE.json`
- **Decision record:** `.brain/.decisions/ADR-0006-P006-THREAT-MODEL-AND-PRIVACY-POSTURE.md`

## 1. Trust & Attack-Surface Diagram

All seven `P004` trust boundaries (`TB-1`–`TB-7`) are shown explicitly below:

```mermaid
flowchart TD
    ADV_WEB["Adversary: Malicious Web/Email/File (Prompt Injection)"] -->|TB-1 untrusted data| PA["Personal Assistant"]
    ADV_LLM["Adversary: Hallucinated / Hijacked Tool Proposal"] -->|TB-2 proposal only| KRN["Deterministic Policy Kernel"]
    ADV_WRK["Adversary: Malicious/Buggy Worker Process"] -->|TB-4 isolated quota| SBX["Isolated Sandbox / Branch"]
    ADV_NET["Adversary: Rogue / Revoked Mesh Peer"] -->|TB-6 auth + reserve| SCH["Scheduler + Auth Gate"]
    ADV_SC["Adversary: Compromised Dependency / Repo"] -->|TB-3 supply-chain gate| VER["Verification + SBOM / Secret Scan"]
    PA --> KRN
    KRN -->|TB-3 policy, lease & checkpoint gate| ORCH["Durable Orchestrator"]
    ORCH --> SBX
    KRN -.TB-5 vault refs only.-> VLT["OS Vault / DPAPI"]
    SCH --> KRN
    SBX --> VER
    VER -->|TB-7 human approval| EXT["External Side Effects / Push / Release"]
```

## 2. Sensitive Assets & Privacy Requirements

1. **`PRIV-01` — Credentials, API keys, cookies, signing keys:** OS vault / DPAPI references only; zero plaintext in Git, logs, checkpoints, or model prompts.
2. **`PRIV-02` — Personal assistant memory, email, browser sessions:** Local-first encrypted/access-controlled storage; never uploaded to cloud models or shared across mesh peers without explicit scoped consent.
3. **`PRIV-03` — Host files outside selected workspace:** Denied by default.
4. **`PRIV-04` — Telemetry / diagnostic logs:** Opt-in, sanitized, hash-verified; no raw stdout/stderr with PII committed by default.
5. **`PRIV-05` — Mesh peer artifacts:** Scoped strictly to approved project task; zero cross-project or personal-file visibility; instant revocation.

## 3. Threat Register Summary (`THR-01`–`THR-12`)

Every `boundaries`, `severity`, `security_acceptance_id`, and `privacy_ids` value below matches `docs/security/P006-THREAT-REGISTER.json` 1:1 (enforced by automated reconciliation tests).

| ID | Category | Threat / Misuse Case | Trust Boundaries | Privacy IDs | Severity | Mitigation | Verification ID | Runtime Phase | Owner Acceptance |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `THR-01` | Elevation/Tampering | Indirect prompt injection via email/web/file triggers unauthorized tool call | `TB-1`, `TB-3` | `PRIV-02`, `PRIV-03` | CRITICAL | Treat external content as untrusted data; deterministic kernel denies unapproved tool execution. | `SEC-01` | `P103` | Yes |
| `THR-02` | InfoDisclosure | Secret/token/cookie leakage into Git, logs, checkpoints, or LLM prompts | `TB-5` | `PRIV-01`, `PRIV-04` | CRITICAL | Vault refs only; SECRET regex exclusion; sanitized log hashes; pre-push scanner. | `SEC-02` | `P147` | Yes |
| `THR-03` | Elevation/Tampering | Malicious or buggy worker escapes workspace or writes protected `main` | `TB-4` | `PRIV-03` | CRITICAL | Isolated branches/sandboxes, scoped writes, live quotas, Finalizer-only integration. | `SEC-03` | `P082` | Yes |
| `THR-04` | Spoofing/Tampering | Forged independent review or fabricated `PASS` / weakened test | `TB-7` | `PRIV-04` | HIGH | Controller `plan_key`, `log_hashes`, exact commit check, mandatory human `REVIEW.json`. | `SEC-04` | `P006` | Yes |
| `THR-05` | Elevation | Remote mesh peer attempts arbitrary shell execution or unconsented compute drain | `TB-6` | `PRIV-03`, `PRIV-05` | CRITICAL | Separate device-owner consent, typed task schema, owner reserve, instant revocation. | `SEC-05` | `P124` | Yes |
| `THR-06` | Spoofing/InfoDisclosure | Unauthorized/revoked mesh peer eavesdrops or fetches unrelated artifacts | `TB-6` | `PRIV-05` | HIGH | Encrypted authenticated pairing, per-peer identity, scoped artifacts, handshake revocation. | `SEC-06` | `P124` | Yes |
| `THR-07` | Repudiation/Tampering | Duplicate or unapproved external side effects (email send, purchase, public push) | `TB-7` | `PRIV-02` | HIGH | Explicit approval gate, idempotency keys, audit trail, emergency stop. | `SEC-07` | `P110` | Yes |
| `THR-08` | Tampering | Compromised dependency / supply-chain update or malicious Forge import | `TB-3`, `TB-7` | `PRIV-01`, `PRIV-03` | HIGH | Clean-room P003 baseline; lockfiles, SBOM, secret and license scans prior to reuse. | `SEC-08` | `P147` | Yes |
| `THR-09` | PolicyViolation | Automated CAPTCHA/MFA bypass or quota-evasion account rotation | `TB-1`, `TB-2` | `PRIV-01` | HIGH | Forbidden by P001/P006 contracts; pause safely for human action or authorized model. | `SEC-09` | `P103` | Yes |
| `THR-10` | DenialOfService | Sandbox/model cache exhausts Baymax low free disk (`30.11 GiB`) or RAM (`0.87 GiB` snapshot) | `TB-4` | `PRIV-03` | HIGH | Live free RAM/disk preflight against owner reserve; bounded retries; emergency stop. | `SEC-10` | `P008` | Yes |
| `THR-11` | Tampering | Corrupted checkpoint or stale plan causes unsafe replay after crash | `TB-3` | `PRIV-04` | MEDIUM | Hash-checked checkpoints, lease expiry, `STALE` gate invalidation. | `SEC-11` | `P110` | Yes |
| `THR-12` | InfoDisclosure | PII/hostnames/local paths accidentally committed in diagnostics/reports | `TB-5` | `PRIV-04` | MEDIUM | Sanitized templates and automated checks blocking hostnames, keys, and local user-home paths. | `SEC-12` | `P006` | Yes |

## 4. Design-Stage Evidence vs Future Runtime Verification

- **What `P006` automated tests prove today (`DESIGN_STAGE_STATIC_VALIDATION`):** Schema validity, unique IDs, valid severities/statuses, 1:1 boundary/privacy/table reconciliation with `P004`, negative validator rejection rules, and absence of secrets/private keys/local user-home paths in `P006` documents.
- **What `P006` does NOT prove yet (`RUNTIME_SECURITY_VERIFICATION_DEFERRED`):** Live enforcement of prompt-injection containment (`P103`), vault/secret isolation (`P147`), sandbox escape prevention (`P082`), encrypted mesh pairing and revocation (`P124`), idempotent side effects (`P110`), or live disk/RAM preflight checks (`P008`).
- **Residual risk rule:** All 12 residual risks remain `OPEN_DESIGN_STAGE_PENDING_IMPLEMENTATION_AND_OWNER_REVIEW` until their mitigation is implemented, runtime-tested in the designated phase, **and** explicitly accepted by risk owner **Aditya Kumar Sharma**.

## 5. Independent Review & Rollback Note

- **AI-assisted review is NOT independent human approval.** `P006` remains in controller state **`REVIEW`** until a genuine independent human reviewer inspects the revised attempt and records `REVIEW.json`.
- **Rollback:** `git revert <commit>`. Zero runtime code or external services modified.

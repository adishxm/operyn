# P006 — Threat Model, Privacy Requirements and Risk Register

- **Phase:** P006 (**Independent review: REQUIRED**)
- **Founder / Risk owner:** Aditya Kumar Sharma
- **Date:** 2026-12-23
- **Threat register JSON:** `docs/security/P006-THREAT-REGISTER.json`
- **Contract reference:** `.brain/.contracts/P006-SECURITY-BASELINE.json`
- **Decision record:** `.brain/.decisions/ADR-0006-P006-THREAT-MODEL-AND-PRIVACY-POSTURE.md`

## 1. Trust & Attack-Surface Diagram

```mermaid
flowchart TD
    ADV_WEB["Adversary: Malicious Web/Email/File (Prompt Injection)"] -->|TB-1| PA["Personal Assistant"]
    ADV_LLM["Adversary: Hallucinated / Hijacked Tool Proposal"] -->|TB-2| KRN["Deterministic Policy Kernel"]
    ADV_WRK["Adversary: Malicious/Buggy Worker Process"] -->|TB-4| SBX["Isolated Sandbox / Branch"]
    ADV_NET["Adversary: Rogue / Revoked Mesh Peer"] -->|TB-6| SCH["Scheduler + Auth Gate"]
    ADV_SC["Adversary: Compromised Dependency / Repo"] --> VER["Verification + SBOM / Secret Scan"]
    PA --> KRN
    KRN --> SBX
    KRN -.vault refs only TB-5.-> VLT["OS Vault / DPAPI"]
    SCH --> KRN
    VER -->|TB-7 human approval| EXT["External Side Effects / Push / Release"]
```

## 2. Sensitive Assets & Privacy Requirements

1. **Credentials, API keys, cookies, signing keys:** OS vault / DPAPI references only (`PRIV-01`); zero plaintext in Git, logs, checkpoints, or model prompts.
2. **Personal assistant memory, email, browser sessions:** Local-first encrypted/access-controlled storage (`PRIV-02`); never uploaded to cloud models or shared across mesh peers without explicit scoped consent.
3. **Host files outside selected workspace:** Denied by default (`PRIV-03`).
4. **Telemetry / diagnostic logs:** Opt-in, sanitized, hash-verified (`PRIV-04`); no raw stdout/stderr with PII committed by default.
5. **Mesh peer artifacts:** Scoped strictly to approved project task (`PRIV-05`); zero cross-project or personal-file visibility; instant revocation.

## 3. Threat Register Summary (`THR-01`–`THR-12`)

| ID | Category | Threat / Misuse Case | Trust Boundary | Severity | Mitigation | Verification ID | Owner Acceptance Required |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `THR-01` | Tampering / Elevation | Indirect prompt injection via email/web/file triggers unauthorized tool call | `TB-1`, `TB-3` | CRITICAL | Treat external content as untrusted data; deterministic policy gate blocks tool calls absent explicit scope & approval | `SEC-01` | Yes (residual risk) |
| `THR-02` | Info Disclosure | Secret/token/cookie leakage into Git, logs, checkpoints, or LLM prompts | `TB-5` | CRITICAL | OS vault refs only; secret pattern exclusion; sanitized log hashes; pre-push scanner | `SEC-02` | Yes |
| `THR-03` | Elevation / Tampering | Malicious or buggy worker escapes workspace or writes protected `main` | `TB-4` | CRITICAL | Branch isolation; scoped filesystem/network limits; live RAM/disk preflight; Finalizer-only integration | `SEC-03` | Yes |
| `THR-04` | Spoofing / Tampering | Forged independent review or fabricated `PASS` / weakened test | `TB-7` | HIGH | Controller enforces `plan_key`, `log_hashes`, exact commit bytes, `REVIEW.json` human sign-off; no self-approval | `SEC-04` | Yes |
| `THR-05` | Elevation | Remote mesh peer attempts arbitrary shell execution or unconsented compute drain | `TB-6` | CRITICAL | Separate per-device consent; typed task schema (no remote shell); owner reserve; instant revocation | `SEC-05` | Yes |
| `THR-06` | Spoofing / Info Disclosure | Unauthorized/revoked mesh peer eavesdrops or fetches unrelated artifacts | `TB-6` | HIGH | Encrypted authenticated pairing; per-peer identity; scoped artifact visibility; revocation check per handshake | `SEC-06` | Yes |
| `THR-07` | Repudiation / Tampering | Duplicate or unapproved external side effects (email send, purchase, public push) | `TB-7` | HIGH | Explicit approval gate; idempotency keys; audit trail; emergency stop | `SEC-07` | Yes |
| `THR-08` | Tampering | Compromised dependency / supply-chain update or malicious Forge import | `TB-3`, `TB-7` | HIGH | Clean-room P003 baseline; lockfiles/SBOM/license & secret scan before importing external code | `SEC-08` | Yes |
| `THR-09` | Policy Violation | Automated CAPTCHA/MFA bypass or quota-evasion account rotation | `TB-1`, `TB-2` | HIGH | Explicitly forbidden by contract; pause for human completion / honest `PAUSED` state | `SEC-09` | Yes |
| `THR-10` | Denial of Service | Sandbox/model cache exhausts Baymax low free disk (`30.11 GiB`) or RAM (`0.87 GiB` snapshot) | `TB-4` | HIGH | Live free-RAM/disk admission checks; owner reserve; bounded retries; emergency stop | `SEC-10` | Yes |
| `THR-11` | Tampering | Corrupted checkpoint or stale plan causes unsafe replay after crash | `TB-3` | MEDIUM | Hash-checked checkpoints, lease expiry, `STALE` detection in `brain.py` | `SEC-11` | Yes |
| `THR-12` | Info Disclosure | PII/hostnames/local paths accidentally committed in diagnostics/reports | `TB-5` | MEDIUM | Sanitized templates; automated tests rejecting `hostname`, private keys, and local user-home paths | `SEC-12` | Yes |

## 4. Residual Risk & Owner Acceptance Rule

All `CRITICAL` and `HIGH` residual risks require **explicit owner risk acceptance** recorded by **Aditya Kumar Sharma** (never assumed by an agent). Automated tests verify schema integrity, mitigation traceability, and negative cases — **independent human review (`REVIEW.json`) is mandatory to finalize `P006`**.

## 5. Rollback & Recovery Note

`P006` introduces threat-model documentation, JSON register, security contract, `ADR-0006`, handoff records, and validation tests only. Rollback via `git revert <commit>`.

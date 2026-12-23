# Operyn Elite

**Desktop-first, Windows-first, local-first (cloud optional) personal assistant and multi-agent software-building workbench.**

- **Founder:** Aditya Kumar Sharma
- **Historical name:** Forge (reported prototype; not yet independently audited — scheduled for `P003`)
- **Repository:** https://github.com/adishxm/operyn
- **Roadmap baseline:** `P001`–`P156` (needs-based, evidence-gated — *not an MVP promise*)

## Current Status

This repository currently contains the **`.brain` governance controller**, verified product/platform planning artifacts, scope contracts, architecture decision records, and executable phase-verification suites. **Product application code has not started yet** (stack selection occurs in `P004`, feasibility spikes in `P008`–`P012`, desktop shell in `P013`–`P019`).

Run the controller locally to inspect live gate state:

```bash
python .brain/brain.py validate
python .brain/brain.py status
python .brain/brain.py next
```

## Key Artifacts

- **Governance & loop contract**
  - [START-HERE.md](.brain/START-HERE.md) · [PROJECT.md](.brain/PROJECT.md) · [REQUIREMENTS.md](.brain/REQUIREMENTS.md) · [ARCHITECTURE.md](.brain/ARCHITECTURE.md) · [SECURITY.md](.brain/SECURITY.md) · [TESTING.md](.brain/TESTING.md) · [OPERYN-LOOP.md](.brain/OPERYN-LOOP.md)
- **P001 — Product Vision, Use Cases & Success Criteria**
  - [Product Charter](docs/product/P001-PRODUCT-CHARTER.md)
  - [Use-Case Journeys & Success Metrics](docs/product/P001-USE-CASES-AND-METRICS.md)
  - [Requirements Traceability Matrix](docs/product/P001-REQUIREMENTS-TRACEABILITY.json)
  - [Scope Contract](.brain/.contracts/P001-PRODUCT-SCOPE.json) · [ADR-0001](.brain/.decisions/ADR-0001-P001-PRODUCT-SCOPE-BASELINE.md)
- **P002 — Desktop-First Scope, Target OS & Hardware Baseline**
  - [Platform Decision Record](docs/platform/P002-PLATFORM-DECISION-RECORD.md)
  - [Capability & Requirements Matrix](docs/platform/P002-CAPABILITY-AND-REQUIREMENTS-MATRIX.md)
  - [Measured Hardware Baseline](docs/platform/P002-HARDWARE-BASELINE.json)
  - [Platform Contract](.brain/.contracts/P002-PLATFORM-BASELINE.json) · [ADR-0002](.brain/.decisions/ADR-0002-P002-PLATFORM-AND-HARDWARE-BASELINE.md)

## Repository Layout

```text
.brain/                  Phase plans, acceptance contracts, reports, ADRs, controller (brain.py)
  .contracts/            Versioned scope and platform boundary contracts
  .decisions/            Architecture and scope decision records (ADRs)
  .phases/P001-P156/     Plans, acceptance criteria, dependencies, tasks, test manifests
  .report/P001-P156/     Immutable attempt evidence, reports, and finalization receipts
docs/product/            P001 product charter, use cases, metrics, traceability JSON
docs/platform/           P002 platform decision record, capability matrix, hardware snapshot
tests/phases/            Executable verification suites executed by brain.py
```

## Core Principles & Non-Goals

- **No separate mandatory web app:** UI runs inside the native Windows desktop shell.
- **CPU-only fallback required:** GPU (e.g., RTX 4050 6 GB VRAM) accelerates compatible workloads only; it is not an OS and separate machines' GPUs are not fused.
- **No unverified claims:** No unlimited tokens, quota evasion, frontier-model training, CAPTCHA/MFA bypass, unconsented device sharing, arbitrary remote shell, or fake PASS results.
- **Security & authority boundaries:** Never commit secrets, credentials, cookies, private keys, or PII. External side effects, device compute sharing, and public releases require explicit owner consent.

## Verification

Each phase defines executable checks in `.brain/.phases/Pxxx/TESTS.json` and is verified through:

```bash
python .brain/brain.py check P001
python .brain/brain.py check P002
```

Accepted phases require real passing assertions, completed factual attempt reports, exact-byte Git commits, and independent review where mandated by `PHASE-INDEX.json`.

# ADR-0003 — P003 Clean-Room Build Decision (Forge Source Unavailable)

- **Date:** 2026-12-23
- **Status:** Accepted for P003 baseline (amendable if authorized Forge source is supplied later)
- **Phase:** P003
- **Founder / Decision owner:** Aditya Kumar Sharma
- **Impacted phases:** P004–P156
- **Evidence:** `docs/product/P003-FORGE-AUDIT-REPORT.md`, `docs/product/P003-FORGE-AUDIT.json`, `.brain/.contracts/P003-CLEAN-ROOM-BASELINE.json`

## Context
`P001` and `PROJECT.md` reference historical prototype "Forge" as reported and not independently audited. In authorized checks during `P003`, no Forge source exists in the `operyn` workspace or among public repositories under `adishxm`. Private repositories and external local directories were intentionally not probed.

## Decision
Proceed with a **clean-room build** (`CLEAN_ROOM_BUILD`) grounded in `P001`–`P002` contracts, with **zero** unaudited Forge code or dependencies imported. Establish a formal re-entry amendment procedure if the founder later authorizes access to an original Forge archive/repository.

## Alternatives Considered
- **Block entire roadmap awaiting unlocated Forge source:** Rejected; `P003-A2` explicitly defines the clean-room fallback route when originals are inaccessible.
- **Inspect or copy unrelated `adishxm` public repos as Forge:** Rejected; violates provenance honesty and explicit founder authorization.
- **Probe outside workspace / local drives:** Rejected; violates workspace and security boundaries.

## Consequences & Rollback
Downstream phases build cleanly from scratch with zero inherited technical debt or license ambiguity. Rollback via `git revert <commit>`.

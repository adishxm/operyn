# ADR-0001 — P001 Product Scope Baseline

- **Date:** 2026-12-23
- **Status:** Accepted for P001 baseline (revisit only via reviewed ADR + dependency revalidation)
- **Phase:** P001
- **Founder / Decision owner:** Aditya Kumar Sharma
- **Impacted phases:** P002–P156
- **Evidence:** `docs/product/P001-PRODUCT-CHARTER.md`, `docs/product/P001-USE-CASES-AND-METRICS.md`, `docs/product/P001-REQUIREMENTS-TRACEABILITY.json`, `.brain/.contracts/P001-PRODUCT-SCOPE.json`

## Context
Operyn Elite begins from a 156-phase governance scaffold with zero product code, an unaudited historical Forge prototype reference, user-reported Baymax hardware specs, and an unverified GitHub remote (`adishxm/operyn`). Downstream phases require an unambiguous, contradiction-free scope baseline and measurable acceptance outcomes before selecting a stack (`P004`) or running feasibility spikes (`P008`–`P012`).

## Decision
1. Lock **desktop-first, Windows-first, local-first (cloud optional)** as the product posture, with no separate mandatory web app.
2. Treat `R01`–`R15` as the canonical v1 requirement set mapped to 5 personas (`PER-01`–`PER-05`), 10 use-case journeys (`UC-01`–`UC-10`), and 15 measurable success metrics (`M-01`–`M-15`).
3. Explicitly record **forbidden claims** (unlimited tokens, quota evasion, fused GPUs, GPU as OS, frontier model training, CAPTCHA/MFA bypass, unconsented compute sharing, arbitrary remote shell, fake PASS) inside `.brain/.contracts/P001-PRODUCT-SCOPE.json`.
4. Classify all unverified assumptions (`ASM-01`–`ASM-05`) honestly and defer resolution to their designated audit/spike phases (`P003`, `P005`, `P008`, `P009`, `P012`, `P060`).
5. Do not pick a runtime tech stack in `P001` (reserved for `P004`).

## Alternatives Considered
- **Web-first SaaS shell:** Rejected; conflicts with `PROJECT.md` and `R01` desktop-first, local-first founder intent.
- **MVP-only scope dropping mesh/assistant/virtualization:** Rejected; `PROJECT.md` requires keeping Elite as the honest complete roadmap while delivering in validated increments.
- **Assuming Forge prototype / Baymax capacity / token savings upfront:** Rejected; contradicts `R15` and `TESTING.md` evidence-first rules.

## Consequences & Rollback
Downstream phases reference `P001-PRODUCT-SCOPE.json` and cannot introduce contradictory claims without an approved ADR amending `P001` and revalidating impacted phases. Rollback requires only reverting the P001 git commit(s); no runtime or external state is modified.

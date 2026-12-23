# P007 — Release Strategy, Test Strategy and Evidence Standards | Attempt `20261223T192246581212Z`

- **Automated outcome:** `TEST_PASS` (`DESIGN_STAGE_STATIC_VALIDATION`)
- **Controller state:** **`REVIEW`** (left unfinalized awaiting **mandatory human independent review**; NO `REVIEW.json` created)
- **Plan key:** `f4dcf7ce0260487efe873136543a6ed227be71b9d74a87efce52605a0359bebe`
- **Manifest file count:** `839`
- **Independent review required:** **`true`**
- **Preserved failed prior attempt:** `20261223T192200841900Z`

## Deliverables

- `docs/governance/P007-TEST-STRATEGY-AND-RELEASE-POLICY.md` — 7 test layers (`L1-STATIC`–`L7-UI-SMOKE`), build reproducibility & provenance rules, release-gate Mermaid diagram, 6 automatic no-go criteria (`NG-01`–`NG-06`), and rollback flow.
- `docs/governance/P007-RELEASE-AND-TEST-MATRIX.json` — maps all 11 high-risk requirements (`R02`, `R04`, `R05`, `R06`, `R08`, `R09`, `R10`, `R11`, `R12`, `R14`, `R15`) and all 12 `P006` security IDs (`SEC-01`–`SEC-12`) to deterministic positive and negative tests.
- `docs/governance/P007-EVIDENCE-TEMPLATE.md` — reusable sanitized attempt-report template.
- `.brain/.contracts/P007-RELEASE-EVIDENCE-STANDARD.json` (`status: PENDING_INDEPENDENT_REVIEW`) & `.brain/.decisions/ADR-0007-P007-RELEASE-AND-EVIDENCE-STANDARDS.md`.
- `.brain/.worker/P007/P007-W1.md`..`P007-W4.md` & `.brain/.finalizer/P007/INTEGRATION.md`.
- `tests/phases/P007/test_p007_release_policy.py` & `.brain/.phases/P007/TESTS.json`.

## Verification Commands & Evidence Hashes

- `p007-release-and-test-policy`: exit `0`, `testsRun=9 failures=0 errors=0 skipped=0` (1.424s), log `sha256:ef06d85c0257d167efde0098e735214f7dee89b0cbda15f43dc03727491d67f0`.
- `p005-regression-check`: exit `0`, `testsRun=7 failures=0 errors=0 skipped=0`, log `sha256:cf0229699b77efc01a266bd295186a4fb83c78a72a0d4780dee5b9fd16b90621`.

## Semantic Acceptance Results

- **P007-A1 (PASS):** Policy, Mermaid release flow, matrix JSON, evidence template, contract, ADR-0007, and handoff records exist, UTF-8 LF, cross-referenced.
- **P007-A2 (PASS):** Every high-risk requirement and `SEC-01`–`SEC-12` mapped to deterministic positive and negative tests across valid layers and phases; rollback and review flows documented.
- **P007-A3 (PASS):** Negative checks reject missing high-risk requirement, empty negative test, uncovered `SEC-01`, and wrong provenance; zero private keys or local user-home paths; live P006 register/reconciliation check + P005 governance check + `brain.py validate` pass with zero skips.
- **P007-A4 (BLOCKED — AWAITING `REVIEW.json`):** Automated evidence recorded; genuine independent human reviewer must inspect attempt `20261223T192246581212Z` before `finalize P007`.

## Repair History

- **Attempt `20261223T192200841900Z` (preserved verbatim):** `p006-regression-check` failed because finalized `test_p006_threat_model.py` asserted absence of `REVIEW.json` (which now legitimately exists after `P006` finalized). Rather than modifying `P006`'s finalized manifest (which would turn `P006` `STALE`), P007 now invokes `test_p006_threat_model.validate_register` directly on the live `P006` register/contract/Markdown, and guards its own `test_no_review_json_fabricated` on absence of `P007/FINALIZED.json`.

## Rollback

`git revert <commit>`. Zero runtime code or external services modified.

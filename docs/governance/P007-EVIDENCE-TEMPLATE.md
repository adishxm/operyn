# `<Pxxx>` — `<Phase Title>` | Attempt `<YYYYMMDDTHHMMSSffffffZ>`

- **Automated outcome:** `<TEST_PASS | FAIL>`
- **Evidence stage:** `<DESIGN_STAGE_STATIC_VALIDATION | RUNTIME_VERIFICATION | HARDWARE_PILOT>`
- **Plan key:** `<sha256>`
- **Manifest file count:** `<int>`
- **Independent review required:** `<true | false>`
- **Prior preserved attempts:** `<none | attempt IDs>`

## Scope & Deliverables
- `<path>` — `<concise factual purpose>`

## Verification Commands & Redacted Evidence
| Check ID | Argv | CWD | Criteria | Exit Code | Counts & Hashes |
| --- | --- | --- | --- | --- | --- |
| `<id>` | `["..."]` | `.` | `Pxxx-A1` | `<0>` | `testsRun=N failures=0 errors=0 skipped=0`, stdout/stderr/log `sha256:...` |

## Semantic Acceptance Results
- **Pxxx-A1:** `<PASS | FAIL | BLOCKED>` — `<factual evidence>`
- **Pxxx-A2:** `<PASS | FAIL | BLOCKED>` — `<factual evidence>`
- **Pxxx-A3:** `<PASS | FAIL | BLOCKED>` — `<factual evidence>`
- **Pxxx-A4:** `<READY FOR FINALIZE | REVIEW | BLOCKED>` — `<commit/review status>`

## Repair History, Residual Risks & Blockers
- **Repair cycles:** `<int>` — `<root cause & fix, never weaken tests>`
- **Blockers / owner decisions:** `<none | exact blocker & resumption condition>`
- **Rollback / recovery:** `<exact revert/restore procedure>`

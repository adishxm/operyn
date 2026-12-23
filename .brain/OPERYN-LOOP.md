# OPERYN-LOOP — reusable coding-agent execution contract
Invoke in Antigravity by opening/dragging this file into the chat and saying: **Start Operyn Loop. Resume from the last verified checkpoint, and continue eligible phases until I ask you to stop or you hit a genuine blocker.**
This is an agent-readable loop contract, not a background daemon. The coding agent must actively run it in its session and obey its permissions, user stop and tool quota. No automatic consumer account rotation or unbounded autonomous external side effects.

## Governance Modes (ADR-0008)
- **`strict`:** Every `requires_independent_review: true` phase stops in `REVIEW` before downstream phases unlock.
- **`provisional_solo_dev`** (configured in `.brain/GOVERNANCE-MODE.json`, authorized by founder Aditya Kumar Sharma):
  - Non-hard-gate phases requiring independent review transition to **`TEST_PASS_REVIEW_PENDING`** (NOT `PASS`) after passing checks and factual `REPORT.md`.
  - Reversible local development phases may proceed against `TEST_PASS_REVIEW_PENDING` prerequisites.
  - All pending reviews are tracked in `.brain/REVIEW-QUEUE.json` and `.brain/REVIEW-QUEUE.md` grouped into milestone batches (`B1`–`B7`).
  - If an upstream `REVIEW.json` records `REJECTED` or `CHANGES_REQUESTED`, its state becomes `REVIEW_REJECTED` and all dependent downstream phases immediately revert to `LOCKED` until fixed and re-tested.
  - **Hard boundaries are NEVER deferred:** `P140`–`P147`, `P151`, `P152`, `P155`, `P156` remain strict `REVIEW` gates. Real secrets, real accounts/email, external communications, financial actions, unrestricted host execution, remote device sharing, and public/production release are built only in isolated fixtures/simulations until reviewed and owner-consented.
  - **`brain.py finalize`** still refuses to mark any `requires_independent_review: true` phase as `PASS` without a valid `"decision": "APPROVED"` `REVIEW.json`.
  - **`brain.py release-check`** blocks release unless ALL 156 phases are final `PASS`.

## Resume algorithm
1. Open the project root. Run `python .brain/brain.py validate`, `python .brain/brain.py status`, and `python .brain/brain.py next`.
2. Select the next eligible phase (`READY`, `FAIL`, `STALE`, or `TEST_PASS`) and read its `PLAN.md`, `ACCEPTANCE.yaml`, `DEPENDENCIES.json`, and `TASKS.yaml`.
3. IMPLEMENT: create real code/artifacts + real tests covering A1–A3; fill `TESTS.json` with direct argv commands.
4. TEST: `python .brain/brain.py check <phase>`. Fix actual failures with bounded retries (default 3 without progress → record `BLOCKED`). Preserve every prior attempt.
5. REPORT & COMMIT: write factual `<attempt>/REPORT.md`. Commit exact tested files and safe evidence.
   - Standard phase (`requires_independent_review: false`): run `python .brain/brain.py finalize <phase> --commit <sha>`, commit `FINALIZED.json` separately.
   - Review-required phase in `provisional_solo_dev` (non-hard-gate): leave unfinalized as **`TEST_PASS_REVIEW_PENDING`**, update `.brain/REVIEW-QUEUE.json` and `.brain/REVIEW-QUEUE.md`, commit cleanly, and continue to the next eligible local phase.
   - Hard-gate phase or `strict` mode: stop at **`REVIEW`** and await genuine human `REVIEW.json`.
6. Push only to verified authorized remote/branch (`https://github.com/adishxm/operyn.git`, `main`), scanning for secrets/PII first.
7. STOP immediately on user request, quota exhaustion, hard-gate review boundary, unavailable required hardware/credentials, or retry ceiling.

## Commands
python .brain/brain.py validate
python .brain/brain.py status
python .brain/brain.py next
python .brain/brain.py check P008
python .brain/brain.py finalize P008 --commit <tested-commit>
python .brain/brain.py review-queue
python .brain/brain.py release-check

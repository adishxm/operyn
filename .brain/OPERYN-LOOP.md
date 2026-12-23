# OPERYN-LOOP — reusable coding-agent execution contract
Invoke in Antigravity by opening/dragging this file into the chat and saying: **Start Operyn Loop. Resume from the last verified checkpoint, and continue eligible phases until I ask you to stop or you hit a genuine blocker.**
This is an agent-readable loop contract, not a background daemon. The coding agent must actively run it in its session and obey its permissions, user stop and tool quota. No automatic consumer account rotation or unbounded autonomous external side effects.

## Resume algorithm
1. Open the existing project root. Read README, PROJECT, REQUIREMENTS, ARCHITECTURE, SECURITY, TESTING, PHASE-INDEX, latest reports/decisions and workspace Git status. Preserve uncommitted changes. Run `python .brain/brain.py validate`, then `python .brain/brain.py status` and `python .brain/brain.py next`. If P001–P006 are accepted, P007 is eligible; do not redo passed tasks unless evidence is stale or impacted.
2. Select the next READY phase and read its complete PLAN, ACCEPTANCE, DEPENDENCIES and TASKS. Confirm prerequisites on actual evidence. Scope the work, establish file ownership, branch and interface boundaries. Update assignments; use independent workers only when safe and supported. Do not invent a required framework or bypass the phase design.
3. IMPLEMENT: create/edit real project code or planning artifacts; add actual tests for every required criterion. Do not replace code with a description. Fill phase TESTS.json with actual argv commands, bounded timeout, and criterion mapping. Validate inputs, dependencies, permissions and actual test assertions; never use no-op commands as evidence.
4. TEST: `python .brain/brain.py check P007` (substitute selected ID). Inspect real log results, test counts and outcomes, semantic correctness and integration. Fix actual failures then run a fresh attempt. Default 3 repair cycles without meaningful improvement: record BLOCKED with the obstacle; ask for required input. Keep earlier failing attempts.
5. FINALIZE: after tests pass, inspect evidence and write the attempt REPORT.md with specific outcome, exact commands, results, unresolved issues, tested-file manifest and rollback. For independent review, request a real reviewer; wait for their decision. A reviewer records factual decision in the attempt REVIEW.json; do not make one yourself. When mandatory human/live-device/access acceptance is absent, pause or prepare only permitted independent work; do not fake it.
6. Version control: check staged files for secrets/sensitive logs and scope. Commit exact tested files and safe report. Use `python .brain/brain.py finalize <phase> --commit <sha>` after checking the commit. Save finalization receipt in .report; commit the receipt separately (no self-reference). Push only to verified authorized remote/branch with applicable approvals/protection; record push outcome in report and do not claim a push on failure. No public deployment or protected-main merge by default.
7. Re-run status, inspect next eligible phase, continue code -> test -> verify -> report -> commit -> authorized push. The baseline chain is deliberately conservative. Do not unlock downstream work via manual status edits.
8. STOP immediately on the user's request; save current checkpoint and report. Also pause at genuinely missing approvals, hardware, credentials, quota, unsafe state, failed bounded repair, or when no eligible phase remains. Report exact blocker and what is needed. For an unavailable push that does not affect local dependencies, record it honestly and continue locally only if user scope and gates allow.

## Commands
python .brain/brain.py validate
python .brain/brain.py status
python .brain/brain.py next
python .brain/brain.py check P001
python .brain/brain.py finalize P001 --commit <tested-commit>

Python only runs defined tests and verifies saved evidence; **the agent writes code**. Do not fabricate test commands/results or reviewer approval.

# P008 — Windows Virtualization and Lightweight Sandbox Feasibility Spike | Attempt `20261223T203723336450Z`

- **Automated outcome:** `TEST_PASS` (provisional ancestor `P007` = `TEST_PASS_REVIEW_PENDING`)
- **Measured host:** Windows 11 Home Single Language (Build `26300`), Hyper-V unavailable, WSL/Docker not installed.

## Deliverables & Results

- `src/operyn/spikes/p008_sandbox.py` — `ScopedProcessSandbox` (CPU-only, stripped env, scoped path enforcement, timeout kill, cleanup, live disk admission check).
- `docs/spikes/P008-WINDOWS-SANDBOX-FEASIBILITY.md` — backend comparison matrix noting explicit OS limitation (**not** a kernel-grade VM boundary).
- `tests/phases/P008/test_p008_sandbox.py` — exit `0` (`4/4` tests passed, `0` skipped; measured benign Python subprocess launch/exit `281.96 ms`, out-of-scope host paths denied, timeout kill + teardown verified, live disk admission verified).

## Acceptance & Rollback

- **P008-A1..A3:** `PASS` (dev/tool spike level; kernel isolation deferred to `P073`–`P082` and `P141`).
- **P008-A4:** Exact evidence committed and finalized locally; **provisional dependency note:** upstream `P007` remains `TEST_PASS_REVIEW_PENDING` in `REVIEW-QUEUE.md`.
- **Rollback:** `git revert <commit>`. Ephemeral temp sandboxes clean up on exit.

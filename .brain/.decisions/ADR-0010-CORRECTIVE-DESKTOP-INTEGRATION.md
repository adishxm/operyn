# ADR-0010 — Corrective Desktop Integration & Honest Status Reconciliation

- **Date:** 2026-12-25
- **Status:** Accepted (corrective engineering pass preserving all prior history and `P140`–`P156` locks)
- **Context:** After `60b9832`, owner testing revealed `launch_operyn.bat` opened a minimal 2-label Tkinter window rather than an integrated workbench. Unit-test counts (`122 PASS`, `17 TEST_PASS_REVIEW_PENDING`, `17 LOCKED`) overstated usable product readiness.
- **Decision:**
  1. Do **not** reset history, fabricate reviews, or unlock `P140`–`P156`.
  2. Introduce a typed local application service layer (`src/operyn/app_service.py`) wiring existing `src/operyn/*` packages to durable local SQLite/WAL storage (`%LOCALAPPDATA%\OperynElite` by default, or isolated temp dir for tests).
  3. Build a real, lightweight, dark-themed native Windows multi-view desktop workbench (`src/operyn/desktop/app.py`) launched directly by `src/operyn/desktop/shell.py` and `launch_operyn.bat` with **zero** extra downloads and **zero** separate web service.
  4. Label every non-live subsystem honestly in the UI (`FIXTURE`, `SIMULATION ONLY`, `DISCONNECTED`, `NON-VM SANDBOX`).
  5. Verify with real GUI launch, automated real-widget E2E tests, actual rendered window screenshots, failure/cancel/permission/recovery/restart tests, and updated README.
- **Rollback:** `git revert <commit>`.

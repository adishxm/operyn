# P013 — Native Desktop Shell and Application Build Pipeline | Attempt `20261223T204156438149Z`

- **Automated outcome:** `TEST_PASS` (upstream `P007` remains `TEST_PASS_REVIEW_PENDING`)
- **Decision:** `ADR-0009` — zero-bloat stdlib `tkinter` + `sqlite3` (WAL) baseline shell preserving typed IPC swap boundary for future Tauri 2 upgrade once RAM/disk headroom allows.
- **Deliverables:** `src/operyn/desktop/shell.py`, `scripts/build_desktop.py`, `requirements-lock.txt`, `tests/phases/P013/test_p013_desktop_shell.py`.
- **Verification:** `3/3` tests passing (`0` skips): reproducible SHA-256 build manifest, launch/close/relaunch without external web service, invalid transition rejection.
- **Rollback:** `git revert <commit>`.

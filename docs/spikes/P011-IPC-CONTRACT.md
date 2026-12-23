# P011 — Desktop-to-Local-Runner IPC & Streaming Contract

- **Phase:** P011 | **Date:** 2026-12-24
- **Prototype:** `src/operyn/spikes/p011_ipc_stream.py`
- **Transport:** `127.0.0.1` ephemeral loopback (newline-delimited JSON; zero external interface binding).
- **Auth:** Per-session random token verified with `hmac.compare_digest`; unauthorized clients receive `{"error": "UNAUTHORIZED"}` and immediate disconnect.
- **Stream events:** `CHUNK` (`seq`, `data`), `CANCELLED` (`seq`), `DONE` (`total`). Reconnect supported via `resume_from`.
- **Production upgrade note:** Desktop shell (`P013+`) upgrades this spike to typed Tauri IPC / Windows Named Pipes with ACLs.
- **Rollback:** `git revert <commit>`.

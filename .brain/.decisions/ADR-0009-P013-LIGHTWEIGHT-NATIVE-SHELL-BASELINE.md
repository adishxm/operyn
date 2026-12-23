# ADR-0009 — P013 Lightweight Native Shell Baseline (Zero-Bloat Python/Tkinter)

- **Date:** 2026-12-24 | **Status:** Accepted (provisional dev mode; Tauri 2 upgrade path preserved)
- **Context:** `P004` targeted Tauri 2 + React/TS + Rust. Live `P009` probe measured **93% RAM load (`1097 MiB` free)** and **`32.19 GiB` free disk** on Baymax. Installing/compiling hundreds of `npm` + Cargo Tauri crates risks OOM and multi-GB disk exhaustion.
- **Decision:** Implement the initial runnable native Windows desktop shell using stdlib **`tkinter`** + **`sqlite3` (WAL)** over the typed local IPC boundary (`P011`), keeping **zero external web service** and **zero multi-GB downloads**. Preserve the typed IPC contract so a Tauri 2 + React/TS shell can replace the presentation layer once disk/RAM headroom allows.
- **Rollback:** `git revert <commit>`.

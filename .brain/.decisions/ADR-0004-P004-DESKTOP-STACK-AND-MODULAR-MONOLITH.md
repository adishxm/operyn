# ADR-0004 — P004 Modular Monolith, Desktop Stack & Trust Boundaries

- **Date:** 2026-12-23
- **Status:** Accepted for P004 baseline (subject to spike verification in P008–P012 before P013 build lock)
- **Phase:** P004
- **Founder / Decision owner:** Aditya Kumar Sharma
- **Impacted phases:** P005–P156 (especially P011, P013–P019, P020–P036, P037–P045)
- **Evidence:** `docs/architecture/P004-ARCHITECTURE-AND-TRUST-BOUNDARIES.md`, `docs/architecture/P004-COMPONENT-TOPOLOGY.json`, `.brain/.contracts/P004-ARCHITECTURE-BOUNDARIES.json`

## Context
`P001` locked desktop-first, Windows-first, local-first (no mandatory web app); `P002` measured Baymax (`Intel Core 5 210H`, `15.71 GiB` RAM with `0.87 GiB` free snapshot, `30.11 GiB` free disk, Windows 11 Home, Python `3.10.11`, Node `24.11.0`, Rust `1.96.0`); `P003` selected `CLEAN_ROOM_BUILD`. We now need explicit module boundaries, trust boundaries, and an initial stack selection backed by alternatives.

## Decision
1. **Architecture style:** Modular monolith with bounded adapters and isolated worker execution (prefer simplicity before microservices).
2. **Desktop shell:** **Tauri 2** (native WebView2 on Windows 11) hosting an embedded **React/TypeScript** UI — zero separate mandatory web server.
3. **Kernel, policy, orchestrator, IPC:** **Rust** deterministic host core using typed local IPC.
4. **Transactional runtime state / CCE:** **SQLite (WAL mode)** for live leases, checkpoints, and provenance; Git `.brain/` strictly for versioned plans, reports, contracts, and ADRs.
5. **Secrets:** OS credential store / DPAPI references only; zero plaintext secrets in files, logs, or prompts.
6. **Auxiliary workers:** Optional scoped Python `3.10+` / CLI subprocess adapters behind `TB-3`/`TB-4`.
7. **Deterministic authority:** LLMs only propose; the Rust kernel approves every tool call, write, lease, and external action.

## Alternatives Considered
- **Electron + Node.js:** Rejected for primary shell due to bundled Chromium disk/RAM footprint colliding with measured Baymax `0.87 GiB` free RAM and `30.11 GiB` free disk constraints.
- **WinUI 3 / .NET desktop:** Rejected as default; slower future portability to Linux/macOS mesh peers (`Tier 3`) compared to Tauri 2 + Rust + React/TS.
- **Standalone local/cloud web app:** Rejected; violates `P001` contract (`mandatory_separate_web_app: false`) and `R01`.
- **Microservices mesh from day 1:** Rejected; premature operational overhead before proving vertical slice (`P046`–`P050`).
- **Collaborative Markdown for live multi-user runtime state:** Rejected by `ARCHITECTURE.md` (concurrent corruption risk); reserved for versioned governance only.

## Consequences & Rollback
Leverages tools already installed on Baymax (Rust `1.96.0`, Node `24.11.0`, Python `3.10.11`). WebView2 IPC and runner streaming are verified in `P011` and `P013`. Rollback via `git revert <commit>`.

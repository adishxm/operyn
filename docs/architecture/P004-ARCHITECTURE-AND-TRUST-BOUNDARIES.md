# P004 — Architecture, Trust Boundaries and Technology Decision Records

- **Phase:** P004
- **Founder:** Aditya Kumar Sharma
- **Date:** 2026-12-23
- **Topology spec:** `docs/architecture/P004-COMPONENT-TOPOLOGY.json`
- **Contract reference:** `.brain/.contracts/P004-ARCHITECTURE-BOUNDARIES.json`
- **Stack ADR:** `.brain/.decisions/ADR-0004-P004-DESKTOP-STACK-AND-MODULAR-MONOLITH.md`

## 1. Component Architecture Diagram

```mermaid
flowchart LR
    EXT["External Inputs (Web/Email/Files)"] -->|TB-1 untrusted data| PA["Personal Assistant"]
    UI["Desktop Shell (Tauri 2 + React/TS)"] --> PA
    PA --> KRN["Deterministic Kernel & Policy Engine"]
    KRN -->|TB-3 approved call| PLN["Master Planner"]
    KRN -->|TB-3 leased job| ORCH["Durable Orchestrator"]
    ORCH --> SCH["Resource Scheduler"]
    ORCH --> MR["Model Router & Adapters"]
    MR -->|TB-2 proposal only| KRN
    SCH -->|TB-4 CPU/RAM/disk/GPU quotas| WRK["Scoped Worker / Local Sandbox"]
    WRK --> FIN["Finalizer & Integration"]
    FIN --> VER["Independent Verification & Tests"]
    VER -->|TB-7 explicit gate| DEL["Controlled Delivery / Git Push"]
    CCE["CCE & SQLite/WAL State"] <--> PA
    CCE <--> KRN
    CCE <--> ORCH
    VAULT["Secret Vault (Refs Only)"] -.TB-5 scoped inject.-> MR
    MESH["Elite Mesh Peer (Opt-In Encrypted)"] <-->|TB-6 auth + reserve| SCH
```

## 2. Trust Boundaries

| Boundary | From → To | Enforcement Rule |
| --- | --- | --- |
| `TB-1` | External web/email/files → Personal Assistant | Treated strictly as untrusted data; cannot invoke tools or alter policy directly. |
| `TB-2` | Model Adapters / LLM output → Kernel | Models only propose structured actions; deterministic kernel validates schema, scope, and permission. |
| `TB-3` | Kernel → Planner / Orchestrator / Tools | Least-privilege scoped capability tokens, budgets, leases, and emergency stop enforced deterministically. |
| `TB-4` | Orchestrator / Scheduler → Local Sandbox / Worker | Live free RAM/disk preflight, CPU/storage quotas, optional GPU, isolated workspace, no host escape or `main` write. |
| `TB-5` | Secret Vault & CCE → Runtime Modules | Vault references only; plaintext secrets never enter Git, logs, checkpoints, or model prompts. |
| `TB-6` | Remote Elite Mesh Peer → Local Scheduler | Separate device-owner consent, encrypted authenticated pairing, owner reserve enforced, revocation, zero arbitrary remote shell. |
| `TB-7` | Verified Integration → External Side Effects / Push | Explicit human approval required for outbound sends, purchases, account actions, protected-main merges, and public pushes. |

## 3. Forbidden Bypass Edges

- `external_input -> kernel_policy` (no prompt-injection privilege escalation)
- `model_router -> local_sandbox` (models cannot execute unapproved commands directly)
- `scoped_worker -> protected_main` (only Finalizer + verification + approval may integrate)
- `mesh_peer -> host_shell` (no arbitrary shell execution from remote peers)
- `secret_vault -> model_prompt` (no plaintext secret leakage into LLM context)

## 4. End-to-End Representative Action Trace

**Scenario:** User requests adding a feature to a local workspace.

1. `desktop_ui` sends user prompt to `personal_assistant` (local typed IPC).
2. `personal_assistant` reads scoped context/provenance from `cce_store` (zero secrets).
3. `kernel_policy` authorizes a planning request and routes via `model_router` to an authorized model adapter (`TB-2`).
4. Model returns a **proposed** task breakdown and edit plan; `kernel_policy` validates paths, budgets, and permissions (`TB-3`).
5. `durable_orchestrator` writes a leased job checkpoint in SQLite/WAL and asks `resource_scheduler` to verify live free RAM/disk against owner reserve (`TB-4`).
6. `scoped_worker` executes edits and unit tests inside an isolated branch/workspace (no direct `main` write).
7. `finalizer` inspects diffs, checks file-ownership conflicts, and triggers `verification` (`brain.py check` / test runners).
8. Passing evidence + report present diff and approval gate to `desktop_ui`; `controlled_delivery` commits locally and pushes only if remote and user authorization are confirmed (`TB-7`).

## 5. Rollback & Recovery Note

`P004` defines architecture docs, topology JSON, boundary contract, `ADR-0004`, handoff notes, and validation tests. Zero runtime application code or external services are altered. Rollback via `git revert <commit>`.

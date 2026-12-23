# P008 — Windows Virtualization and Lightweight Sandbox Feasibility Spike

- **Phase:** P008 | **Date:** 2026-12-24
- **Prototype:** `src/operyn/spikes/p008_sandbox.py`
- **Host class:** Windows 11 Home Single Language (Build `26300`), Acer Nitro ANV15-52 (`P002` baseline)

## Feasibility Findings

| Backend Candidate | Status on Baymax | Pros | Cons / Risks | Recommendation |
| --- | --- | --- | --- | --- |
| **Hyper-V / Windows Sandbox** | Unavailable (Home edition) | Kernel VM isolation | Not available on Windows 11 Home | Optional Pro/Ent enhancement only (`P073+`) |
| **WSL2 / Docker Desktop** | Not installed (`wsl`/`docker` absent; ~30 GiB free disk risk) | Strong Linux container ecosystem | Requires manual install, multi-GB disk footprint, RAM overhead | Optional opt-in backend after disk cleanup |
| **Scoped Process Sandbox (CPU-only)** | **Implemented & verified (`p008_sandbox.py`)** | Zero install, ~282 ms Python subprocess launch/exit on Baymax, stripped env, strict path scoping, timeout kill, clean teardown | **Not** a kernel-grade VM boundary against malicious native binaries | **Immediate dev/tool baseline (`P008`–`P072`)**; harden with Windows Job Objects / AppContainer in `P073`–`P082` |

## Security Caveat (Honest Boundary)

`ScopedProcessSandbox` enforces directory-traversal/escape rejection in Python API calls, strips non-essential environment variables, bounds timeouts/output, and cleans temp workspaces. It does **not** confine an arbitrary hostile native executable from calling raw OS APIs — untrusted/adversarial execution requires OS-level isolation (`AppContainer` / `Job Object` / VM) implemented in `P073`–`P082` and adversarially tested in `P141`.

## Rollback

Revert commit (`git revert <commit>`); sandbox workspaces are ephemeral temp folders deleted on exit.

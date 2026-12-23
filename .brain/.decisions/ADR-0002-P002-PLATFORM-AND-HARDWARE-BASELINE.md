# ADR-0002 — P002 Windows-First Platform & Measured Hardware Baseline

- **Date:** 2026-12-23
- **Status:** Accepted for P002 baseline (revisit only via reviewed ADR + dependency revalidation)
- **Phase:** P002
- **Founder / Decision owner:** Aditya Kumar Sharma
- **Impacted phases:** P004, P008, P009, P010, P012, P013–P019, P073–P087, P125–P134
- **Evidence:** `docs/platform/P002-PLATFORM-DECISION-RECORD.md`, `docs/platform/P002-CAPABILITY-AND-REQUIREMENTS-MATRIX.md`, `docs/platform/P002-HARDWARE-BASELINE.json`, `.brain/.contracts/P002-PLATFORM-BASELINE.json`

## Context
`P001` locked desktop-first, Windows-first, local-first scope with user-reported unmeasured Baymax hardware specs. Downstream stack selection (`P004`) and isolation/GPU spikes (`P008`–`P009`) require measured OS edition, CPU/RAM/disk/GPU headroom, and installed toolchain facts rather than assumptions.

## Decision
1. Lock **Windows 11 64-bit** as **Tier 1**, including explicit awareness that the measured baseline host (Baymax, Acer Nitro ANV15-52) runs **Windows 11 Home Single Language** (Build `26300`), which lacks built-in Hyper-V management and Windows Sandbox GUI.
2. Mandate a **CPU-only execution path** for all core product functionality; treat the measured `NVIDIA GeForce RTX 4050 Laptop GPU` (`6141 MiB` VRAM, compute cap `8.9`, driver `610.47`) strictly as an optional acceleration capability.
3. Reaffirm **no mandatory web prototype** or separate web app.
4. Require **live free-RAM and free-disk preflight checks** before launching sandboxes or caching local models, driven by the real probe snapshot showing `0.87 GiB` free RAM and `30.11 GiB` free disk (`6.3%` free on `C:`).
5. Record **WSL** and **Docker** as **not installed** and forbid assuming their preexistence; `P008` owns evaluating isolation options.
6. Use `nvidia-smi` / NVML rather than `Win32_VideoController.AdapterRAM` (which truncates at 4095 MB) for VRAM probes.
7. Keep sustained thermals, max concurrent sandboxes, local-model tok/s, NAT/mesh pilot, and non-Windows OS verification explicitly marked **unmeasured**.

## Alternatives Considered
- **Require Windows 11 Pro + Hyper-V as baseline:** Rejected; excludes the founder's actual measured Home-edition laptop.
- **Assume Docker/WSL2 preinstalled:** Rejected; contradicted by live read-only probe.
- **Build a mandatory web prototype first:** Rejected; contradicts `P001` contract (`P001-PRODUCT-SCOPE.json`) and `R01`.
- **Hardcode static sandbox concurrency from total 16 GB RAM:** Rejected; real free RAM snapshot was `0.87 GiB` under desktop load.

## Consequences & Rollback
Downstream phases must consume `P002-PLATFORM-BASELINE.json` constraints and cannot assume Hyper-V, WSL, Docker, >30 GiB free disk, or GPU availability without live checks. Rollback requires only reverting the P002 commit(s); no host settings, tools, or external state were modified.

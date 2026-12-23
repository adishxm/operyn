# Operyn Elite — Capability & Hardware Requirements Matrix (P002)

Companion to `docs/platform/P002-PLATFORM-DECISION-RECORD.md` and `docs/platform/P002-HARDWARE-BASELINE.json`.

## 1. Capability Matrix Across OS Targets & Execution Modes

| Capability | Windows 11 Home (Tier 1 Measured) | Windows 11 Pro/Ent (Tier 1 Variant) | Windows 10 22H2 (Tier 2 Target) | Linux / macOS (Tier 3 Deferred) | CPU-Only Path |
| --- | --- | --- | --- | --- | --- |
| **Native desktop shell & workbench (`R01`)** | Primary target | Primary target | Target (unmeasured) | Deferred | **YES** (mandatory) |
| **CCE, provenance & checkpoints (`R03`)** | Primary target | Primary target | Target (unmeasured) | Deferred | **YES** (mandatory) |
| **Hosted model adapters (`R04`)** | Primary target | Primary target | Target (unmeasured) | Deferred | **YES** (mandatory) |
| **Local model inference (`R04`)** | Optional; constrained by RAM/VRAM/disk | Optional; constrained by RAM/VRAM/disk | Unmeasured | Deferred | **YES** (slower; small models only) |
| **Multi-agent `.brain` & Finalizer (`R05`–`R07`)** | Primary target | Primary target | Target (unmeasured) | Deferred | **YES** (mandatory) |
| **Isolated local sandbox / VM (`R08`)** | **Constrained:** no built-in Hyper-V; WSL/Docker not yet installed (`P008`) | Hyper-V / WSL2 candidate (`P008`) | Unmeasured | Deferred | **YES** (process/container isolation first) |
| **Optional GPU compute (`R08`, `R12`)** | RTX 4050 6141 MiB CC 8.9 measured | Supported if CUDA GPU present | Unmeasured | Deferred | **N/A** (fallback to CPU required) |
| **Personal assistant, browser & email (`R09`)** | Primary target (policy-gated) | Primary target (policy-gated) | Unmeasured | Deferred | **YES** (mandatory) |
| **Elite Mesh pairing & scheduling (`R11`–`R12`)** | Primary target (spike `P012`) | Primary target (spike `P012`) | Unmeasured | Candidate mesh peer (deferred) | **YES** (mandatory) |
| **Separate mandatory web app** | **NO (excluded)** | **NO (excluded)** | **NO (excluded)** | **NO (excluded)** | **NO (excluded)** |

## 2. Draft Minimum / Baseline / Recommended Hardware Requirements

These figures are an **initial planning draft** grounded in the Baymax probe snapshot and must be refined with measured benchmarks in `P008`–`P009` and `P059`–`P060`.

| Resource | Minimum (CPU-Only Desktop) | Baseline (Baymax Measured Class) | Recommended (Multi-Sandbox / Heavy Local) |
| --- | --- | --- | --- |
| **OS** | Windows 11 64-bit (Home/Pro) | Windows 11 Home Single Language 64-bit (Build 26300) | Windows 11 Pro 64-bit (for optional Hyper-V/WSL2 flexibility) |
| **CPU** | 4 physical cores (x86_64) | 8 cores / 12 logical (Intel Core 5 210H) | 8+ physical cores with hardware virtualization enabled |
| **System RAM** | 8 GB total (>= 2 GB free before jobs) | 16 GB total (`15.71 GiB` visible; **0.87 GiB free snapshot risk**) | 32 GB+ DDR5 (supports concurrent sandboxes + desktop IDE) |
| **Free Disk Space** | 20 GB free SSD (core app + repos, no local LLMs) | 512 GB SSD total (**30.11 GiB free risk** — cleanup/policy needed) | 100 GB+ free NVMe SSD (VM images, caches, optional local models) |
| **GPU / VRAM** | None required (CPU-only path mandatory) | NVIDIA RTX 4050 Laptop GPU, 6141 MiB VRAM, CC 8.9 (optional) | 12 GB+ VRAM discrete GPU (optional; improves local inference only) |
| **Network** | Optional (offline core); broadband for hosted APIs | Wi-Fi/wired (LAN/overlay spike in `P012`) | Wired Ethernet / reliable low-latency LAN for mesh host role |
| **Virtualization Tools** | Not required for CPU-only non-VM tasks | WSL & Docker **not installed**; probe again in `P008` | WSL2 / Hyper-V or verified lightweight sandbox runtime |

## 3. CPU-Only Fallback Guarantee & Owner-Reserve Rules

- If **no discrete GPU** is present, **VRAM is insufficient**, or a driver/runtime is unavailable, Operyn Elite **must** fall back to CPU execution (or hosted authorized model if opted in) with a clear diagnostic — never crash or fabricate GPU acceleration.
- On laptop hosts like Baymax, scheduler admission **must** check **live** free RAM and free disk space against an owner-reserve floor before launching sandboxes, worker builds, or model downloads. Static assumptions (e.g., "16 GB RAM always allows 3 VMs") are prohibited.
- On **Windows 11 Home**, `P008` must validate a sandbox/isolation strategy that does **not** depend on Hyper-V-only Pro/Enterprise features.

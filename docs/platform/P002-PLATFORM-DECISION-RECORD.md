# Operyn Elite — Platform Decision Record (P002)

- **Phase:** P002 — Desktop-First Scope, Target Operating Systems and Hardware Baseline
- **Founder:** Aditya Kumar Sharma
- **Date:** 2026-12-23
- **Contract reference:** `.brain/.contracts/P002-PLATFORM-BASELINE.json`
- **Decision record:** `.brain/.decisions/ADR-0002-P002-PLATFORM-AND-HARDWARE-BASELINE.md`
- **Capability matrix:** `docs/platform/P002-CAPABILITY-AND-REQUIREMENTS-MATRIX.md`
- **Measured hardware snapshot:** `docs/platform/P002-HARDWARE-BASELINE.json`

## 1. Platform Posture Decision

1. **Desktop-first, Windows-first (Tier 1):** Windows 11 64-bit is the primary development, verification, and first-delivery target.
2. **No mandatory web prototype:** No separate hosted or local web application is required to run Operyn Elite. Any web UI technology chosen in `P004` is embedded inside the native desktop shell.
3. **CPU-only baseline path is mandatory:** Every core feature (shell, CCE, orchestration, tests, authorized hosted model calls, lightweight sandboxing) **must** operate on CPU-only hardware. Discrete GPU acceleration (CUDA / RTX 4050) is an **optional capability** for compatible workloads only.
4. **Cross-platform roadmap deferred:** Windows 10 22H2 (64-bit), Linux x86_64/arm64, and macOS (Apple Silicon) are designated future/community or mesh-peer targets, **not** claimed verified until dedicated test hardware and CI gates exist.

## 2. Support Matrix Summary

| Tier | Operating System | Architecture | Role | Verification Status |
| --- | --- | --- | --- | --- |
| **Tier 1** | Windows 11 (Home / Pro / Enterprise) | `x86_64` (64-bit) | Primary desktop host & dev baseline | `MEASURED_ON_BAYMAX_HOME_EDITION` |
| **Tier 2 (Target)** | Windows 10 22H2 | `x86_64` (64-bit) | Secondary desktop compatibility | `UNMEASURED_DEFERRED` |
| **Tier 3 (Mesh / Future)** | Linux (Ubuntu 22.04/24.04 LTS or eq.) | `x86_64` / `arm64` | Optional mesh peer / headless runner | `UNMEASURED_DEFERRED` |
| **Tier 3 (Future)** | macOS 14+ | `arm64` | Deferred desktop & mesh peer | `UNMEASURED_DEFERRED` |
| **Excluded** | Mandatory separate web app / browser SaaS | N/A | Explicitly out of scope (`R01`, `P001`) | `EXCLUDED_BY_CONTRACT` |

## 3. Real Measured Baseline — Baymax (Point-in-Time Snapshot)

Probed read-only on `2026-12-23` (zero hostnames, usernames, serial numbers, or PII recorded). Compared against the user-reported specs from `PROJECT.md`:

| Dimension | User-Reported (`PROJECT.md`) | Measured Probe (`2026-12-23`) | Operational Implication |
| --- | --- | --- | --- |
| **System model** | Baymax | Acer Nitro ANV15-52 | Laptop thermal/power profile; sustained load tests deferred to `P009`. |
| **OS & edition** | Windows-first | Microsoft Windows 11 **Home Single Language**, `10.0.26300` (Build `26300`), 64-bit | **Home edition** lacks built-in Hyper-V management & Windows Sandbox GUI. `P008` must evaluate WSL2/container/process/Job-Object isolation without assuming Hyper-V. |
| **CPU** | Intel Core i5 | `Intel(R) Core(TM) 5 210H`, 8 cores / 12 logical processors, 2200 MHz reported max clock | Solid desktop concurrency; cap parallel worker defaults conservatively below logical count. |
| **Virtualization flag** | Unmeasured | `HypervisorPresent: True`; WMI `VirtualizationFirmwareEnabled: False` (common WMI artifact when hypervisor active) | Must verify actual VT-x / hypervisor availability directly in `P008` before claiming VM support. |
| **RAM** | 16 GB DDR5 | `16,869,351,424` bytes (`15.71 GiB` physical / `16,473,976` KB visible); **`0.87 GiB` free at probe time** | Severe live desktop memory pressure during snapshot. Never hardcode fixed multi-GB sandbox counts; enforce dynamic RAM admission checks & owner reserve. |
| **Storage (`C:`)** | 512 GB SSD | `475.42 GiB` total, **`30.11 GiB` free (6.3%)** | Low disk headroom blocks large VM images or multi-model caches. Preflight disk-space checks required before provisioning sandboxes or local models. |
| **Discrete GPU** | RTX 4050 6 GB VRAM | `NVIDIA GeForce RTX 4050 Laptop GPU`, driver `610.47` (`32.0.16.1047`), **`6141 MiB` total (`5920 MiB` free)**, compute cap `8.9` | Note: WMI `AdapterRAM` truncates at 4095 MB; use `nvidia-smi`/NVML for accurate VRAM probes. 6 GB VRAM fits small quantized local models / compatible inference only, not frontier training. |
| **Integrated GPU** | Not specified | `Intel(R) Graphics`, driver `32.0.101.6874` | Handles display/UI independently of discrete GPU. |
| **Installed toolchain** | Unmeasured | Python `3.10.11`, Node `v24.11.0`, Git `2.51.2.windows.1`, Rust `1.96.0` | Ready for Python/Node/Rust desktop-shell prototyping evaluation in `P004`. |
| **Virtualization tools** | Unmeasured | `WSL`: **not installed**; `Docker`: **not installed** | Confirm prerequisite installation policy and non-Docker fallback path in `P008`. |

## 4. Explicitly Unmeasured Items (Deferred — Do Not Assume)

- **Sustained CPU/GPU thermals & battery throttling** under multi-agent or local-inference load (`P009`).
- **Maximum concurrent local virtual computers / sandboxes** (`P008`, `P073`–`P082`).
- **Actual local model tokens/sec and VRAM headroom** across quantized model sizes (`P009`, `P010`).
- **Cross-network NAT traversal & 5-device mixed-hardware mesh throughput** (`P012`, `P132`–`P134`).
- **Windows 10 / Linux / macOS build & runtime verification** (future dedicated runner phases).

## 5. Rollback & Recovery Note

`P002` adds only repository documentation (`README.md`, `docs/platform/*`), a scope/platform contract, an ADR, worker/finalizer records, and read-only validation tests. It installs no software, modifies no OS/registry/virtualization settings, stores no credentials, and performs no external mutations. Rollback via `git revert <commit>`.

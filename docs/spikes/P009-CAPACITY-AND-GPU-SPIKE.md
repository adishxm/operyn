# P009 — Local CPU/RAM Capacity and RTX 4050 GPU Compatibility Spike

- **Phase:** P009 | **Date:** 2026-12-24
- **Probe implementation:** `src/operyn/spikes/p009_capacity_probe.py`
- **CPU-only guarantee:** `cpu_sha256_bench_ms` and `compute_budget` run with zero GPU dependency; GPU probe degrades cleanly to `CPU_ONLY` if `nvidia-smi` is absent.
- **Hard realism rule:** `validate_workload_request(gpu_only_vm=True)` raises `ValueError` — GPU accelerates compatible workloads only and cannot host a standalone general-purpose VM/OS.
- **Owner-reserve rule:** `compute_budget` subtracts configurable owner reserves (`2048 MiB` RAM, `15 GiB` disk default) from **live** available resources before admitting sandboxes.
- **Rollback:** `git revert <commit>`. Read-only probe with zero system mutations.

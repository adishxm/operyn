"""P083 GPU driver & runtime compatibility validation (reuses P009 live probe)."""
from __future__ import annotations
from operyn.spikes.p009_capacity_probe import probe_gpu

def check_gpu_compatibility(min_compute_cap: float = 7.0) -> dict:
    info = probe_gpu()
    if not info.get("gpu_present"):
        return {"compatible": False, "mode": "CPU_ONLY", "reason": info.get("reason", "no GPU")}
    cc = float(info.get("compute_cap", "0"))
    ok = cc >= min_compute_cap
    return {"compatible": ok, "mode": "GPU_OPTIONAL" if ok else "CPU_ONLY", "name": info["name"], "vram_free_mib": info["vram_free_mib"], "compute_cap": cc}

#!/usr/bin/env python3
"""P009 live CPU/RAM/disk/RTX 4050 probe and conservative resource budget calculator."""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def probe_memory() -> dict:
    if os.name == "nt":
        stat = _MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
        return {
            "total_ram_mib": round(stat.ullTotalPhys / (1024 ** 2), 1),
            "avail_ram_mib": round(stat.ullAvailPhys / (1024 ** 2), 1),
            "memory_load_pct": int(stat.dwMemoryLoad),
        }
    return {"total_ram_mib": 0.0, "avail_ram_mib": 0.0, "memory_load_pct": 0}


def probe_gpu() -> dict:
    smi = shutil.which("nvidia-smi")
    if not smi:
        return {"gpu_present": False, "fallback": "CPU_ONLY", "reason": "nvidia-smi not found"}
    try:
        proc = subprocess.run(
            [smi, "--query-gpu=name,driver_version,memory.total,memory.free,memory.used,temperature.gpu,compute_cap",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, shell=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {"gpu_present": False, "fallback": "CPU_ONLY", "reason": "nvidia-smi failed"}
        parts = [x.strip() for x in proc.stdout.strip().splitlines()[0].split(",")]
        return {
            "gpu_present": True,
            "name": parts[0],
            "driver_version": parts[1],
            "vram_total_mib": int(float(parts[2])),
            "vram_free_mib": int(float(parts[3])),
            "vram_used_mib": int(float(parts[4])),
            "temperature_c": int(float(parts[5])),
            "compute_cap": parts[6],
            "supports_standalone_general_purpose_vm": False,
            "fallback": "CPU_ONLY",
        }
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError) as e:
        return {"gpu_present": False, "fallback": "CPU_ONLY", "reason": type(e).__name__}


def cpu_microbench_ms(iterations: int = 25000) -> float:
    start = time.perf_counter()
    h = b"operyn-p009"
    for _ in range(iterations):
        h = hashlib.sha256(h).digest()
    return round((time.perf_counter() - start) * 1000.0, 2)


def compute_budget(mem: dict, free_disk_gb: float, owner_ram_reserve_mib: float = 2048.0, owner_disk_reserve_gb: float = 15.0) -> dict:
    usable_ram = max(0.0, round(mem.get("avail_ram_mib", 0.0) - owner_ram_reserve_mib, 1))
    usable_disk = max(0.0, round(free_disk_gb - owner_disk_reserve_gb, 2))
    return {
        "usable_ram_mib": usable_ram,
        "usable_disk_gb": usable_disk,
        "owner_ram_reserve_mib": owner_ram_reserve_mib,
        "owner_disk_reserve_gb": owner_disk_reserve_gb,
        "max_1gb_sandboxes_now": int(usable_ram // 1024),
        "gpu_alone_can_host_vm": False,
    }


def validate_workload_request(gpu_only_vm: bool = False, requested_ram_mib: float = 0.0, budget: dict | None = None) -> None:
    if gpu_only_vm:
        raise ValueError("Rejected: GPU accelerates compatible compute workloads only; cannot host a standalone general-purpose VM/OS.")
    if budget is not None and requested_ram_mib > budget["usable_ram_mib"]:
        raise MemoryError(f"Rejected: requested {requested_ram_mib} MiB exceeds usable RAM budget {budget['usable_ram_mib']} MiB after owner reserve.")


def collect_snapshot() -> dict:
    mem = probe_memory()
    gpu = probe_gpu()
    total, _used, free = shutil.disk_usage(Path.cwd())
    free_gb = round(free / (1024 ** 3), 2)
    return {
        "cpu_logical_cores": os.cpu_count() or 1,
        "cpu_sha256_bench_ms": cpu_microbench_ms(),
        "memory": mem,
        "disk_total_gb": round(total / (1024 ** 3), 2),
        "disk_free_gb": free_gb,
        "gpu": gpu,
        "budget": compute_budget(mem, free_gb),
    }


if __name__ == "__main__":
    print(json.dumps(collect_snapshot(), indent=2))

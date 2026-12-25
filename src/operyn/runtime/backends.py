#!/usr/bin/env python3
"""Typed Virtual Computer backend registry with honest tier classification.

Tiers (NEVER conflated or mislabeled!):
  - KERNEL_VM: Dedicated hypervisor guest (QEMU / VirtualBox / Hyper-V / Windows Sandbox)
  - ISOLATED_GUI_SANDBOX: WSL2 Linux GUI / Xvfb + noVNC virtual display
  - BROWSER_WORKSPACE: Isolated Chromium profile + authenticated CDP frame/input stream
                       (NO host desktop capture, NO host cookies/home mounts)
  - PROCESS_SANDBOX_NOT_VM: Scoped directory + controlled subprocess runner (NO GUI, NO kernel VM)

Zero privileged installs, zero Windows feature toggles, zero host modifications.
"""
from __future__ import annotations

import shutil
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

def find_chromium_binary() -> str | None:
    """Locate Edge/Chrome executable without importing desktop/."""
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    return shutil.which("msedge") or shutil.which("chrome")


class VirtualComputerBackendAdapter(ABC):
    """Unified typed interface every runtime backend implements."""

    backend_id: str
    tier: str                    # KERNEL_VM | ISOLATED_GUI_SANDBOX | BROWSER_WORKSPACE | PROCESS_SANDBOX_NOT_VM
    display_name: str
    supports_gui: bool
    supports_kernel_isolation: bool
    min_guest_ram_mib: int
    min_guest_disk_gb: float

    @abstractmethod
    def probe(self, caps: dict[str, Any]) -> dict[str, Any]:
        """Return honest readiness, version/path, prerequisites, and exact blockers."""


class BrowserWorkspaceAdapter(VirtualComputerBackendAdapter):
    backend_id = "browser_cdp_isolated"
    tier = "BROWSER_WORKSPACE"
    display_name = "Isolated Browser Workspace (CDP Stream)"
    supports_gui = True
    supports_kernel_isolation = False
    min_guest_ram_mib = 256
    min_guest_disk_gb = 0.2

    def probe(self, caps: dict[str, Any]) -> dict[str, Any]:
        binary = find_chromium_binary()
        usable_ram = float(caps.get("usable_ram_above_reserve_mib", 0.0))
        usable_disk = float(caps.get("usable_disk_above_reserve_gb", 0.0))
        ws_installed = False
        try:
            import websockets  # noqa: F401
            ws_installed = True
        except ImportError:
            pass
        ready = bool(binary and ws_installed)
        blockers: list[str] = []
        if not binary:
            blockers.append("No Edge/Chromium binary found for isolated CDP workspace.")
        if not ws_installed:
            blockers.append("Python 'websockets' package not installed.")
        if ready and usable_ram < self.min_guest_ram_mib:
            blockers.append(
                f"Low RAM headroom above owner reserve ({usable_ram:.0f} MiB < {self.min_guest_ram_mib} MiB recommended). Close heavy apps before running multiple sessions."
            )
        return {
            "backend_id": self.backend_id,
            "tier": self.tier,
            "display_name": self.display_name,
            "ready": ready,
            "status": "READY" if ready else "HOST_BLOCKED",
            "supports_gui": True,
            "kernel_vm_isolated": False,
            "binary_name": Path(binary).name if binary else None,
            "min_guest_ram_mib": self.min_guest_ram_mib,
            "min_guest_disk_gb": self.min_guest_disk_gb,
            "capacity_now": max(1, int(usable_ram // self.min_guest_ram_mib)) if (ready and usable_ram >= self.min_guest_ram_mib) else (1 if ready else 0),
            "isolation_note": "Dedicated throwaway Chromium profile + CDP viewport streaming. Zero host desktop capture, zero host cookies, zero home mounts. NOT a kernel VM.",
            "prerequisites": ["Edge or Chrome executable", "Python websockets package"],
            "blockers": blockers,
        }


class ProcessSandboxAdapter(VirtualComputerBackendAdapter):
    backend_id = "process_sandbox"
    tier = "PROCESS_SANDBOX_NOT_VM"
    display_name = "Scoped Process Sandbox (NOT VM)"
    supports_gui = False
    supports_kernel_isolation = False
    min_guest_ram_mib = 64
    min_guest_disk_gb = 0.05

    def probe(self, caps: dict[str, Any]) -> dict[str, Any]:
        return {
            "backend_id": self.backend_id,
            "tier": self.tier,
            "display_name": self.display_name,
            "ready": True,
            "status": "READY",
            "supports_gui": False,
            "kernel_vm_isolated": False,
            "binary_name": "python.exe",
            "min_guest_ram_mib": self.min_guest_ram_mib,
            "min_guest_disk_gb": self.min_guest_disk_gb,
            "capacity_now": 2,
            "isolation_note": "Scoped folder + controlled subprocess runner (blocks rm/del/format/shutdown/curl/wget). NO OS/kernel isolation, NO GUI.",
            "prerequisites": ["Python 3.10+"],
            "blockers": [],
        }


class QemuKernelVMAdapter(VirtualComputerBackendAdapter):
    backend_id = "qemu_vm"
    tier = "KERNEL_VM"
    display_name = "QEMU Guest VM (Linux Desktop Image)"
    supports_gui = True
    supports_kernel_isolation = True
    min_guest_ram_mib = 1536   # Realistic Alpine/Debian XFCE GUI guest minimum
    min_guest_disk_gb = 6.0    # Compressed qcow2 + overlay

    def probe(self, caps: dict[str, Any]) -> dict[str, Any]:
        qbin = shutil.which("qemu-system-x86_64") or (
            r"C:\Program Files\qemu\qemu-system-x86_64.exe"
            if Path(r"C:\Program Files\qemu\qemu-system-x86_64.exe").exists()
            else None
        )
        usable_ram = float(caps.get("usable_ram_above_reserve_mib", 0.0))
        usable_disk = float(caps.get("usable_disk_above_reserve_gb", 0.0))
        blockers: list[str] = []
        if not qbin:
            blockers.append("qemu-system-x86_64 not installed (owner approval required to install QEMU).")
        if usable_ram < self.min_guest_ram_mib:
            blockers.append(f"RAM above owner reserve ({usable_ram:.0f} MiB) < {self.min_guest_ram_mib} MiB GUI guest minimum.")
        if usable_disk < self.min_guest_disk_gb:
            blockers.append(f"Disk above owner reserve ({usable_disk:.2f} GB) < {self.min_guest_disk_gb:.1f} GB guest image minimum.")
        ready = bool(qbin) and usable_ram >= self.min_guest_ram_mib and usable_disk >= self.min_guest_disk_gb
        cap = int(min(usable_ram // self.min_guest_ram_mib, usable_disk // self.min_guest_disk_gb)) if ready else 0
        return {
            "backend_id": self.backend_id,
            "tier": self.tier,
            "display_name": self.display_name,
            "ready": ready,
            "status": "READY" if ready else "HOST_BLOCKED",
            "supports_gui": True,
            "kernel_vm_isolated": True,
            "binary_name": Path(qbin).name if qbin else None,
            "min_guest_ram_mib": self.min_guest_ram_mib,
            "min_guest_disk_gb": self.min_guest_disk_gb,
            "capacity_now": cap,
            "isolation_note": "Full hardware/emulated kernel VM with dedicated disk image, user-mode NAT, and local RFB/VNC viewer.",
            "prerequisites": [
                "Owner-approved QEMU install (no silent installation)",
                "Verified minimal Linux desktop ISO/qcow2 image (SHA-256 checked)",
                f">= {self.min_guest_ram_mib} MiB free RAM above owner reserve",
                f">= {self.min_guest_disk_gb:.1f} GB free disk above owner reserve",
            ],
            "blockers": blockers,
        }


class VirtualBoxKernelVMAdapter(VirtualComputerBackendAdapter):
    backend_id = "virtualbox_vm"
    tier = "KERNEL_VM"
    display_name = "VirtualBox Guest VM"
    supports_gui = True
    supports_kernel_isolation = True
    min_guest_ram_mib = 2048
    min_guest_disk_gb = 8.0

    def probe(self, caps: dict[str, Any]) -> dict[str, Any]:
        vbin = shutil.which("VBoxManage") or (
            r"C:\Program Files\Oracle\VirtualBox\VBoxManage.exe"
            if Path(r"C:\Program Files\Oracle\VirtualBox\VBoxManage.exe").exists()
            else None
        )
        usable_ram = float(caps.get("usable_ram_above_reserve_mib", 0.0))
        usable_disk = float(caps.get("usable_disk_above_reserve_gb", 0.0))
        blockers: list[str] = []
        if not vbin:
            blockers.append("VirtualBox (VBoxManage) not installed.")
        if usable_ram < self.min_guest_ram_mib:
            blockers.append(f"RAM above reserve ({usable_ram:.0f} MiB) < {self.min_guest_ram_mib} MiB minimum.")
        if usable_disk < self.min_guest_disk_gb:
            blockers.append(f"Disk above reserve ({usable_disk:.2f} GB) < {self.min_guest_disk_gb:.1f} GB minimum.")
        ready = bool(vbin) and usable_ram >= self.min_guest_ram_mib and usable_disk >= self.min_guest_disk_gb
        return {
            "backend_id": self.backend_id,
            "tier": self.tier,
            "display_name": self.display_name,
            "ready": ready,
            "status": "READY" if ready else "HOST_BLOCKED",
            "supports_gui": True,
            "kernel_vm_isolated": True,
            "binary_name": Path(vbin).name if vbin else None,
            "min_guest_ram_mib": self.min_guest_ram_mib,
            "min_guest_disk_gb": self.min_guest_disk_gb,
            "capacity_now": int(min(usable_ram // self.min_guest_ram_mib, usable_disk // self.min_guest_disk_gb)) if ready else 0,
            "isolation_note": "Full Type-2 hypervisor guest VM on Windows Home/Pro.",
            "prerequisites": ["Owner-approved VirtualBox install", "Verified Linux desktop image", "RAM/disk above reserves"],
            "blockers": blockers,
        }


class WslGuiSandboxAdapter(VirtualComputerBackendAdapter):
    backend_id = "wsl2_gui_sandbox"
    tier = "ISOLATED_GUI_SANDBOX"
    display_name = "WSL2 Linux GUI Sandbox (WSLg / Xvfb)"
    supports_gui = True
    supports_kernel_isolation = False  # Shared Hyper-V WSL2 utility VM kernel — classified honestly!
    min_guest_ram_mib = 1024
    min_guest_disk_gb = 4.0

    def probe(self, caps: dict[str, Any]) -> dict[str, Any]:
        wsl_ready = bool(caps.get("wsl_ready"))
        usable_ram = float(caps.get("usable_ram_above_reserve_mib", 0.0))
        usable_disk = float(caps.get("usable_disk_above_reserve_gb", 0.0))
        blockers: list[str] = []
        if not wsl_ready:
            blockers.append(str(caps.get("wsl_detail") or "WSL2 platform/distro not installed."))
        if usable_ram < self.min_guest_ram_mib:
            blockers.append(f"RAM above reserve ({usable_ram:.0f} MiB) < {self.min_guest_ram_mib} MiB minimum.")
        if usable_disk < self.min_guest_disk_gb:
            blockers.append(f"Disk above reserve ({usable_disk:.2f} GB) < {self.min_guest_disk_gb:.1f} GB minimum.")
        ready = wsl_ready and usable_ram >= self.min_guest_ram_mib and usable_disk >= self.min_guest_disk_gb
        return {
            "backend_id": self.backend_id,
            "tier": self.tier,
            "display_name": self.display_name,
            "ready": ready,
            "status": "READY" if ready else "HOST_BLOCKED",
            "supports_gui": True,
            "kernel_vm_isolated": False,
            "binary_name": "wsl.exe" if wsl_ready else None,
            "min_guest_ram_mib": self.min_guest_ram_mib,
            "min_guest_disk_gb": self.min_guest_disk_gb,
            "capacity_now": int(min(usable_ram // self.min_guest_ram_mib, usable_disk // self.min_guest_disk_gb)) if ready else 0,
            "isolation_note": "Isolated Linux userland GUI via WSL2/Xvfb. Shares WSL2 utility kernel; NOT a dedicated standalone kernel VM.",
            "prerequisites": ["Owner-approved 'wsl --install' + Linux distro", "Xvfb/x11vnc inside distro", "RAM/disk above reserves"],
            "blockers": blockers,
        }


DEFAULT_BACKENDS: tuple[VirtualComputerBackendAdapter, ...] = (
    BrowserWorkspaceAdapter(),
    QemuKernelVMAdapter(),
    VirtualBoxKernelVMAdapter(),
    WslGuiSandboxAdapter(),
    ProcessSandboxAdapter(),
)


def probe_backend_registry(caps: dict[str, Any]) -> list[dict[str, Any]]:
    return [b.probe(caps) for b in DEFAULT_BACKENDS]

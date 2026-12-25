#!/usr/bin/env python3
"""Honest Virtual Computer capability probe and isolated sandbox/VM runtime abstraction.

NEVER enables Windows features, installs privileged software, or modifies host config.
NEVER labels an ordinary folder or process sandbox as a kernel-isolated VM.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from operyn.builder.runner import run_controlled_command
from operyn.runtime.backends import probe_backend_registry
from operyn.runtime.browser_guest import BrowserGuestSession
from operyn.runtime.egress import check_egress
from operyn.runtime.inventory import get_live_inventory
from operyn.runtime.quotas import WorkspaceQuota
from operyn.runtime.snapshot import restore_dir, snapshot_dir
from operyn.runtime.streaming import DesktopStreamBroker, StreamFrame
from operyn.runtime.takeover import ExclusiveControlLease


def _check_wsl_distro_installed(timeout_s: float = 4.0) -> tuple[bool, str]:
    """Distinguish Windows' empty wsl.exe stub from an installed WSL2 distro."""
    if not shutil.which("wsl"):
        return False, "wsl.exe not found on PATH"
    try:
        proc = subprocess.run(["wsl.exe", "--list", "--quiet"], capture_output=True, timeout=timeout_s)
        raw = (proc.stdout + proc.stderr).decode("utf-16-le", errors="replace").strip()
        if not raw:
            raw = (proc.stdout + proc.stderr).decode("utf-8", errors="replace").strip()
        if proc.returncode != 0 or "not installed" in raw.lower():
            return False, "WSL2 stub present, no WSL2 platform/distro installed"
        distros = [line.strip() for line in raw.splitlines() if line.strip()]
        if not distros:
            return False, "WSL2 installed, no Linux distro registered"
        return True, f"WSL2 distros: {', '.join(distros)}"
    except Exception as exc:
        return False, f"WSL2 probe error: {type(exc).__name__}"


def probe_vm_capabilities(owner_ram_reserve_mib: int = 2048, owner_disk_reserve_gb: int = 15) -> dict[str, Any]:
    """Probe real Baymax virtualization, hypervisor, and RAM/disk headroom."""
    inv = get_live_inventory()
    mem = inv.get("memory", {})
    avail_ram_mib = float(mem.get("avail_ram_mib", 0.0))
    total_ram_mib = float(mem.get("total_ram_mib", 0.0))
    disk_free_gb = float(inv.get("disk_free_gb", 0.0))
    gpu = inv.get("gpu", {})

    win_edition = "unknown"
    hypervisor_present = False
    virt_fw = False
    slat = False
    if os.name == "nt":
        ps = (
            "$os = Get-CimInstance Win32_OperatingSystem; "
            "$cs = Get-CimInstance Win32_ComputerSystem; "
            "$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1; "
            "[PSCustomObject]@{Caption=$os.Caption;Build=$os.BuildNumber;"
            "HypervisorPresent=$cs.HypervisorPresent;"
            "VirtFirmware=$cpu.VirtualizationFirmwareEnabled;"
            "SLAT=$cpu.SecondLevelAddressTranslationExtensions} | ConvertTo-Json"
        )
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=10)
            if r.returncode == 0 and r.stdout.strip():
                d = json.loads(r.stdout)
                win_edition = f"{d.get('Caption', 'Windows')} (Build {d.get('Build', '?')})"
                hypervisor_present = bool(d.get("HypervisorPresent"))
                virt_fw = bool(d.get("VirtFirmware"))
                slat = bool(d.get("SLAT"))
        except Exception:
            pass

    wsl_ready, wsl_detail = _check_wsl_distro_installed()
    docker_ready = bool(shutil.which("docker"))
    podman_ready = bool(shutil.which("podman"))
    vbox_ready = bool(shutil.which("VBoxManage")) or Path(r"C:\Program Files\Oracle\VirtualBox\VBoxManage.exe").exists()
    qemu_ready = bool(shutil.which("qemu-system-x86_64")) or Path(r"C:\Program Files\qemu\qemu-system-x86_64.exe").exists()
    hyperv_mod = Path(r"C:\Windows\System32\WindowsPowerShell\v1.0\Modules\Hyper-V\Hyper-V.psd1").exists()
    win_sandbox = Path(r"C:\Windows\System32\WindowsSandbox.exe").exists()

    # Honest headroom calculation (require at least 1024 MiB RAM + 4 GB disk above owner reserves for a real VM)
    usable_ram = max(0.0, avail_ram_mib - owner_ram_reserve_mib)
    usable_disk = max(0.0, disk_free_gb - owner_disk_reserve_gb)
    per_vm_ram = 1024.0
    per_vm_disk = 4.0
    headroom_vm_capacity = int(min(usable_ram // per_vm_ram, usable_disk // per_vm_disk))

    available_backends: list[str] = []
    if win_sandbox:
        available_backends.append("windows_sandbox")
    if hyperv_mod:
        available_backends.append("hyper_v")
    if wsl_ready and docker_ready:
        available_backends.append("docker_wsl2")
    elif wsl_ready:
        available_backends.append("wsl2")
    if podman_ready:
        available_backends.append("podman")
    if vbox_ready:
        available_backends.append("virtualbox")
    if qemu_ready:
        available_backends.append("qemu")

    selected_backend = available_backends[0] if available_backends else "NONE"
    kernel_vm_supported = bool(available_backends)
    safe_vm_capacity = headroom_vm_capacity if kernel_vm_supported else 0

    blockers: list[str] = []
    if not kernel_vm_supported:
        blockers.append("No kernel-grade hypervisor/VM backend installed (WSL2, Docker, Podman, VirtualBox, QEMU, Hyper-V, Windows Sandbox are all absent).")
    if "Home" in win_edition:
        blockers.append("Windows 11 Home does not include built-in Hyper-V Manager or Windows Sandbox.")
    if usable_ram < per_vm_ram:
        blockers.append(f"Available RAM ({avail_ram_mib:.0f} MiB) minus owner reserve ({owner_ram_reserve_mib} MiB) is {usable_ram:.0f} MiB — below 1024 MiB minimum for a real VM.")
    if usable_disk < per_vm_disk:
        blockers.append(f"Free disk ({disk_free_gb:.2f} GB) minus owner reserve ({owner_disk_reserve_gb} GB) is {usable_disk:.2f} GB — below 4 GB minimum for a real VM.")

    return {
        "sampled_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "win_edition": win_edition,
        "cpu_logical_cores": inv.get("cpu_logical_cores", 0),
        "total_ram_mib": total_ram_mib,
        "avail_ram_mib": avail_ram_mib,
        "disk_free_gb": disk_free_gb,
        "owner_ram_reserve_mib": owner_ram_reserve_mib,
        "owner_disk_reserve_gb": owner_disk_reserve_gb,
        "usable_ram_above_reserve_mib": round(usable_ram, 1),
        "usable_disk_above_reserve_gb": round(usable_disk, 2),
        "hypervisor_present": hypervisor_present,
        "virt_firmware_reported": virt_fw,
        "slat_reported": slat,
        "wsl_ready": wsl_ready,
        "wsl_detail": wsl_detail,
        "docker_ready": docker_ready,
        "podman_ready": podman_ready,
        "virtualbox_ready": vbox_ready,
        "qemu_ready": qemu_ready,
        "hyperv_module_present": hyperv_mod,
        "windows_sandbox_present": win_sandbox,
        "available_backends": available_backends,
        "selected_vm_backend": selected_backend,
        "kernel_vm_supported": kernel_vm_supported,
        "kernel_vm_capacity_now": safe_vm_capacity,
        "gpu_present": bool(gpu.get("gpu_present")),
        "gpu_name": gpu.get("name", "none"),
        "gpu_vram_free_mib": gpu.get("vram_free_mib", 0),
        "gpu_passthrough_supported": False,
        "gpu_policy": "CPU_ONLY (GPU passthrough is NOT supported without compatible hypervisor/WSL2 CUDA setup)",
        "blockers": blockers,
        "owner_action_options": [
            "Free at least 10+ GB on C: (target >= 19 GB free to keep 15 GB owner reserve + 4 GB VM image).",
            "Free RAM or close heavy apps (target >= 3.1 GiB free to keep 2 GiB reserve + 1 GiB VM).",
            "Optionally install WSL2 (admin: 'wsl --install') OR lightweight QEMU/VirtualBox — requires explicit owner approval; Operyn will NOT install privileged software automatically.",
        ],
    }


@dataclass
class VirtualWorkspaceInstance:
    vm_id: str
    name: str
    mode: str                         # "PROCESS_SANDBOX_NOT_VM" (never fakes KERNEL_VM!)
    kernel_vm_isolated: bool          # ALWAYS False unless a genuine hypervisor backend runs it
    state: str                        # CREATED | RUNNING | PAUSED | STOPPED | DESTROYED
    workspace_path: str
    cpu_limit: int = 2
    ram_limit_mib: int = 512
    disk_limit_mib: int = 256
    network_mode: str = "OFFLINE"     # OFFLINE | ALLOWLIST
    egress_allowlist: list[str] = field(default_factory=list)
    gpu_mode: str = "CPU_ONLY"
    controller: str = "AGENT"         # AGENT | HUMAN
    created_at: str = ""
    logs: list[str] = field(default_factory=list)
    snapshots: list[dict[str, Any]] = field(default_factory=list)
    supports_visual_stream: bool = False
    width: int = 0
    height: int = 0
    stream_stats: dict[str, Any] = field(default_factory=dict)
    lease_status: dict[str, Any] = field(default_factory=dict)
    resource_usage: dict[str, Any] = field(default_factory=dict)
    network_events: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "vm_id": self.vm_id,
            "name": self.name,
            "mode": self.mode,
            "kernel_vm_isolated": self.kernel_vm_isolated,
            "state": self.state,
            "workspace_path": self.workspace_path,
            "cpu_limit": self.cpu_limit,
            "ram_limit_mib": self.ram_limit_mib,
            "disk_limit_mib": self.disk_limit_mib,
            "network_mode": self.network_mode,
            "egress_allowlist": list(self.egress_allowlist),
            "gpu_mode": self.gpu_mode,
            "controller": self.controller,
            "created_at": self.created_at,
            "logs": list(self.logs[-120:]),
            "snapshots": list(self.snapshots),
            "supports_visual_stream": self.supports_visual_stream,
            "width": self.width,
            "height": self.height,
            "stream_stats": dict(self.stream_stats),
            "lease_status": dict(self.lease_status),
            "resource_usage": dict(self.resource_usage),
            "network_events": list(self.network_events[-25:]),
        }


class VirtualComputerManager:
    """Manages local virtual workspaces with strict honesty about kernel VM availability."""

    def __init__(self, base_dir: Path, max_browser_sessions: int = 2):
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.max_browser_sessions = max(1, int(max_browser_sessions))
        self.instances: dict[str, VirtualWorkspaceInstance] = {}
        self._handoffs: dict[str, ExclusiveControlLease] = {}
        self._guests: dict[str, BrowserGuestSession] = {}
        self.stream_broker = DesktopStreamBroker(max_frames_per_ws=10)
        self._snapshots_store: dict[str, dict[str, Any]] = {}

    def _sync_instance_meta(self, inst: VirtualWorkspaceInstance) -> None:
        lease = self._handoffs.get(inst.vm_id)
        if lease:
            inst.controller = lease.controller
            inst.lease_status = lease.status_dict()
        inst.stream_stats = self.stream_broker.stream_stats(inst.vm_id)
        guest = self._guests.get(inst.vm_id)
        if guest is not None:
            inst.resource_usage = guest.measure_resources()
            inst.network_events = guest.get_network_events()

    def list_instances(self) -> list[dict[str, Any]]:
        out = []
        for inst in self.instances.values():
            self._sync_instance_meta(inst)
            out.append(inst.to_dict())
        return out

    def create_browser_workspace(
        self,
        name: str,
        *,
        width: int = 1024,
        height: int = 640,
        accent_hex: str = "#a78bfa",
        network_mode: str = "OFFLINE",
        egress_allowlist: list[str] | None = None,
        max_ram_mib: int = 1024,
        max_disk_mib: int = 256,
        max_runtime_s: int = 1800,
    ) -> VirtualWorkspaceInstance:
        """Launch a hardened isolated Chromium guest workspace with live CDP frame streaming & input."""
        if len(self._guests) >= self.max_browser_sessions:
            raise RuntimeError(
                f"BROWSER_SESSION_LIMIT_REACHED: {len(self._guests)}/{self.max_browser_sessions} active sessions."
            )
        vm_id = f"bws-{uuid.uuid4().hex[:8]}"
        ws_path = self.base_dir / vm_id
        ws_path.mkdir(parents=True, exist_ok=True)
        (ws_path / "README_ISOLATION.txt").write_text(
            "OPERyn BROWSER_WORKSPACE\n"
            "Hardened throwaway Chromium profile streamed via loopback CDP with Fetch/DNS/download gates.\n"
            "Zero host desktop capture, zero host cookies, zero home mounts.\n"
            "NOT a kernel-isolated virtual machine.\n",
            encoding="utf-8",
            newline="\n",
        )
        guest = BrowserGuestSession(
            vm_id,
            name.strip() or f"Browser Guest {vm_id[-4:]}",
            self.stream_broker,
            width=width,
            height=height,
            accent_hex=accent_hex,
            network_mode=network_mode if network_mode in {"OFFLINE", "ALLOWLIST"} else "OFFLINE",
            egress_allowlist=egress_allowlist,
            max_ram_mib=max_ram_mib,
            max_disk_mib=max_disk_mib,
            max_runtime_s=max_runtime_s,
        )
        info = guest.start()
        self._guests[vm_id] = guest
        lease = ExclusiveControlLease(vm_id, default_ttl_s=60.0)
        self._handoffs[vm_id] = lease
        inst = VirtualWorkspaceInstance(
            vm_id=vm_id,
            name=guest.label,
            mode="BROWSER_WORKSPACE",
            kernel_vm_isolated=False,
            state="RUNNING",
            workspace_path=str(ws_path),
            cpu_limit=2,
            ram_limit_mib=512,
            disk_limit_mib=256,
            network_mode=guest.network_mode,
            egress_allowlist=list(guest.egress_allowlist),
            gpu_mode="CPU_ONLY",
            controller=lease.controller,
            created_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            supports_visual_stream=True,
            width=guest.width,
            height=guest.height,
        )
        self._log(inst, f"Started real BROWSER_WORKSPACE ({info['width']}x{info['height']}, first_frame={info['first_frame_sha256'][:12]}) — NOT a kernel VM.")
        self._sync_instance_meta(inst)
        self.instances[vm_id] = inst
        return inst

    def open_viewer_session(self, vm_id: str, ttl_s: float = 60.0) -> dict[str, Any]:
        inst = self._get(vm_id)
        tok = self._handoffs[vm_id].issue_viewer_token(ttl_s=ttl_s)
        self._sync_instance_meta(inst)
        return {**tok, "mode": inst.mode, "supports_visual_stream": inst.supports_visual_stream, "state": inst.state}

    def capture_frame(self, vm_id: str, viewer_token: str | None = None, fmt: str = "jpeg", quality: int = 72) -> StreamFrame | None:
        inst = self._get(vm_id)
        if viewer_token is not None and not self._handoffs[vm_id].verify_viewer_token(viewer_token):
            raise PermissionError("Invalid or expired viewer token.")
        guest = self._guests.get(vm_id)
        if guest is None or inst.state != "RUNNING":
            return None
        frame = guest.capture_frame(fmt=fmt, quality=quality)
        self._sync_instance_meta(inst)
        return frame

    def dispatch_human_input(
        self,
        vm_id: str,
        *,
        viewer_token: str,
        lease_id: str,
        seq: int,
        event: dict[str, Any],
    ) -> dict[str, Any]:
        inst = self._get(vm_id)
        if inst.state != "RUNNING":
            raise RuntimeError(f"Workspace is not RUNNING (state={inst.state}).")
        guest = self._guests.get(vm_id)
        if guest is None:
            raise RuntimeError("This workspace has no live visual guest stream.")
        self._handoffs[vm_id].validate_human_input(
            workspace_id=vm_id,
            viewer_token=viewer_token,
            lease_id=lease_id,
            seq=int(seq),
            event_type=str(event.get("type", "")),
            key=str(event.get("key", "")),
        )
        res = guest.dispatch_input(event)
        # Never log typed text or clipboard contents!
        if event.get("type") in {"mousePressed", "mouseWheel"}:
            self._log(inst, f"[HUMAN] {event.get('type')} seq={seq}")
        return {**res, "seq": seq}

    def dispatch_agent_input(self, vm_id: str, event: dict[str, Any], expected_lease_id: str | None = None) -> dict[str, Any]:
        inst = self._get(vm_id)
        if inst.state != "RUNNING":
            raise RuntimeError(f"Workspace is not RUNNING (state={inst.state}).")
        guest = self._guests.get(vm_id)
        if guest is None:
            raise RuntimeError("This workspace has no live visual guest stream.")
        self._handoffs[vm_id].assert_agent_may_act(expected_lease_id=expected_lease_id)
        return guest.dispatch_input(event)

    def resize_guest(self, vm_id: str, width: int, height: int) -> StreamFrame:
        inst = self._get(vm_id)
        guest = self._guests.get(vm_id)
        if guest is None:
            raise RuntimeError("No visual guest attached to this workspace.")
        frame = guest.resize(width, height)
        inst.width, inst.height = guest.width, guest.height
        self._sync_instance_meta(inst)
        return frame

    def navigate_guest(self, vm_id: str, url: str) -> dict[str, Any]:
        inst = self._get(vm_id)
        guest = self._guests.get(vm_id)
        if guest is None:
            raise RuntimeError("No visual guest attached to this workspace.")
        res = guest.navigate(url)
        self._log(inst, f"Navigated guest -> {url[:80]}")
        self._sync_instance_meta(inst)
        return res

    def read_guest_state(self, vm_id: str) -> dict[str, Any]:
        guest = self._guests.get(vm_id)
        if guest is None:
            raise RuntimeError("No visual guest attached to this workspace.")
        return guest.read_guest_state()

    def viewer_heartbeat(self, vm_id: str, viewer_token: str) -> dict[str, Any]:
        self._get(vm_id)
        return self._handoffs[vm_id].heartbeat(viewer_token)

    def viewer_disconnect(self, vm_id: str) -> list[str]:
        inst = self._get(vm_id)
        released = self._handoffs[vm_id].fail_closed_disconnect()
        # Release any held keys inside live guest fail-closed
        guest = self._guests.get(vm_id)
        if guest and released:
            for k in released:
                try:
                    guest.dispatch_input({"type": "keyUp", "key": k})
                except Exception:
                    pass
        self._log(inst, f"Viewer disconnected (fail-closed; released_keys={released})")
        self._sync_instance_meta(inst)
        return released

    def set_emergency_stop(self, halted: bool) -> None:
        for lease in self._handoffs.values():
            lease.set_emergency_stop(halted)

    def close_all(self) -> None:
        for vm_id in list(self._guests.keys()):
            try:
                self._guests.pop(vm_id).close()
            except Exception:
                pass

    def _log(self, inst: VirtualWorkspaceInstance, msg: str) -> None:
        ts = time.strftime("%H:%M:%S", time.gmtime())
        inst.logs.append(f"[{ts}] {msg}")
        if len(inst.logs) > 200:
            inst.logs = inst.logs[-200:]

    def create(
        self,
        name: str,
        *,
        require_kernel_vm: bool,
        caps: dict[str, Any],
        cpu_limit: int = 2,
        ram_limit_mib: int = 512,
        disk_limit_mib: int = 256,
        network_mode: str = "OFFLINE",
    ) -> VirtualWorkspaceInstance:
        if require_kernel_vm:
            # STRICT: NEVER silently fall through to PROCESS_SANDBOX_NOT_VM!
            reasons = "; ".join(caps.get("blockers", ["No verified kernel VM adapter/boot backend implemented or available on this host."]))
            if not caps.get("kernel_vm_supported") or int(caps.get("kernel_vm_capacity_now", 0)) < 1:
                raise RuntimeError(f"KERNEL_VM_UNAVAILABLE (capacity=0): {reasons}")
            raise RuntimeError(
                "KERNEL_VM_UNAVAILABLE (adapter_pending): Host reports hypervisor binary present, "
                "but no verified signed Linux desktop image has been approved/configured for booting."
            )

        # Enforce WorkspaceQuota
        quota = WorkspaceQuota(max_cpu_cores=2, max_ram_mib=1024, max_disk_mib=512, max_runtime_s=120)
        quota.enforce(cpu_limit, ram_limit_mib, disk_limit_mib, 60)

        vm_id = f"sbx-{uuid.uuid4().hex[:8]}"
        ws_path = self.base_dir / vm_id
        ws_path.mkdir(parents=True, exist_ok=True)
        (ws_path / "README_ISOLATION.txt").write_text(
            "OPERyn PROCESS_SANDBOX_NOT_VM\n"
            "This directory is a scoped process sandbox (kernel_vm_isolated=False).\n"
            "It is NOT a kernel-isolated virtual machine.\n",
            encoding="utf-8",
            newline="\n",
        )
        inst = VirtualWorkspaceInstance(
            vm_id=vm_id,
            name=name.strip() or vm_id,
            mode="PROCESS_SANDBOX_NOT_VM",
            kernel_vm_isolated=False,
            state="CREATED",
            workspace_path=str(ws_path),
            cpu_limit=cpu_limit,
            ram_limit_mib=ram_limit_mib,
            disk_limit_mib=disk_limit_mib,
            network_mode=network_mode if network_mode in {"OFFLINE", "ALLOWLIST"} else "OFFLINE",
            gpu_mode="CPU_ONLY",
            controller="AGENT",
            created_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        )
        self._handoffs[vm_id] = ExclusiveControlLease(vm_id)
        self._log(inst, f"Created {inst.mode} (kernel_vm_isolated=False, cpu<={cpu_limit}, ram<={ram_limit_mib}MiB, net={inst.network_mode})")
        self.instances[vm_id] = inst
        return inst

    def _get(self, vm_id: str) -> VirtualWorkspaceInstance:
        if vm_id not in self.instances:
            raise KeyError(f"Unknown workspace/VM: {vm_id}")
        return self.instances[vm_id]

    def start(self, vm_id: str) -> VirtualWorkspaceInstance:
        inst = self._get(vm_id)
        if inst.state == "DESTROYED":
            raise RuntimeError("Cannot start a destroyed workspace.")
        inst.state = "RUNNING"
        self._log(inst, "State -> RUNNING")
        return inst

    def pause(self, vm_id: str) -> VirtualWorkspaceInstance:
        inst = self._get(vm_id)
        inst.state = "PAUSED"
        self._log(inst, "State -> PAUSED")
        return inst

    def resume(self, vm_id: str) -> VirtualWorkspaceInstance:
        inst = self._get(vm_id)
        if inst.state != "PAUSED":
            raise RuntimeError(f"Cannot resume from state {inst.state}")
        inst.state = "RUNNING"
        self._log(inst, "State -> RUNNING (resumed)")
        return inst

    def stop(self, vm_id: str) -> VirtualWorkspaceInstance:
        inst = self._get(vm_id)
        inst.state = "STOPPED"
        self.stream_broker.clear(vm_id)
        self._sync_instance_meta(inst)
        self._log(inst, "State -> STOPPED (stream cleared)")
        return inst

    def set_network_mode(self, vm_id: str, mode: str, allowlist: list[str] | None = None) -> VirtualWorkspaceInstance:
        inst = self._get(vm_id)
        if mode not in {"OFFLINE", "ALLOWLIST"}:
            raise ValueError("network_mode must be OFFLINE or ALLOWLIST")
        inst.network_mode = mode
        if allowlist is not None:
            inst.egress_allowlist = [h.strip() for h in allowlist if h.strip()]
        guest = self._guests.get(vm_id)
        if guest is not None:
            guest.set_network_policy(mode, allowlist)
        self._sync_instance_meta(inst)
        self._log(inst, f"Network policy -> {mode} allowlist={inst.egress_allowlist}")
        return inst

    def check_network(self, vm_id: str, host: str) -> bool:
        inst = self._get(vm_id)
        return check_egress(host, set(inst.egress_allowlist), offline_mode=(inst.network_mode == "OFFLINE"))

    def exec_cmd(self, vm_id: str, argv: list[str], *, by_agent: bool = True, timeout_s: int = 20) -> dict[str, Any]:
        inst = self._get(vm_id)
        if inst.state != "RUNNING":
            raise RuntimeError(f"Workspace must be RUNNING (current: {inst.state})")
        if by_agent:
            self._handoffs[vm_id].assert_agent_may_act()
        res = run_controlled_command(argv, cwd=Path(inst.workspace_path), timeout_s=timeout_s)
        display_argv = [Path(argv[0]).name if idx == 0 else a for idx, a in enumerate(argv)]
        self._log(inst, f"$ {' '.join(display_argv)} -> rc={res['exit_code']} (sha256={res['stdout_sha256'][:10]})")
        if res["stdout"].strip():
            self._log(inst, res["stdout"].strip()[:300])
        if res["stderr"].strip():
            self._log(inst, "[stderr] " + res["stderr"].strip()[:300])
        return res

    def snapshot(self, vm_id: str, label: str = "manual") -> dict[str, Any]:
        inst = self._get(vm_id)
        snap = snapshot_dir(Path(inst.workspace_path))
        snap_id = f"snap-{uuid.uuid4().hex[:8]}"
        self._snapshots_store[snap_id] = snap
        meta = {
            "snap_id": snap_id,
            "label": label,
            "digest": snap["digest"],
            "file_count": len(snap["files"]),
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        inst.snapshots.append(meta)
        self._log(inst, f"Snapshot saved: {snap_id} ({meta['file_count']} files, sha256={meta['digest'][:12]})")
        return meta

    def restore(self, vm_id: str, snap_id: str) -> None:
        inst = self._get(vm_id)
        snap = self._snapshots_store.get(snap_id)
        if not snap:
            raise KeyError(f"Unknown snapshot: {snap_id}")
        restore_dir(Path(inst.workspace_path), snap)
        self._log(inst, f"Restored snapshot {snap_id} (digest verified)")

    def manual_takeover(self, vm_id: str) -> VirtualWorkspaceInstance:
        inst = self._get(vm_id)
        self._handoffs[vm_id].manual_takeover()
        inst.controller = "HUMAN"
        self._sync_instance_meta(inst)
        self._log(inst, "MANUAL TAKEOVER: Human holds exclusive lease; agent actions blocked.")
        return inst

    def return_control(self, vm_id: str, owner_confirmed: bool) -> VirtualWorkspaceInstance:
        inst = self._get(vm_id)
        self._handoffs[vm_id].return_control_to_agent(owner_confirmed=owner_confirmed)
        inst.controller = "AGENT"
        self._sync_instance_meta(inst)
        self._log(inst, "Control returned to AGENT (owner confirmed; old human lease revoked).")
        return inst

    def destroy(self, vm_id: str) -> None:
        guest = self._guests.pop(vm_id, None)
        if guest is not None:
            try:
                guest.close()
            except Exception:
                pass
        self.stream_broker.clear(vm_id)
        inst = self.instances.pop(vm_id, None)
        self._handoffs.pop(vm_id, None)
        if inst:
            p = Path(inst.workspace_path)
            if p.exists() and p.is_relative_to(self.base_dir):
                shutil.rmtree(p, ignore_errors=True)
            inst.state = "DESTROYED"


def probe_vm_capabilities_with_registry(owner_ram_reserve_mib: int = 2048, owner_disk_reserve_gb: int = 15) -> dict[str, Any]:
    caps = probe_vm_capabilities(owner_ram_reserve_mib=owner_ram_reserve_mib, owner_disk_reserve_gb=owner_disk_reserve_gb)
    caps["backends"] = probe_backend_registry(caps)
    return caps

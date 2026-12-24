"""P085 GPU-eligible task routing & controlled device access."""
from __future__ import annotations

def route_task(task_type: str, gpu_available: bool, owner_allowed: bool) -> str:
    gpu_eligible = {"embedding", "local_llm_inference", "vision_batch"}
    if task_type == "general_vm_os":
        raise ValueError("GPU cannot host a standalone general-purpose VM/OS")
    if task_type in gpu_eligible and gpu_available and owner_allowed:
        return "GPU"
    return "CPU_ONLY"

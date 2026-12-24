"""P084 local inference & quantized model VRAM budgeting."""
from __future__ import annotations

def fits_vram(model_vram_mib: int, free_vram_mib: int, safety_margin_mib: int = 512) -> dict:
    usable = max(0, free_vram_mib - safety_margin_mib)
    fits = model_vram_mib <= usable
    return {"fits": fits, "usable_vram_mib": usable, "fallback": "NONE" if fits else "CPU_ONLY"}

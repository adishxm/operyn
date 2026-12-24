"""P039 local model runtime adapter & capability registry (honest availability probe)."""
from __future__ import annotations
import shutil
from operyn.models.adapter import SimulatedAdapter

class LocalModelRegistry:
    def __init__(self) -> None:
        self.models: dict[str, dict] = {}
        self.ollama_installed = shutil.which("ollama") is not None
    def register(self, name: str, vram_mb: int, supports_tools: bool, cpu_fallback: bool = True) -> None:
        self.models[name] = {"name": name, "vram_mb": vram_mb, "supports_tools": supports_tools, "cpu_fallback": cpu_fallback}
    def compatible_for_vram(self, available_vram_mb: int, require_tools: bool = False) -> list[str]:
        return [
            k for k, m in self.models.items()
            if (m["vram_mb"] <= available_vram_mb or m["cpu_fallback"]) and (not require_tools or m["supports_tools"])
        ]
    def make_fixture_adapter(self, name: str) -> SimulatedAdapter:
        if name not in self.models:
            raise KeyError(f"Unknown local model: {name}")
        return SimulatedAdapter("local_fixture", name, cost_per_1k=0.0, latency_ms=400)

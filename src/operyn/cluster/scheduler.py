"""P125-P133 node registry, owner reserve, CPU/GPU/RAM/VRAM placement & cross-node Finalizer."""
from __future__ import annotations
from dataclasses import dataclass, field

@dataclass
class ComputeNode:
    node_id: str
    cpu_cores: int
    avail_ram_mib: int
    vram_free_mib: int
    owner_ram_reserve_mib: int = 2048
    consented: bool = True
    online: bool = True
    locality_tag: str = "lan"
    def usable_ram(self) -> int:
        return max(0, self.avail_ram_mib - self.owner_ram_reserve_mib)

@dataclass
class DistributedScheduler:
    nodes: dict[str, ComputeNode] = field(default_factory=dict)
    def register(self, node: ComputeNode) -> None:
        self.nodes[node.node_id] = node
    def place(self, ram_needed_mib: int, vram_needed_mib: int = 0, fused_gpu_claim: bool = False, prefer_locality: str = "lan") -> str:
        if fused_gpu_claim:
            raise ValueError("Rejected: GPUs across separate machines cannot be magically fused")
        eligible = [
            n for n in self.nodes.values()
            if n.online and n.consented and n.usable_ram() >= ram_needed_mib and n.vram_free_mib >= vram_needed_mib
        ]
        if not eligible:
            raise RuntimeError("NO_ELIGIBLE_NODE_HONORING_RESERVE")
        eligible.sort(key=lambda n: (0 if n.locality_tag == prefer_locality else 1, -n.vram_free_mib, -n.usable_ram()))
        return eligible[0].node_id
    def pause_node(self, node_id: str) -> None:
        self.nodes[node_id].online = False

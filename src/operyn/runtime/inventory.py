"""P074 live hardware inventory reusing P009 capacity probe."""
from __future__ import annotations
from operyn.spikes.p009_capacity_probe import collect_snapshot

def get_live_inventory() -> dict:
    snap = collect_snapshot()
    snap["source"] = "p009_capacity_probe"
    return snap

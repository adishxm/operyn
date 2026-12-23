#!/usr/bin/env python3
"""Executable tests for P009 (A1, A2, A3)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.spikes.p009_capacity_probe import (
    collect_snapshot,
    compute_budget,
    validate_workload_request,
)


class TestP009CapacitySpike(unittest.TestCase):
    def test_a1_a2_live_snapshot_and_gpu_probe(self):
        snap = collect_snapshot()
        self.assertGreaterEqual(snap["cpu_logical_cores"], 1)
        self.assertGreater(snap["cpu_sha256_bench_ms"], 0)
        self.assertGreater(snap["memory"]["total_ram_mib"], 0)
        self.assertGreater(snap["disk_total_gb"], 0)
        self.assertIn("fallback", snap["gpu"])
        self.assertEqual(snap["gpu"]["fallback"], "CPU_ONLY")
        if snap["gpu"]["gpu_present"]:
            self.assertGreater(snap["gpu"]["vram_total_mib"], 0)
            self.assertFalse(snap["gpu"]["supports_standalone_general_purpose_vm"])
        self.assertFalse(snap["budget"]["gpu_alone_can_host_vm"])

    def test_a3_rejects_gpu_alone_vm_and_overcommit(self):
        with self.assertRaises(ValueError):
            validate_workload_request(gpu_only_vm=True)
        tight = compute_budget({"avail_ram_mib": 1500.0}, free_disk_gb=20.0, owner_ram_reserve_mib=2048.0)
        self.assertEqual(tight["usable_ram_mib"], 0.0)
        self.assertEqual(tight["max_1gb_sandboxes_now"], 0)
        with self.assertRaises(MemoryError):
            validate_workload_request(requested_ram_mib=512.0, budget=tight)


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    r = unittest.TextTestRunner(verbosity=2).run(suite)
    print(f"SUMMARY: testsRun={r.testsRun} failures={len(r.failures)} errors={len(r.errors)} skipped={len(r.skipped)}")
    return 0 if (r.testsRun > 0 and not r.skipped and r.wasSuccessful()) else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Tests for P018 (A1, A2, A3)."""
import sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.desktop.lifecycle import LocalServiceSupervisor

class TestP018Lifecycle(unittest.TestCase):
    def test_a1_a2_start_stale_recovery_and_emergency_stop(self):
        with tempfile.TemporaryDirectory() as d:
            sup = LocalServiceSupervisor(Path(d), max_restarts=2)
            self.assertEqual(sup.start(now_ts=100.0), "RUNNING")
            # Healthy lock blocks duplicate start
            with self.assertRaises(RuntimeError):
                sup.start(now_ts=110.0)
            # Stale lock recovers cleanly
            self.assertEqual(sup.start(now_ts=200.0), "RUNNING")
            self.assertEqual(sup.restarts, 1)
            self.assertEqual(sup.start(now_ts=300.0), "RUNNING")
            self.assertEqual(sup.restarts, 2)
            # Bounded retry ceiling pauses crash loop
            self.assertEqual(sup.start(now_ts=400.0), "CRASH_LOOP_PAUSED")
            self.assertEqual(sup.emergency_stop(), "EMERGENCY_STOPPED")
            self.assertFalse(sup.lock_file.exists())

if __name__ == "__main__":
    res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if res.testsRun > 0 and not res.skipped and res.wasSuccessful() else 1)

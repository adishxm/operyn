#!/usr/bin/env python3
"""Tests for P024 (A1, A2, A3)."""
import sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.identity.permissions import PermissionCenter, PolicyDeniedError

class TestP024Permissions(unittest.TestCase):
    def test_a1_a2_a3_scoped_grants_approvals_untrusted_block_and_estop(self):
        pc = PermissionCenter()
        pc.grant("worker1", "read_file")
        self.assertTrue(pc.authorize("worker1", "read_file"))
        with self.assertRaises(PolicyDeniedError):
            pc.authorize("worker1", "write_file")
        with self.assertRaises(PolicyDeniedError):
            pc.authorize("worker1", "read_file", from_untrusted_data=True)
        # High-impact action needs explicit one-shot approval
        pc.grant("worker1", "git_push")
        with self.assertRaises(PolicyDeniedError):
            pc.authorize("worker1", "git_push")
        pc.record_approval("worker1", "git_push", "owner", "Verified target repo")
        self.assertTrue(pc.authorize("worker1", "git_push"))
        # Second attempt rejected (one-shot consumed)
        with self.assertRaises(PolicyDeniedError):
            pc.authorize("worker1", "git_push")
        # Emergency stop halts everything
        pc.emergency_halted = True
        with self.assertRaises(PolicyDeniedError):
            pc.authorize("worker1", "read_file")

if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun > 0 and not r.skipped and r.wasSuccessful() else 1)

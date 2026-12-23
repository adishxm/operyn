#!/usr/bin/env python3
"""Tests for P021 (A1, A2, A3)."""
import sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.identity.isolation import IsolationError, UserWorkspaceManager

class TestP021Isolation(unittest.TestCase):
    def test_a1_a2_a3_per_user_isolation_blocks_cross_tenant(self):
        with tempfile.TemporaryDirectory() as d:
            wm = UserWorkspaceManager(Path(d))
            wm.write("alice", "notes.txt", "alice-private")
            wm.write("bob", "notes.txt", "bob-private")
            self.assertEqual(wm.read("alice", "notes.txt"), "alice-private")
            self.assertEqual(wm.read("bob", "notes.txt"), "bob-private")
            with self.assertRaises(IsolationError):
                wm.read("bob", "../alice/notes.txt")
            with self.assertRaises(ValueError):
                wm.user_root("../escape")

if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun > 0 and not r.skipped and r.wasSuccessful() else 1)

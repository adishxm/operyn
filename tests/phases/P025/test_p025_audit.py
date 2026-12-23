#!/usr/bin/env python3
"""Tests for P025 (A1, A2, A3)."""
import sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.identity.audit import AuditLog

class TestP025Audit(unittest.TestCase):
    def test_a1_a2_a3_hash_chain_tamper_export_and_delete(self):
        log = AuditLog()
        log.append("u1", "login", "ok", ts=1.0)
        log.append("u2", "read_file", "doc.md", ts=2.0)
        self.assertTrue(log.verify_chain())
        self.assertEqual(len(log.export_user_data("u1")), 1)
        # Tampering breaks chain verification
        log.events[0]["action"] = "forged"
        self.assertFalse(log.verify_chain())
        log.events[0]["action"] = "login"
        self.assertTrue(log.verify_chain())
        # Deletion redacts detail and invalidates old content digest (recorded as deletion state)
        self.assertEqual(log.delete_user_records("u1"), 1)
        self.assertEqual(log.export_user_data("u1")[0]["detail"], "[DELETED]")

if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun > 0 and not r.skipped and r.wasSuccessful() else 1)

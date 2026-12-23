#!/usr/bin/env python3
"""Tests for P015 (A1, A2, A3)."""
import sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.desktop.workbench import WorkbenchSession

class TestP015Workbench(unittest.TestCase):
    def test_a1_a2_stream_complete_and_cancel(self):
        wb = WorkbenchSession()
        wb.submit_prompt("Build module")
        wb.append_chunk(0, "Hello ")
        wb.append_chunk(1, "Operyn")
        done = wb.finish_stream()
        self.assertEqual(done.content, "Hello Operyn")
        self.assertEqual(done.status, "COMPLETE")
        wb.submit_prompt("Second prompt")
        wb.append_chunk(0, "partial")
        c = wb.cancel_stream()
        self.assertEqual(c.status, "CANCELLED")
    def test_a3_rejects_empty_and_out_of_order_chunks(self):
        wb = WorkbenchSession()
        with self.assertRaises(ValueError):
            wb.submit_prompt("   ")
        wb.submit_prompt("Test")
        wb.append_chunk(0, "a")
        with self.assertRaises(ValueError):
            wb.append_chunk(2, "gap")

if __name__ == "__main__":
    res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if res.testsRun > 0 and not res.skipped and res.wasSuccessful() else 1)

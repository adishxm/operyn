#!/usr/bin/env python3
"""Tests for P016 (A1, A2, A3)."""
import sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.desktop.explorer import ExplorerSecurityError, ProjectExplorer

class TestP016Explorer(unittest.TestCase):
    def test_a1_a2_list_view_artifact_and_bounded_logs(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            (t / "main.py").write_text("print('ok')\n", encoding="utf-8", newline="\n")
            (t / ".env").write_text("SECRET=nope\n", encoding="utf-8")
            ex = ProjectExplorer(t)
            self.assertEqual(ex.list_files(), ["main.py"])
            self.assertIn("print('ok')", ex.read_file_safe("main.py"))
            self.assertEqual(ex.artifact_record("main.py")["bytes"], 12)
            for i in range(250):
                ex.append_log(f"line-{i}", max_lines=200)
            self.assertEqual(len(ex.logs), 200)
    def test_a3_blocks_traversal_and_secret_files(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            (t / ".env").write_text("SECRET=nope\n", encoding="utf-8")
            ex = ProjectExplorer(t)
            with self.assertRaises(ExplorerSecurityError):
                ex.read_file_safe("../outside.txt")
            with self.assertRaises(ExplorerSecurityError):
                ex.read_file_safe(".env")

if __name__ == "__main__":
    res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if res.testsRun > 0 and not res.skipped and res.wasSuccessful() else 1)

"""P071 protected main, release approvals, rollback & provenance gate (batch B3)."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.engineering.protected_main import authorize_main_merge
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        self.assertEqual(authorize_main_merge(True, True, True, "git revert <sha>")["status"], "MERGE_AUTHORIZED")
        with self.assertRaises(PermissionError): authorize_main_merge(True, False, True, "git revert <sha>")
        with self.assertRaises(PermissionError): authorize_main_merge(True, True, False, "git revert <sha>")
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.cce.decisions import DecisionLedger
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        dl = DecisionLedger()
        dl.record_decision("D1", "Use SQLite", "Local", "owner")
        dl.record_decision("D2", "Use WAL", "Concurrency", "owner", supersedes="D1")
        self.assertEqual([d["decision_id"] for d in dl.active_decisions()], ["D2"])
        self.assertEqual(dl.set_preference("theme", "dark")["value"], "dark")
        with self.assertRaises(ValueError): dl.record_decision("D2", "Dup", "x", "x")
        with self.assertRaises(PermissionError): dl.set_preference("k", "v", explicit_user_source=False)
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

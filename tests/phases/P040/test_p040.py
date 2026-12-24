import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.models.quota import QuotaTracker
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        q = QuotaTracker(); q.set_limit("p1", 100)
        self.assertEqual(q.charge("p1", 60), 60)
        with self.assertRaises(RuntimeError): q.charge("p1", 50)
        q.verify_ref_only("vault://model_router/key1")
        with self.assertRaises(PermissionError): q.verify_ref_only("raw-key")
if __name__ == "__main__":
    res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if res.testsRun and not res.skipped and res.wasSuccessful() else 1)

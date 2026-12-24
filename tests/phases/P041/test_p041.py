import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.models.adapter import SimulatedAdapter
from operyn.models.quota import QuotaTracker
from operyn.models.selector import select_model
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        q = QuotaTracker()
        cheap = SimulatedAdapter("cheap", "m1", cost_per_1k=0.001, latency_ms=300)
        fast = SimulatedAdapter("fast", "m2", cost_per_1k=0.01, latency_ms=50)
        self.assertEqual(select_model([cheap, fast], q, 10, prefer_low_cost=True).provider, "cheap")
        self.assertEqual(select_model([cheap, fast], q, 10, prefer_low_cost=False).provider, "fast")
        q.set_limit("cheap", 0); q.set_limit("fast", 0)
        with self.assertRaises(RuntimeError): select_model([cheap, fast], q, 10)
if __name__ == "__main__":
    res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if res.testsRun and not res.skipped and res.wasSuccessful() else 1)

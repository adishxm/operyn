import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.models.adapter import ModelRequest, SimulatedAdapter
from operyn.models.failover import invoke_with_failover
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        req = ModelRequest("task", checkpoint_id="cp-7")
        res = invoke_with_failover([SimulatedAdapter("p1", "m1", available=False), SimulatedAdapter("p2", "m2", available=True)], req)
        self.assertEqual(res["status"], "OK"); self.assertEqual(res["response"].provider, "p2"); self.assertEqual(res["checkpoint_id"], "cp-7")
        paused = invoke_with_failover([SimulatedAdapter("p1", "m1", available=False)], req)
        self.assertEqual(paused["status"], "PAUSED"); self.assertEqual(paused["reason"], "ALL_MODELS_UNAVAILABLE")
if __name__ == "__main__":
    res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if res.testsRun and not res.skipped and res.wasSuccessful() else 1)

"""P045 provider switch & token-efficiency benchmark acceptance (batch B2; simulated adapters)."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.models.adapter import ModelRequest, SimulatedAdapter
from operyn.models.failover import invoke_with_failover
from operyn.models.meter import TokenMeter
from operyn.models.quota import QuotaTracker
from operyn.models.selector import select_model
class T(unittest.TestCase):
    def test_a1_a2_a3_switch_and_pause(self):
        q = QuotaTracker(); q.set_limit("a", 1000); q.set_limit("b", 1000)
        a = SimulatedAdapter("a", "m1", available=False, cost_per_1k=0.001)
        b = SimulatedAdapter("b", "m2", available=True, cost_per_1k=0.002)
        res = invoke_with_failover([a, b], ModelRequest("bench", checkpoint_id="cp-b1"))
        self.assertEqual(res["status"], "OK")
        m = TokenMeter(); r = res["response"]; m.record(r.prompt_tokens, r.completion_tokens, 0.002)
        q.charge(r.provider, r.prompt_tokens + r.completion_tokens)
        self.assertGreater(m.calls, 0)
        self.assertEqual(select_model([b], q, 10).provider, "b")
        # Pause honestly when none available
        paused = invoke_with_failover([a], ModelRequest("bench"))
        self.assertEqual(paused["status"], "PAUSED")
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    print(f"SUMMARY: testsRun={r.testsRun} failures={len(r.failures)} errors={len(r.errors)} skipped={len(r.skipped)}")
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

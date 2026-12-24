"""P072 parallel-builder vs single-agent measured wall-clock & simulated token benchmark (batch B3)."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.engineering.benchmark import run_benchmark
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        res = run_benchmark(["task-one-payload", "task-two-payload", "task-three-payload", "task-four-payload"])
        self.assertEqual(res["task_count"], 4)
        self.assertGreater(res["sequential_ms"], 0)
        self.assertGreater(res["parallel_ms"], 0)
        self.assertFalse(res["token_savings_claimed"])
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

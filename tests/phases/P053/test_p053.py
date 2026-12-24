import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.orchestrator.planner_adapter import LocalDeterministicPlanner, run_planner
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        res = run_planner(LocalDeterministicPlanner(), "feature")
        self.assertEqual(len(res["tasks"]), 3)
        with self.assertRaises(ValueError): run_planner(LocalDeterministicPlanner(), "  ")
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.orchestrator.board import ProgressBoard
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        b = ProgressBoard()
        b.update("t1", "w1", "RUNNING", ts=10)
        b.update("t2", "w2", "BLOCKED", ts=100, blocker="missing creds")
        self.assertEqual(b.stale_tasks(now_ts=100), ["t1"])
        self.assertEqual(b.blocked_tasks(), ["t2"])
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

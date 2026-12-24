import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.orchestrator.recovery import reassign_failed_task
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        r = reassign_failed_task({"id":"t1","worker":"w1","retries":0,"last_checkpoint":"cp1"}, ["w1","w2"])
        self.assertEqual(r["status"], "REASSIGNED"); self.assertEqual(r["worker"], "w2"); self.assertEqual(r["resume_checkpoint"], "cp1")
        b = reassign_failed_task({"id":"t1","worker":"w1","retries":3}, ["w1","w2"], max_retries=3)
        self.assertEqual(b["status"], "BLOCKED_RETRY_CEILING")
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.orchestrator.queue import DurableJobQueue
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        with tempfile.TemporaryDirectory() as d:
            q = DurableJobQueue(Path(d) / "q.db")
            q.enqueue("j1", "work")
            j = q.lease_next("w1", now_ts=10, lease_s=20)
            self.assertEqual(j["worker"], "w1")
            with self.assertRaises(RuntimeError): q.complete("j1", "w2")
            # Expired lease reassigned
            j2 = q.lease_next("w2", now_ts=40, lease_s=20)
            self.assertEqual(j2["worker"], "w2")
            q.complete("j1", "w2")
            self.assertIsNone(q.lease_next("w1", now_ts=50))
            q.close()
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

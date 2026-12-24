"""P060 parallel worker execution & .brain consistency acceptance (batch B3)."""
import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.orchestrator.planner import topological_waves
from operyn.orchestrator.ownership import OwnershipConflictError, OwnershipRegistry
from operyn.orchestrator.queue import DurableJobQueue
from operyn.orchestrator.scheduler import schedule_parallel_wave
from operyn.orchestrator.replan import impacted_tasks
class T(unittest.TestCase):
    def test_a1_a2_a3_parallel_consistency(self):
        tasks = [{"id":"T1","deps":[]},{"id":"T2","deps":["T1"]},{"id":"T3","deps":["T1"]},{"id":"T4","deps":["T2","T3"]}]
        waves = topological_waves(tasks)
        self.assertEqual(waves, [["T1"],["T2","T3"],["T4"]])
        assign = schedule_parallel_wave([{"id":"T2"},{"id":"T3"}], [{"id":"w1"},{"id":"w2"}])
        own = OwnershipRegistry()
        own.claim("w1", "feat/t2", ["mod_a.py"])
        own.claim("w2", "feat/t3", ["mod_b.py"])
        with self.assertRaises(OwnershipConflictError): own.claim("w2", "feat/t3", ["mod_a.py"])
        self.assertEqual(impacted_tasks(tasks, "T2"), ["T2","T4"])
        with tempfile.TemporaryDirectory() as d:
            q = DurableJobQueue(Path(d) / "q.db")
            q.enqueue("T2", "a"); q.enqueue("T3", "b")
            self.assertIsNotNone(q.lease_next(assign[0]["worker_id"], 10))
            self.assertIsNotNone(q.lease_next(assign[1]["worker_id"], 10))
            q.close()
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    print(f"SUMMARY: testsRun={r.testsRun} failures={len(r.failures)} errors={len(r.errors)} skipped={len(r.skipped)}")
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

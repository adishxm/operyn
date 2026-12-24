import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.orchestrator.replan import impacted_tasks
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        tasks = [{"id":"A"},{"id":"B","deps":["A"]},{"id":"C","deps":["B"]},{"id":"D"}]
        self.assertEqual(impacted_tasks(tasks, "A"), ["A","B","C"])
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

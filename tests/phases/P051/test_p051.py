import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.orchestrator.planner import topological_waves
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        self.assertEqual(topological_waves([{"id":"A"},{"id":"B","deps":["A"]},{"id":"C","deps":["A"]},{"id":"D","deps":["B","C"]}]), [["A"],["B","C"],["D"]])
        with self.assertRaises(ValueError): topological_waves([{"id":"A","deps":["B"]},{"id":"B","deps":["A"]}])
        with self.assertRaises(ValueError): topological_waves([{"id":"A","deps":["Z"]}])
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

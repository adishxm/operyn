import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.engineering.pipeline import evaluate_pipeline_gate
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        self.assertEqual(evaluate_pipeline_gate([{"id":"a","exit_code":0,"skipped":0}])["status"], "PASS")
        self.assertEqual(evaluate_pipeline_gate([{"id":"a","exit_code":0,"skipped":1}])["status"], "FAIL")
        with self.assertRaises(ValueError): evaluate_pipeline_gate([])
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

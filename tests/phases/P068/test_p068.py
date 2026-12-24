import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.engineering.regression import verify_no_regression
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        self.assertEqual(verify_no_regression({"t1"}, {"t1","t2"}), ["t2"])
        with self.assertRaises(AssertionError): verify_no_regression({"t1","t2"}, {"t1"})
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

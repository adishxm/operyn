import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.engineering.finalizer import integrate_disjoint
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        self.assertEqual(integrate_disjoint({"w1":{"a.py"},"w2":{"b.py"}})["status"], "INTEGRATED")
        bad = integrate_disjoint({"w1":{"a.py"},"w2":{"a.py"}})
        self.assertEqual(bad["status"], "CONFLICT_BLOCKED")
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

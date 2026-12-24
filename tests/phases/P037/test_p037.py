import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.models.adapter import ModelRequest, SimulatedAdapter
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        ad = SimulatedAdapter("p", "m")
        r = ad.invoke(ModelRequest("hello world"))
        self.assertTrue(r.simulated); self.assertIn("hello world", r.text)
        with self.assertRaises(RuntimeError): SimulatedAdapter("p", "m", available=False).invoke(ModelRequest("x"))
if __name__ == "__main__":
    res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if res.testsRun and not res.skipped and res.wasSuccessful() else 1)

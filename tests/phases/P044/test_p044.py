import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.models.meter import TokenMeter, parse_json_object_bounded
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        m = TokenMeter(); m.record(500, 500, 0.002)
        self.assertEqual(m.calls, 1); self.assertAlmostEqual(m.est_cost_usd, 0.002)
        obj = parse_json_object_bounded('{"plan":"ok"}', {"plan"})
        self.assertEqual(obj["plan"], "ok")
        with self.assertRaises(ValueError): parse_json_object_bounded('{}', {"plan"})
if __name__ == "__main__":
    res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if res.testsRun and not res.skipped and res.wasSuccessful() else 1)

import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.models.recovery import compute_backoff_ms, shrink_prompt_to_budget
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        self.assertEqual(compute_backoff_ms(0), 100)
        self.assertEqual(compute_backoff_ms(10, cap_ms=1500), 1500)
        out = shrink_prompt_to_budget("a" * 200, max_chars=50)
        self.assertLessEqual(len(out), 50)
        self.assertIn("TRIMMED_FOR_LIMIT", out)
        with self.assertRaises(ValueError): compute_backoff_ms(-1)
if __name__ == "__main__":
    res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if res.testsRun and not res.skipped and res.wasSuccessful() else 1)

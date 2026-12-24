import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.orchestrator.worker_plan import build_worker_plan
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        wp = build_worker_plan("T1", "w1", ["b.py", "a.py", "a.py"], ["A1"], "P004")
        self.assertEqual(wp["owned_files"], ["a.py", "b.py"]); self.assertFalse(wp["direct_main_write_allowed"])
        with self.assertRaises(ValueError): build_worker_plan("", "w1", ["a.py"], ["A1"], "P004")
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

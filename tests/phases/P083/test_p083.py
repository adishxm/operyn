import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.gpu.compat import check_gpu_compatibility
class T(unittest.TestCase):
    def test_a(self):
        res = check_gpu_compatibility()
        self.assertIn(res["mode"], {"GPU_OPTIONAL", "CPU_ONLY"})
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

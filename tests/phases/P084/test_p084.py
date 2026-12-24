import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.gpu.vram import fits_vram
class T(unittest.TestCase):
    def test_a(self):
        self.assertTrue(fits_vram(3000, 5800)["fits"])
        self.assertEqual(fits_vram(7000, 5800)["fallback"], "CPU_ONLY")
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

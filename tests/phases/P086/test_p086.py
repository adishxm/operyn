import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.gpu.scheduler import GpuSlotScheduler
class T(unittest.TestCase):
    def test_a(self):
        s = GpuSlotScheduler(max_slots=1)
        self.assertEqual(s.acquire("j1"), "GPU")
        self.assertEqual(s.acquire("j2"), "CPU_ONLY_FALLBACK")
        s.release("j1")
        self.assertEqual(s.acquire("j3"), "GPU")
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

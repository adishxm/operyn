"""P087 multi-workspace CPU/GPU load & thermal verification (batch B3; live snapshot)."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.gpu.compat import check_gpu_compatibility
from operyn.gpu.scheduler import GpuSlotScheduler
from operyn.runtime.inventory import get_live_inventory
class T(unittest.TestCase):
    def test_a(self):
        inv = get_live_inventory()
        c = check_gpu_compatibility()
        self.assertIn(c["mode"], {"GPU_OPTIONAL", "CPU_ONLY"})
        s = GpuSlotScheduler(max_slots=1)
        self.assertEqual(s.acquire("ws1"), "GPU")
        self.assertEqual(s.acquire("ws2"), "CPU_ONLY_FALLBACK")
        s.release("ws1")
        if inv["gpu"].get("gpu_present"):
            self.assertLess(inv["gpu"]["temperature_c"], 95)
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

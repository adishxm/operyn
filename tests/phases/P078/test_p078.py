import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.runtime.capacity import compute_max_workspaces
class T(unittest.TestCase):
    def test_a(self):
        self.assertEqual(compute_max_workspaces(1100.0, 32.0), 0)
        self.assertEqual(compute_max_workspaces(4096.0, 20.0, per_ws_ram_mib=512.0, per_ws_disk_gb=2.0), 2)
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

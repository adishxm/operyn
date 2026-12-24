import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.gpu.router import route_task
class T(unittest.TestCase):
    def test_a(self):
        self.assertEqual(route_task("embedding", True, True), "GPU")
        self.assertEqual(route_task("embedding", True, False), "CPU_ONLY")
        with self.assertRaises(ValueError): route_task("general_vm_os", True, True)
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

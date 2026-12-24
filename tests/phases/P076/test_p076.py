import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.runtime.egress import check_egress
class T(unittest.TestCase):
    def test_a(self):
        with self.assertRaises(PermissionError): check_egress("example.com", {"example.com"}, offline_mode=True)
        self.assertTrue(check_egress("api.ok.local", {"api.ok.local"}, offline_mode=False))
        with self.assertRaises(PermissionError): check_egress("evil.example", {"api.ok.local"}, offline_mode=False)
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

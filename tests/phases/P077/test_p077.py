import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.runtime.quotas import WorkspaceQuota
class T(unittest.TestCase):
    def test_a(self):
        q = WorkspaceQuota(2, 512, 256, 60)
        q.enforce(2, 512, 256, 60)
        with self.assertRaises(PermissionError): q.enforce(4, 512, 256, 60)
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

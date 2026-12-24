import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.runtime.enrollment import LocalNodeEnrollment
class T(unittest.TestCase):
    def test_a(self):
        e = LocalNodeEnrollment(); tok = e.enroll("n1", "u1")
        self.assertTrue(e.authenticate("n1", tok))
        with self.assertRaises(PermissionError): e.authenticate("n1", "bad")
        e.revoke("n1")
        with self.assertRaises(PermissionError): e.authenticate("n1", tok)
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

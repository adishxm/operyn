import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.cce.registry import ArtifactRegistry
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        reg = ArtifactRegistry()
        reg.register("a.py", b"v1", "r1", "w1")
        reg.register("a.py", b"v2", "r2", "w1")
        self.assertEqual(reg.latest("a.py")["revision"], "r2")
        self.assertTrue(reg.verify_bytes("a.py", b"v2"))
        self.assertFalse(reg.verify_bytes("a.py", b"v1"))
        with self.assertRaises(KeyError): reg.latest("missing.py")
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

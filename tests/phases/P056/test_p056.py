import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.orchestrator.ownership import OwnershipConflictError, OwnershipRegistry
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        o = OwnershipRegistry()
        o.claim("w1", "feat/a", ["a.py"])
        with self.assertRaises(OwnershipConflictError): o.claim("w2", "feat/b", ["a.py"])
        with self.assertRaises(OwnershipConflictError): o.claim("w2", "main", ["b.py"])
        o.release_worker("w1")
        o.claim("w2", "feat/a", ["a.py"])
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

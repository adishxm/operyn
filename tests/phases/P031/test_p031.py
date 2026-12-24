import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.cce.indexer import IncrementalIndexer
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d); (t / "a.py").write_text("x=1\n", encoding="utf-8"); (t / ".env").write_text("S=1\n", encoding="utf-8")
            ix = IncrementalIndexer(t)
            self.assertEqual(ix.scan()["added"], ["a.py"])
            (t / "a.py").write_text("x=2\n", encoding="utf-8")
            self.assertEqual(ix.scan()["updated"], ["a.py"])
            (t / "a.py").unlink()
            self.assertEqual(ix.scan()["deleted"], ["a.py"])
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

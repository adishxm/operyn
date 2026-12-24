import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.runtime.snapshot import restore_dir, snapshot_dir
class T(unittest.TestCase):
    def test_a(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "src"; src.mkdir(); (src / "a.txt").write_text("hi\n", encoding="utf-8", newline="\n")
            snap = snapshot_dir(src)
            dst = Path(d) / "dst"; restore_dir(dst, snap)
            self.assertEqual((dst / "a.txt").read_text(encoding="utf-8"), "hi\n")
            snap["digest"] = "0" * 64
            with self.assertRaises(ValueError): restore_dir(Path(d) / "bad", snap)
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

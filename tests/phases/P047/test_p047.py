import subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.builder.editor import ScopedRepoEditor
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            subprocess.run(["git", "init", "-b", "main"], cwd=t, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "t"], cwd=t, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=t, check=True, capture_output=True)
            ed = ScopedRepoEditor(t)
            ed.write_file("src/a.py", "x=1\n")
            sha = ed.checkpoint_commit("init")
            self.assertEqual(len(sha), 40)
            with self.assertRaises(PermissionError): ed.write_file("../escape.py", "bad")
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

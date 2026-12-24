import subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.engineering.branches import create_worker_branch
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            subprocess.run(["git", "init", "-b", "main"], cwd=t, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "t"], cwd=t, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=t, check=True, capture_output=True)
            (t / "f").write_text("1\n"); subprocess.run(["git", "add", "f"], cwd=t, check=True); subprocess.run(["git", "commit", "-m", "i"], cwd=t, check=True, capture_output=True)
            self.assertEqual(create_worker_branch(t, "worker/t1"), "worker/t1")
            with self.assertRaises(PermissionError): create_worker_branch(t, "main")
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

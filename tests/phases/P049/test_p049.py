import subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.builder.loop import run_build_test_fix_loop
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            subprocess.run(["git", "init", "-b", "main"], cwd=t, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "t"], cwd=t, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=t, check=True, capture_output=True)
            (t / "t.py").write_text("from app import add; assert add(2,3)==5\n", encoding="utf-8")
            res = run_build_test_fix_loop(t, "app.py", ["def add(a,b): return a-b\n", "def add(a,b): return a+b\n"], [sys.executable, "t.py"])
            self.assertEqual(res["status"], "VERIFIED_PASS"); self.assertEqual(len(res["attempts"]), 2); self.assertEqual(len(res["commit"]), 40)
            bad = run_build_test_fix_loop(t, "app.py", ["def add(a,b): return 0\n", "def add(a,b): return 1\n"], [sys.executable, "t.py"], max_retries=2)
            self.assertEqual(bad["status"], "BLOCKED_RETRY_CEILING")
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.builder.runner import run_controlled_command
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        with tempfile.TemporaryDirectory() as d:
            r = run_controlled_command([sys.executable, "-c", "print('ok')"], Path(d))
            self.assertEqual(r["exit_code"], 0); self.assertEqual(r["stdout"].strip(), "ok"); self.assertEqual(len(r["stdout_sha256"]), 64)
            with self.assertRaises(PermissionError): run_controlled_command(["curl", "http://example.invalid"], Path(d))
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

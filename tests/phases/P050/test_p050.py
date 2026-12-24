"""P050 Single-Agent Desktop Builder End-to-End Gate (batch B2-FOUNDATION-LOCAL)."""
import subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.builder.requirements import draft_spec
from operyn.builder.loop import run_build_test_fix_loop
from operyn.cce.history import EventSourcedStore
from operyn.models.adapter import ModelRequest, SimulatedAdapter
from operyn.models.failover import invoke_with_failover
from operyn.desktop.shell import run_smoke_test
class T(unittest.TestCase):
    def test_a1_a2_a3_full_vertical_slice(self):
        # 1. Desktop shell launches & closes with no external web service
        self.assertFalse(run_smoke_test()["requires_external_web_service"])
        # 2. Prompt -> spec
        spec = draft_spec("Create add function with automated unit test")
        self.assertEqual(spec["status"], "SPEC_READY")
        # 3. Model router (simulated) responds with checkpoint ref
        mres = invoke_with_failover([SimulatedAdapter("sim", "v1")], ModelRequest(spec["raw_prompt"], checkpoint_id="cp-v1"))
        self.assertEqual(mres["status"], "OK")
        # 4. Isolated workspace: build -> fail -> repair -> test pass -> git checkpoint + CCE persistence
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            subprocess.run(["git", "init", "-b", "main"], cwd=t, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "t"], cwd=t, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "t@example.invalid"], cwd=t, check=True, capture_output=True)
            (t / "verify.py").write_text("from calc import add; assert add(10, 5) == 15\n", encoding="utf-8")
            out = run_build_test_fix_loop(t, "calc.py", ["def add(a,b): return 0\n", "def add(a,b): return a + b\n"], [sys.executable, "verify.py"])
            self.assertEqual(out["status"], "VERIFIED_PASS")
            store = EventSourcedStore(t / "cce.db")
            store.save_checkpoint("slice-001", "demo", {"commit": out["commit"], "status": out["status"]})
            self.assertEqual(store.load_checkpoint("slice-001")["commit"], out["commit"])
            store.close()
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    print(f"SUMMARY: testsRun={r.testsRun} failures={len(r.failures)} errors={len(r.errors)} skipped={len(r.skipped)}")
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)

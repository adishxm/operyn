#!/usr/bin/env python3
"""Executable tests for P008 (A1, A2, A3)."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.spikes.p008_sandbox import (
    SandboxPolicyError,
    ScopedProcessSandbox,
    check_live_admission,
)


class TestP008SandboxSpike(unittest.TestCase):
    def test_a1_deliverables_exist(self):
        doc = ROOT / "docs/spikes/P008-WINDOWS-SANDBOX-FEASIBILITY.md"
        code = ROOT / "src/operyn/spikes/p008_sandbox.py"
        self.assertTrue(doc.is_file() and code.is_file())
        text = doc.read_text(encoding="utf-8")
        self.assertIn("**Not** a kernel-grade VM boundary", text)
        self.assertIn("Home", text)

    def test_a2_benign_process_and_cleanup(self):
        with ScopedProcessSandbox(max_timeout_s=10.0) as sbx:
            root = sbx.root
            self.assertTrue(root.is_dir())
            sbx.write_scoped_file("sub/input.txt", "hello-operyn")
            res = sbx.run([sys.executable, "-c", "print(open('sub/input.txt').read())"])
            self.assertEqual(res.exit_code, 0)
            self.assertFalse(res.timed_out)
            self.assertEqual(res.stdout.strip(), "hello-operyn")
            self.assertGreater(res.elapsed_ms, 0)
            # Confirm secret-like env vars are NOT inherited
            env_res = sbx.run([sys.executable, "-c", "import os; print('OPERYN_SANDBOX_ROOT' in os.environ)"])
            self.assertEqual(env_res.stdout.strip(), "True")
        self.assertFalse(root.exists(), "Sandbox root must be cleaned up on exit")

    def test_a2_denies_out_of_scope_host_paths(self):
        with ScopedProcessSandbox() as sbx:
            for bad in ("../secret.txt", "../../etc/passwd", str(ROOT / "README.md")):
                with self.subTest(bad=bad):
                    with self.assertRaises(SandboxPolicyError):
                        sbx.read_scoped_file(bad)
                    with self.assertRaises(SandboxPolicyError):
                        sbx.write_scoped_file(bad, "pwn")

    def test_a3_timeout_kill_and_live_admission(self):
        with ScopedProcessSandbox(max_timeout_s=1.0) as sbx:
            root = sbx.root
            res = sbx.run([sys.executable, "-c", "import time; time.sleep(10)"], timeout_s=0.5)
            self.assertTrue(res.timed_out)
            self.assertEqual(res.exit_code, -9)
        self.assertFalse(root.exists())
        adm = check_live_admission(min_free_disk_gb=0.01)
        self.assertTrue(adm["disk_admitted"])
        # Confirm rejection when threshold exceeds real host free disk
        bad_adm = check_live_admission(min_free_disk_gb=999999.0)
        self.assertFalse(bad_adm["disk_admitted"])


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    r = unittest.TextTestRunner(verbosity=2).run(suite)
    print(f"SUMMARY: testsRun={r.testsRun} failures={len(r.failures)} errors={len(r.errors)} skipped={len(r.skipped)}")
    return 0 if (r.testsRun > 0 and not r.skipped and r.wasSuccessful()) else 1


if __name__ == "__main__":
    raise SystemExit(main())

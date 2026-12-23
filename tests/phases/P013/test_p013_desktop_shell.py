#!/usr/bin/env python3
"""Executable tests for P013 (A1, A2, A3)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from operyn.desktop.shell import DesktopAppState, run_smoke_test
import build_desktop


class TestP013DesktopShell(unittest.TestCase):
    def test_a1_reproducible_build_and_lockfile(self):
        self.assertTrue((ROOT / "requirements-lock.txt").is_file())
        with tempfile.TemporaryDirectory() as d:
            m1 = build_desktop.build(Path(d) / "m1.json")
            m2 = build_desktop.build(Path(d) / "m2.json")
            self.assertEqual(m1["files_sha256"], m2["files_sha256"])
            self.assertEqual(m1["external_deps"], [])

    def test_a2_launch_close_relaunch_without_external_service(self):
        proc = subprocess.run(
            [sys.executable, "src/operyn/desktop/shell.py", "--smoke-test"],
            cwd=ROOT, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        snap = json.loads(proc.stdout)
        self.assertEqual(snap["status"], "STOPPED")
        self.assertEqual(snap["launch_count"], 2)
        self.assertFalse(snap["requires_external_web_service"])
        self.assertEqual(snap["events"], ["LAUNCH#1", "CLOSE#1", "LAUNCH#2", "CLOSE#2"])

    def test_a3_invalid_lifecycle_transitions_rejected(self):
        s = DesktopAppState()
        with self.assertRaises(RuntimeError):
            s.close()
        s.launch()
        with self.assertRaises(RuntimeError):
            s.launch()
        s.close()


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    r = unittest.TextTestRunner(verbosity=2).run(suite)
    print(f"SUMMARY: testsRun={r.testsRun} failures={len(r.failures)} errors={len(r.errors)} skipped={len(r.skipped)}")
    return 0 if (r.testsRun > 0 and not r.skipped and r.wasSuccessful()) else 1


if __name__ == "__main__":
    raise SystemExit(main())

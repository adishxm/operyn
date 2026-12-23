#!/usr/bin/env python3
"""P019 Stage 3 end-to-end desktop baseline smoke and build-manifest verification."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import build_desktop
from operyn.desktop.shell import DesktopAppState, run_smoke_test
from operyn.desktop.design_system import NAV_PANELS, TOKENS, WorkspaceRouter, contrast_ratio
from operyn.desktop.workbench import WorkbenchSession
from operyn.desktop.explorer import ProjectExplorer
from operyn.desktop.settings import AppSettings
from operyn.desktop.lifecycle import LocalServiceSupervisor


class TestP019DesktopBaselineSmoke(unittest.TestCase):
    def test_a1_a2_integrated_desktop_baseline_and_manifest(self):
        # Lifecycle + build manifest
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            m = build_desktop.build(t / "manifest.json")
            self.assertEqual(m["artifact"], "operyn-desktop-shell")
            self.assertEqual(m["external_deps"], [])
            # Supervisor + shell + router + settings + workbench + explorer
            sup = LocalServiceSupervisor(t / "state")
            self.assertEqual(sup.start(), "RUNNING")
            snap = run_smoke_test()
            self.assertFalse(snap["requires_external_web_service"])
            self.assertGreaterEqual(contrast_ratio(TOKENS["fg_primary"], TOKENS["bg_primary"]), 4.5)
            router = WorkspaceRouter()
            for p in NAV_PANELS:
                router.navigate(p)
            settings = AppSettings()
            settings.save(t / "settings.json")
            self.assertEqual(AppSettings.load(t / "settings.json").theme, "dark_high_contrast")
            wb = WorkbenchSession()
            wb.submit_prompt("Verify baseline")
            wb.append_chunk(0, "ready")
            self.assertEqual(wb.finish_stream().content, "ready")
            (t / "ws").mkdir()
            (t / "ws/a.txt").write_text("ok\n", encoding="utf-8", newline="\n")
            self.assertEqual(ProjectExplorer(t / "ws").read_file_safe("a.txt"), "ok\n")
            sup.stop()

    def test_a3_release_check_still_blocked_while_p007_provisional(self):
        import subprocess
        r = subprocess.run([sys.executable, ".brain/brain.py", "release-check"], cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("RELEASE_BLOCKED", r.stderr)


if __name__ == "__main__":
    res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    print(f"SUMMARY: testsRun={res.testsRun} failures={len(res.failures)} errors={len(res.errors)} skipped={len(res.skipped)}")
    raise SystemExit(0 if res.testsRun > 0 and not res.skipped and res.wasSuccessful() else 1)

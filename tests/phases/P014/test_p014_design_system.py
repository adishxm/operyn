#!/usr/bin/env python3
"""Tests for P014 (A1, A2, A3)."""
import sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.desktop.design_system import NAV_PANELS, TOKENS, WorkspaceRouter, contrast_ratio

class TestP014DesignSystem(unittest.TestCase):
    def test_a1_a2_tokens_wcag_contrast_and_navigation(self):
        self.assertGreaterEqual(contrast_ratio(TOKENS["fg_primary"], TOKENS["bg_primary"]), 4.5)
        self.assertGreaterEqual(contrast_ratio(TOKENS["fg_muted"], TOKENS["bg_surface"]), 4.5)
        r = WorkspaceRouter()
        for p in NAV_PANELS:
            self.assertEqual(r.navigate(p), p)
        self.assertEqual(r.back(), "approvals")
    def test_a3_rejects_unknown_panel(self):
        with self.assertRaises(ValueError):
            WorkspaceRouter().navigate("admin_bypass")

if __name__ == "__main__":
    res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if res.testsRun > 0 and not res.skipped and res.wasSuccessful() else 1)

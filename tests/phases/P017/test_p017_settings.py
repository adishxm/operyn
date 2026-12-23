#!/usr/bin/env python3
"""Tests for P017 (A1, A2, A3)."""
import sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.desktop.settings import AppSettings

class TestP017Settings(unittest.TestCase):
    def test_a1_a2_save_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "settings.json"
            s = AppSettings(font_scale=1.25)
            s.save(p)
            loaded = AppSettings.load(p)
            self.assertEqual(loaded.font_scale, 1.25)
            self.assertIn("emergency_stop", loaded.shortcuts)
    def test_a3_rejects_bad_accessibility_reserve_and_shortcut_collision(self):
        with self.assertRaises(ValueError):
            AppSettings(font_scale=5.0).validate()
        with self.assertRaises(ValueError):
            AppSettings(owner_ram_reserve_mib=64).validate()
        with self.assertRaises(ValueError):
            AppSettings(shortcuts={"command_palette": "Ctrl+K"}).validate()
        with self.assertRaises(ValueError):
            AppSettings(shortcuts={"emergency_stop": "Ctrl+K", "command_palette": "Ctrl+K"}).validate()

if __name__ == "__main__":
    res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if res.testsRun > 0 and not res.skipped and res.wasSuccessful() else 1)

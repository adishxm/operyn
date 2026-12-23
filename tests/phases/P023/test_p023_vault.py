#!/usr/bin/env python3
"""Tests for P023 (A1, A2, A3) — fixture vault only."""
import sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.identity.vault_fixture import FixtureVault, VaultError

class TestP023VaultFixture(unittest.TestCase):
    def test_a1_a2_a3_store_resolve_rotate_tamper_and_scope(self):
        v = FixtureVault()
        self.assertEqual(v.mode, "FIXTURE_SIMULATION_ONLY")
        ref = v.store("demo_key", "synthetic-fixture-value-001", scope="model_router")
        self.assertTrue(ref.startswith("vault://model_router/"))
        self.assertEqual(v.resolve(ref, "model_router"), "synthetic-fixture-value-001")
        # Scope isolation
        with self.assertRaises(VaultError):
            v.resolve(ref, "mesh_peer")
        # Key rotation preserves resolution under new key_id
        old_kid = v.entries[ref]["key_id"]
        new_kid = v.rotate_key()
        self.assertNotEqual(old_kid, new_kid)
        self.assertEqual(v.entries[ref]["key_id"], new_kid)
        self.assertEqual(v.resolve(ref, "model_router"), "synthetic-fixture-value-001")
        # Tamper detection
        v.entries[ref]["tag"] = "0" * 64
        with self.assertRaises(VaultError):
            v.resolve(ref, "model_router")

if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun > 0 and not r.skipped and r.wasSuccessful() else 1)

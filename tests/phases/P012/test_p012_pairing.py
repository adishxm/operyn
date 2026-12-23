#!/usr/bin/env python3
"""Executable tests for P012 (A1, A2, A3)."""
import hashlib
import hmac
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.spikes.p012_pairing_spike import PairingError, PairingRegistry


class TestP012PairingSpike(unittest.TestCase):
    def _sig(self, key: bytes, nonce: bytes) -> str:
        return hmac.new(key, nonce, hashlib.sha256).hexdigest()

    def test_a2_consent_separation_auth_revocation_and_shell_block(self):
        reg = PairingRegistry()
        nonce = b"operyn-nonce-001"
        p_member_only = reg.register("peer-a", team_member=True, device_consent=False)
        with self.assertRaises(PairingError):
            reg.verify_handshake("peer-a", nonce, self._sig(p_member_only.secret_key, nonce), "run_tests")
        p_ok = reg.register("peer-b", team_member=True, device_consent=True)
        self.assertTrue(reg.verify_handshake("peer-b", nonce, self._sig(p_ok.secret_key, nonce), "run_tests"))
        # Arbitrary remote shell denied
        with self.assertRaises(PairingError):
            reg.verify_handshake("peer-b", nonce, self._sig(p_ok.secret_key, nonce), "raw_shell")
        # Bad signature denied
        with self.assertRaises(PairingError):
            reg.verify_handshake("peer-b", nonce, "bad-sig", "run_tests")
        # Revocation takes effect immediately on next handshake
        reg.revoke("peer-b")
        with self.assertRaises(PairingError):
            reg.verify_handshake("peer-b", nonce, self._sig(p_ok.secret_key, nonce), "run_tests")

    def test_a1_a3_connectivity_matrix_classification(self):
        reg = PairingRegistry()
        self.assertEqual(reg.classify_connectivity(True, False, False), "DIRECT_LAN_ENCRYPTED")
        self.assertEqual(reg.classify_connectivity(False, True, False), "DIRECT_OVERLAY_ENCRYPTED")
        self.assertEqual(reg.classify_connectivity(False, False, True), "RELAY_FALLBACK_ENCRYPTED")
        self.assertEqual(reg.classify_connectivity(False, False, False), "UNREACHABLE_LOCAL_FALLBACK")
        self.assertTrue((ROOT / "docs/spikes/P012-CONNECTIVITY-MATRIX.md").is_file())


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    r = unittest.TextTestRunner(verbosity=2).run(suite)
    print(f"SUMMARY: testsRun={r.testsRun} failures={len(r.failures)} errors={len(r.errors)} skipped={len(r.skipped)}")
    return 0 if (r.testsRun > 0 and not r.skipped and r.wasSuccessful()) else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Tests for P020 (A1, A2, A3)."""
import sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.identity.profiles import IdentityStore

class TestP020Identity(unittest.TestCase):
    def test_a1_a2_user_device_session_lifecycle(self):
        st = IdentityStore()
        st.create_user("u1", "Builder", "Operyn")
        st.register_device("d1", "u1")
        tok = st.open_session("u1", "d1", ttl_s=60, now_ts=100)
        self.assertEqual(st.validate_session(tok, now_ts=150)["user_id"], "u1")
        st.revoke_session(tok)
        with self.assertRaises(PermissionError):
            st.validate_session(tok, now_ts=150)
    def test_a3_rejects_cross_user_device_and_expired_session(self):
        st = IdentityStore()
        st.create_user("u1", "One")
        st.create_user("u2", "Two")
        st.register_device("d1", "u1")
        with self.assertRaises(PermissionError):
            st.open_session("u2", "d1")
        tok = st.open_session("u1", "d1", ttl_s=10, now_ts=100)
        with self.assertRaises(PermissionError):
            st.validate_session(tok, now_ts=111)

if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun > 0 and not r.skipped and r.wasSuccessful() else 1)

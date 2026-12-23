#!/usr/bin/env python3
"""P026 integrated identity & local data security acceptance suite (provisional review batch B2)."""
import sqlite3, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.identity.profiles import IdentityStore
from operyn.identity.isolation import IsolationError, UserWorkspaceManager
from operyn.identity.vault_fixture import FixtureVault, VaultError
from operyn.identity.permissions import PermissionCenter, PolicyDeniedError
from operyn.identity.audit import AuditLog
from operyn.storage.db import ProjectDatabase

class TestP026IdentitySecurityAcceptance(unittest.TestCase):
    def test_a1_a2_a3_integrated_stage4_security_gate(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            ids = IdentityStore()
            ids.create_user("u1", "Owner")
            ids.register_device("d1", "u1")
            tok = ids.open_session("u1", "d1", ttl_s=60, now_ts=10)
            self.assertEqual(ids.validate_session(tok, now_ts=20)["user_id"], "u1")
            wm = UserWorkspaceManager(t / "ws")
            wm.write("u1", "proj.txt", "secret-fixture")
            with self.assertRaises(IsolationError):
                wm.read("u2", "../u1/proj.txt")
            db = ProjectDatabase(t / "state.db")
            self.assertEqual(db.migrate(), [1, 2, 3])
            with self.assertRaises(sqlite3.IntegrityError):
                db.conn.execute("INSERT INTO tasks VALUES ('t1','no_proj','x','PENDING')")
            db.close()
            v = FixtureVault()
            ref = v.store("api", "synth-01", "router")
            v.rotate_key()
            self.assertEqual(v.resolve(ref, "router"), "synth-01")
            with self.assertRaises(VaultError):
                v.resolve(ref, "other")
            pc = PermissionCenter()
            pc.grant("u1", "external_email_send")
            with self.assertRaises(PolicyDeniedError):
                pc.authorize("u1", "external_email_send")
            with self.assertRaises(PolicyDeniedError):
                pc.authorize("u1", "external_email_send", from_untrusted_data=True)
            log = AuditLog()
            log.append("u1", "gate_check", "ok", ts=10)
            self.assertTrue(log.verify_chain())

if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    print(f"SUMMARY: testsRun={r.testsRun} failures={len(r.failures)} errors={len(r.errors)} skipped={len(r.skipped)}")
    raise SystemExit(0 if r.testsRun > 0 and not r.skipped and r.wasSuccessful() else 1)

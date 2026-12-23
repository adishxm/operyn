#!/usr/bin/env python3
"""Tests for P022 (A1, A2, A3)."""
import sqlite3, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.storage.db import ProjectDatabase

class TestP022Database(unittest.TestCase):
    def test_a1_a2_a3_wal_migrations_fk_and_check_constraints(self):
        with tempfile.TemporaryDirectory() as d:
            db = ProjectDatabase(Path(d) / "operyn.db")
            self.assertEqual(db.migrate(), [1, 2, 3])
            self.assertEqual(db.current_version(), 3)
            # Idempotent re-run
            self.assertEqual(db.migrate(), [])
            mode = db.conn.execute("PRAGMA journal_mode;").fetchone()[0]
            self.assertEqual(mode.lower(), "wal")
            with db.conn:
                db.conn.execute("INSERT INTO projects VALUES ('p1','u1','Operyn','2026-12-24')")
                db.conn.execute("INSERT INTO tasks VALUES ('t1','p1','Init','PENDING')")
            # Foreign key & CHECK enforced
            with self.assertRaises(sqlite3.IntegrityError):
                db.conn.execute("INSERT INTO tasks VALUES ('t2','missing','Bad','PENDING')")
            with self.assertRaises(sqlite3.IntegrityError):
                db.conn.execute("INSERT INTO tasks VALUES ('t3','p1','Bad','INVALID')")
            db.close()

if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun > 0 and not r.skipped and r.wasSuccessful() else 1)

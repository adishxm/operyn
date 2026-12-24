"""P054 durable SQLite WAL worker job queue with leases."""
from __future__ import annotations
import sqlite3
from pathlib import Path

class DurableJobQueue:
    def __init__(self, db_path: Path | str):
        self.conn = sqlite3.connect(str(db_path))
        self.conn.execute("PRAGMA journal_mode=WAL;")
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    status TEXT NOT NULL,
                    worker TEXT,
                    lease_until REAL DEFAULT 0
                );
            """)
    def enqueue(self, job_id: str, payload: str) -> None:
        with self.conn:
            self.conn.execute("INSERT INTO jobs(job_id, payload, status) VALUES (?, ?, 'QUEUED')", (job_id, payload))
    def lease_next(self, worker: str, now_ts: float, lease_s: float = 30.0) -> dict | None:
        row = self.conn.execute(
            "SELECT job_id, payload FROM jobs WHERE status='QUEUED' OR (status='LEASED' AND lease_until < ?) ORDER BY rowid LIMIT 1",
            (now_ts,),
        ).fetchone()
        if not row: return None
        with self.conn:
            self.conn.execute("UPDATE jobs SET status='LEASED', worker=?, lease_until=? WHERE job_id=?", (worker, now_ts + lease_s, row[0]))
        return {"job_id": row[0], "payload": row[1], "worker": worker}
    def complete(self, job_id: str, worker: str) -> None:
        with self.conn:
            cur = self.conn.execute("UPDATE jobs SET status='DONE' WHERE job_id=? AND worker=? AND status='LEASED'", (job_id, worker))
            if cur.rowcount != 1: raise RuntimeError(f"Lease ownership mismatch completing {job_id}")
    def close(self) -> None:
        self.conn.close()

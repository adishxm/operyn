#!/usr/bin/env python3
"""P028 durable message history and event-sourced task checkpoints (SQLite WAL)."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path


class EventSourcedStore:
    def __init__(self, db_path: Path | str):
        self.conn = sqlite3.connect(str(db_path))
        self.conn.execute("PRAGMA journal_mode=WAL;")
        with self.conn:
            self.conn.executescript("""
                CREATE TABLE IF NOT EXISTS messages (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    provenance TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS task_events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS checkpoints (
                    cp_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    state_sha256 TEXT NOT NULL
                );
            """)

    def append_message(self, project_id: str, role: str, content: str, provenance: str = "user_input") -> int:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO messages(project_id, role, content, provenance) VALUES (?,?,?,?)",
                (project_id, role, content, provenance),
            )
            return int(cur.lastrowid)

    def get_messages(self, project_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT seq, role, content, provenance FROM messages WHERE project_id=? ORDER BY seq",
            (project_id,),
        ).fetchall()
        return [{"seq": r[0], "role": r[1], "content": r[2], "provenance": r[3]} for r in rows]

    def append_task_event(self, task_id: str, event_type: str, payload: dict) -> int:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO task_events(task_id, event_type, payload_json) VALUES (?,?,?)",
                (task_id, event_type, json.dumps(payload, sort_keys=True)),
            )
            return int(cur.lastrowid)

    def replay_task_status(self, task_id: str) -> str:
        rows = self.conn.execute(
            "SELECT event_type, payload_json FROM task_events WHERE task_id=? ORDER BY seq",
            (task_id,),
        ).fetchall()
        if not rows:
            raise KeyError(f"Unknown task_id: {task_id}")
        status = "PENDING"
        for etype, pjson in rows:
            data = json.loads(pjson)
            if etype == "STATUS_CHANGED":
                status = data["status"]
        return status

    def save_checkpoint(self, cp_id: str, project_id: str, state: dict) -> str:
        blob = json.dumps(state, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(blob.encode("utf-8")).hexdigest()
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO checkpoints(cp_id, project_id, state_json, state_sha256) VALUES (?,?,?,?)",
                (cp_id, project_id, blob, digest),
            )
        return digest

    def load_checkpoint(self, cp_id: str) -> dict:
        row = self.conn.execute("SELECT state_json, state_sha256 FROM checkpoints WHERE cp_id=?", (cp_id,)).fetchone()
        if not row:
            raise KeyError(f"Unknown checkpoint: {cp_id}")
        actual = hashlib.sha256(row[0].encode("utf-8")).hexdigest()
        if actual != row[1]:
            raise ValueError(f"Corrupt checkpoint digest for {cp_id}")
        return json.loads(row[0])

    def close(self) -> None:
        self.conn.close()

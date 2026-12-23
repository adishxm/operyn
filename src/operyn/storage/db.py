#!/usr/bin/env python3
"""P022 persistent SQLite (WAL mode) project database with versioned schema migrations."""
from __future__ import annotations

import sqlite3
from pathlib import Path

MIGRATIONS: list[tuple[int, str]] = [
    (1, """
        CREATE TABLE IF NOT EXISTS projects (
            project_id TEXT PRIMARY KEY,
            owner_user_id TEXT NOT NULL,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
    """),
    (2, """
        CREATE TABLE IF NOT EXISTS tasks (
            task_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('PENDING','RUNNING','DONE','FAILED','CANCELLED'))
        );
    """),
    (3, """
        CREATE TABLE IF NOT EXISTS audit_events (
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            actor TEXT NOT NULL,
            action TEXT NOT NULL,
            prev_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
    """),
]


class ProjectDatabase:
    def __init__(self, db_path: Path | str):
        self.db_path = str(db_path)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA foreign_keys=ON;")
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT DEFAULT CURRENT_TIMESTAMP);"
        )
        self.conn.commit()

    def migrate(self, target_version: int | None = None) -> list[int]:
        applied = {r[0] for r in self.conn.execute("SELECT version FROM schema_migrations").fetchall()}
        newly_applied = []
        for ver, sql in MIGRATIONS:
            if target_version is not None and ver > target_version:
                break
            if ver in applied:
                continue
            with self.conn:
                self.conn.executescript(sql)
                self.conn.execute("INSERT INTO schema_migrations(version) VALUES (?)", (ver,))
            newly_applied.append(ver)
        return newly_applied

    def current_version(self) -> int:
        row = self.conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
        return int(row[0] or 0)

    def close(self) -> None:
        self.conn.close()

#!/usr/bin/env python3
"""P018 local service lifecycle, stale lock detection, bounded crash recovery & emergency stop."""
from __future__ import annotations

import json
import time
from pathlib import Path


class LocalServiceSupervisor:
    def __init__(self, state_dir: Path, max_restarts: int = 3):
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.lock_file = self.state_dir / "runner.lock.json"
        self.max_restarts = max_restarts
        self.restarts = 0
        self.status = "STOPPED"

    def start(self, now_ts: float | None = None, stale_after_s: float = 30.0) -> str:
        now = time.time() if now_ts is None else now_ts
        if self.lock_file.exists():
            data = json.loads(self.lock_file.read_text(encoding="utf-8"))
            age = now - float(data.get("heartbeat_ts", 0))
            if age < stale_after_s and data.get("status") == "RUNNING":
                raise RuntimeError("Active healthy local service already running")
            # Recover stale lock from prior crash
            if self.restarts >= self.max_restarts:
                self.status = "CRASH_LOOP_PAUSED"
                return self.status
            self.restarts += 1
        self.status = "RUNNING"
        self.lock_file.write_text(json.dumps({"status": "RUNNING", "heartbeat_ts": now, "restarts": self.restarts}) + "\n", encoding="utf-8", newline="\n")
        return self.status

    def stop(self) -> None:
        self.status = "STOPPED"
        if self.lock_file.exists():
            self.lock_file.unlink()

    def emergency_stop(self) -> str:
        self.stop()
        self.status = "EMERGENCY_STOPPED"
        return self.status

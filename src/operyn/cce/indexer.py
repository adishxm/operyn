#!/usr/bin/env python3
"""P031 hierarchical memory and incremental project file indexing."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "build", "dist"}
SECRET_RE = re.compile(r"(?i)(?:^|/)(?:\.env(?:\..*)?|credentials(?:\..*)?|secrets?(?:\..*)?|.*\.(?:pem|key|pfx|p12|kdbx))$")


class IncrementalIndexer:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.index: dict[str, dict] = {}
        self.summaries: dict[str, str] = {}

    def scan(self) -> dict[str, list[str]]:
        added, updated, deleted = [], [], []
        seen = set()
        for p in sorted(self.root.rglob("*")):
            if not p.is_file():
                continue
            rel_parts = p.relative_to(self.root).parts
            if any(part in SKIP_DIRS for part in rel_parts):
                continue
            rel = p.relative_to(self.root).as_posix()
            if SECRET_RE.search(rel):
                continue
            seen.add(rel)
            raw = p.read_bytes()
            h = hashlib.sha256(raw).hexdigest()
            prev = self.index.get(rel)
            if prev is None:
                added.append(rel)
                self.index[rel] = {"sha256": h, "bytes": len(raw), "dir": str(Path(rel).parent.as_posix())}
            elif prev["sha256"] != h:
                updated.append(rel)
                self.index[rel] = {"sha256": h, "bytes": len(raw), "dir": str(Path(rel).parent.as_posix())}
        for old in list(self.index):
            if old not in seen:
                deleted.append(old)
                del self.index[old]
        self._rebuild_dir_summaries()
        return {"added": added, "updated": updated, "deleted": deleted}

    def _rebuild_dir_summaries(self) -> None:
        counts: dict[str, int] = {}
        for info in self.index.values():
            counts[info["dir"]] = counts.get(info["dir"], 0) + 1
        self.summaries = {d: f"{n} indexed file(s)" for d, n in sorted(counts.items())}

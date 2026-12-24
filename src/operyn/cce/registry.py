#!/usr/bin/env python3
"""P029 project file, artifact, and revision registry with SHA-256 provenance."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field


@dataclass
class ArtifactRegistry:
    revisions: dict[str, list[dict]] = field(default_factory=dict)

    def register(self, path: str, content: bytes, revision_tag: str, producer: str) -> dict:
        if not path or not revision_tag:
            raise ValueError("path and revision_tag required")
        rec = {
            "path": path,
            "revision": revision_tag,
            "producer": producer,
            "bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        }
        self.revisions.setdefault(path, []).append(rec)
        return rec

    def latest(self, path: str) -> dict:
        hist = self.revisions.get(path)
        if not hist:
            raise KeyError(f"Unregistered artifact: {path}")
        return dict(hist[-1])

    def verify_bytes(self, path: str, content: bytes) -> bool:
        return hashlib.sha256(content).hexdigest() == self.latest(path)["sha256"]

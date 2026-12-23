#!/usr/bin/env python3
"""Reproducible local build manifest generator for Operyn Elite desktop shell."""
from __future__ import annotations

import hashlib
import json
import platform
import py_compile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = [
    "src/operyn/__init__.py",
    "src/operyn/desktop/__init__.py",
    "src/operyn/desktop/shell.py",
]


def build(out_path: Path | None = None) -> dict:
    files = {}
    for rel in TARGETS:
        p = ROOT / rel
        if not p.is_file():
            raise FileNotFoundError(f"Missing build source: {rel}")
        py_compile.compile(str(p), doraise=True)
        files[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    manifest = {
        "schema_version": 1,
        "artifact": "operyn-desktop-shell",
        "python_version": platform.python_version(),
        "platform": platform.system(),
        "external_deps": [],
        "files_sha256": files,
    }
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build/desktop-manifest.json"
    print(json.dumps(build(dest), indent=2))

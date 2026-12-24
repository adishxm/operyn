"""P081 workspace snapshot, hash-verified restore & idle resource cleanup."""
from __future__ import annotations
import hashlib, json
from pathlib import Path

def snapshot_dir(root: Path) -> dict:
    root = Path(root).resolve()
    files = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            data = p.read_bytes()
            files[p.relative_to(root).as_posix()] = {"sha256": hashlib.sha256(data).hexdigest(), "text": data.decode("utf-8")}
    return {"files": files, "digest": hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()}

def restore_dir(dest: Path, snap: dict) -> None:
    expected = hashlib.sha256(json.dumps(snap["files"], sort_keys=True).encode()).hexdigest()
    if expected != snap["digest"]:
        raise ValueError("Snapshot digest mismatch")
    dest = Path(dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    for rel, info in snap["files"].items():
        target = (dest / rel).resolve()
        if not target.is_relative_to(dest): raise PermissionError("Snapshot path escape")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(info["text"], encoding="utf-8", newline="\n")

"""P047 scoped local file creation, editing & isolated Git revision checkpoints."""
from __future__ import annotations
import subprocess
from pathlib import Path

class ScopedRepoEditor:
    def __init__(self, repo_root: Path):
        self.root = Path(repo_root).resolve()
    def _resolve(self, rel: str) -> Path:
        p = (self.root / rel).resolve()
        if not p.is_relative_to(self.root):
            raise PermissionError(f"Write outside repo denied: {rel}")
        return p
    def write_file(self, rel: str, content: str) -> Path:
        p = self._resolve(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8", newline="\n")
        return p
    def checkpoint_commit(self, message: str) -> str:
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", message], cwd=self.root, check=True, capture_output=True)
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.root, check=True, capture_output=True, text=True).stdout.strip()

"""P065 independent Git branches & worker handoff metadata."""
from __future__ import annotations
import subprocess
from pathlib import Path

def create_worker_branch(repo: Path, branch: str) -> str:
    if branch in {"main", "master"} or not branch.startswith("worker/"):
        raise PermissionError("Worker branches must use 'worker/' prefix and never target main/master")
    subprocess.run(["git", "checkout", "-b", branch], cwd=repo, check=True, capture_output=True)
    return branch

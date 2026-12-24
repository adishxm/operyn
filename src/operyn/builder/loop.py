"""P049 bounded build-test-fix loop with verified user outcome."""
from __future__ import annotations
import sys
from pathlib import Path
from operyn.builder.editor import ScopedRepoEditor
from operyn.builder.runner import run_controlled_command

def run_build_test_fix_loop(repo_root: Path, rel_file: str, revisions: list[str], test_argv: list[str], max_retries: int = 3) -> dict:
    if not revisions or max_retries < 1:
        raise ValueError("revisions and max_retries>=1 required")
    editor = ScopedRepoEditor(repo_root)
    attempts = []
    for idx, code in enumerate(revisions[:max_retries], 1):
        editor.write_file(rel_file, code)
        res = run_controlled_command(test_argv, repo_root)
        attempts.append({"attempt": idx, "exit_code": res["exit_code"], "stdout_sha256": res["stdout_sha256"]})
        if res["exit_code"] == 0:
            sha = editor.checkpoint_commit(f"verified build attempt {idx}")
            return {"status": "VERIFIED_PASS", "attempts": attempts, "commit": sha}
    return {"status": "BLOCKED_RETRY_CEILING", "attempts": attempts, "commit": None}

#!/usr/bin/env python3
"""Real isolated Git worktrees & conflict-safe integration branches.

Every parallel worker runs inside its own physical directory via `git worktree add -b worker/...`.
NEVER commits to, checks out, or modifies protected branches (`main` / `master`).
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

PROTECTED_BRANCHES = {"main", "master"}


def _git(args: list[str], cwd: Path, timeout_s: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=Path(cwd).resolve(),
        capture_output=True,
        text=True,
        timeout=timeout_s,
        shell=False,
    )


def ensure_safe_worker_branch(branch: str) -> str:
    clean = (branch or "").strip()
    if clean in PROTECTED_BRANCHES or not clean.startswith("worker/"):
        raise PermissionError(f"Refusing protected or non-worker branch: {clean!r}")
    return clean


def get_head_sha(repo_root: Path) -> str:
    res = _git(["rev-parse", "HEAD"], repo_root)
    if res.returncode != 0:
        raise RuntimeError(f"git rev-parse HEAD failed: {res.stderr.strip()}")
    return res.stdout.strip()


def get_current_branch(repo_root: Path) -> str:
    res = _git(["rev-parse", "--abbrev-ref", "HEAD"], repo_root)
    if res.returncode != 0:
        raise RuntimeError(f"git rev-parse --abbrev-ref HEAD failed: {res.stderr.strip()}")
    return res.stdout.strip()


def is_git_repo(path: Path) -> bool:
    return (Path(path).resolve() / ".git").exists()


def create_task_worktree(
    repo_root: Path,
    worktree_root: Path,
    branch_name: str,
    base_ref: str = "HEAD",
) -> Path:
    """Create an isolated git worktree on a fresh `worker/*` branch."""
    rp = Path(repo_root).resolve()
    branch = ensure_safe_worker_branch(branch_name)
    wt = Path(worktree_root).resolve()
    if wt.exists():
        remove_worktree(rp, wt)
    wt.parent.mkdir(parents=True, exist_ok=True)
    # Remove stale branch ref only if it starts with worker/ and isn't checked out
    _git(["branch", "-D", branch], rp)
    res = _git(["worktree", "add", "-b", branch, str(wt), base_ref], rp)
    if res.returncode != 0:
        raise RuntimeError(f"git worktree add failed for {branch}: {res.stderr.strip()}")
    return wt


def commit_worktree(worktree_path: Path, message: str, owned_files: list[str] | None = None) -> str | None:
    """Stage authorized modified/new files inside a worker/* worktree and commit them.

    Returns the new commit SHA, or None if there were no changes to commit.
    """
    wt = Path(worktree_path).resolve()
    branch = ensure_safe_worker_branch(get_current_branch(wt))
    if owned_files:
        clean_owned = []
        for f in owned_files:
            if not f or f.startswith("__"):
                continue
            nf = f.replace("\\", "/").strip()
            while nf.startswith("./"):
                nf = nf[2:]
            if nf and not nf.startswith("..") and ".." not in Path(nf).parts:
                clean_owned.append(nf)
        # Stage only existing owned files (or deletions of owned files)
        for rel in clean_owned:
            _git(["add", "-A", "--", rel], wt)
    else:
        _git(["add", "-A"], wt)

    status = _git(["diff", "--cached", "--name-only"], wt)
    if not status.stdout.strip():
        return None
    commit = _git(["commit", "-m", message], wt)
    if commit.returncode != 0:
        raise RuntimeError(f"git commit failed on {branch}: {commit.stderr.strip()}")
    return get_head_sha(wt)


def remove_worktree(repo_root: Path, worktree_path: Path) -> None:
    """Force-remove a disposable worktree directory and prune git worktree metadata."""
    rp = Path(repo_root).resolve()
    wt = Path(worktree_path).resolve()
    _git(["worktree", "remove", "--force", str(wt)], rp)
    if wt.exists():
        shutil.rmtree(wt, ignore_errors=True)
    _git(["worktree", "prune"], rp)


def integrate_worker_branches(
    repo_root: Path,
    integration_dir: Path,
    integration_branch: str,
    worker_commits: list[dict[str, str]],
    base_ref: str = "HEAD",
) -> dict[str, Any]:
    """Merge worker/* commits into an isolated integration worktree and return diff + conflict info.

    `worker_commits`: list of {"task_id": ..., "worker_id": ..., "branch": ..., "commit_sha": ...}.
    """
    rp = Path(repo_root).resolve()
    branch = ensure_safe_worker_branch(integration_branch)
    wt = create_task_worktree(rp, integration_dir, branch, base_ref=base_ref)
    merged: list[dict[str, str]] = []
    conflicts: list[dict[str, Any]] = []

    for item in worker_commits:
        csha = (item.get("commit_sha") or "").strip()
        if not csha:
            continue
        mres = _git(["merge", "--no-ff", "--no-edit", csha], wt)
        if mres.returncode != 0:
            # Capture exact conflicted files & abort merge cleanly
            c_files_res = _git(["diff", "--name-only", "--diff-filter=U"], wt)
            c_files = [ln.strip() for ln in c_files_res.stdout.splitlines() if ln.strip()]
            _git(["merge", "--abort"], wt)
            conflicts.append({
                "task_id": item.get("task_id", ""),
                "worker_id": item.get("worker_id", ""),
                "branch": item.get("branch", ""),
                "commit_sha": csha,
                "files": c_files,
                "detail": (mres.stderr or mres.stdout).strip()[:400],
            })
        else:
            merged.append({
                "task_id": item.get("task_id", ""),
                "worker_id": item.get("worker_id", ""),
                "branch": item.get("branch", ""),
                "commit_sha": csha,
            })

    diff_res = _git(["diff", base_ref], wt)
    head_sha = get_head_sha(wt)
    changed_files_res = _git(["diff", "--name-only", base_ref], wt)
    changed_files = [ln.strip() for ln in changed_files_res.stdout.splitlines() if ln.strip()]

    return {
        "status": "CONFLICT_BLOCKED" if conflicts else "INTEGRATED",
        "worktree_path": str(wt),
        "branch": branch,
        "base_ref": base_ref,
        "head_sha": head_sha,
        "merged": merged,
        "conflicts": conflicts,
        "changed_files": changed_files,
        "diff": diff_res.stdout if diff_res.returncode == 0 else "",
    }

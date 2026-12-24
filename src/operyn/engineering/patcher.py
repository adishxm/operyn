"""P063 scoped patch generation, reviewable unified diffs & safe file writes."""
from __future__ import annotations
import difflib

def make_unified_diff(path: str, old_text: str, new_text: str) -> str:
    return "".join(difflib.unified_diff(
        old_text.splitlines(keepends=True),
        new_text.splitlines(keepends=True),
        fromfile=f"a/{path}",
        tofile=f"b/{path}",
    ))

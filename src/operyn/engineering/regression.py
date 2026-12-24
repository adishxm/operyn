"""P068 evidence-based diagnose-fix-retest & regression guard."""
from __future__ import annotations

def verify_no_regression(before_passed: set[str], after_passed: set[str]) -> list[str]:
    regressed = sorted(before_passed - after_passed)
    if regressed:
        raise AssertionError(f"Regression detected in previously passing tests: {regressed}")
    return sorted(after_passed - before_passed)

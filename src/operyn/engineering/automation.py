"""P066 unit/lint/build/API contract test automation helper."""
from __future__ import annotations
import py_compile, subprocess, sys
from pathlib import Path

def check_python_syntax_and_run(target_py: Path, test_py: Path) -> dict:
    py_compile.compile(str(target_py), doraise=True)
    r = subprocess.run([sys.executable, str(test_py)], capture_output=True, text=True, timeout=30)
    return {"syntax_ok": True, "test_exit": r.returncode, "passed": r.returncode == 0}

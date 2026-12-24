"""P062 language/framework discovery & project scaffold generator."""
from __future__ import annotations
from pathlib import Path

MARKERS = {
    "pyproject.toml": "python", "requirements.txt": "python",
    "package.json": "javascript_typescript", "Cargo.toml": "rust",
    "go.mod": "go",
}

def discover_stack(root: Path) -> list[str]:
    root = Path(root)
    langs = {lang for fname, lang in MARKERS.items() if (root / fname).is_file()}
    if any(root.rglob("*.py")):
        langs.add("python")
    return sorted(langs)

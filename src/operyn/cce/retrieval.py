#!/usr/bin/env python3
"""P032 dependency-aware Python AST symbol & import retrieval."""
from __future__ import annotations

import ast
from pathlib import Path


def extract_symbols_and_imports(py_path: Path) -> dict:
    tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    imports: list[str] = []
    symbols: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            symbols.append(node.name)
    return {"path": str(py_path.name), "imports": sorted(set(imports)), "symbols": sorted(set(symbols))}


def retrieve_related(root: Path, query_symbol: str) -> list[str]:
    matches = []
    for p in sorted(Path(root).rglob("*.py")):
        info = extract_symbols_and_imports(p)
        if query_symbol in info["symbols"] or any(query_symbol in imp for imp in info["imports"]):
            matches.append(p.relative_to(root).as_posix())
    return matches

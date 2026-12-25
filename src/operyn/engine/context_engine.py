#!/usr/bin/env python3
"""Live Continuous Context Engine (CCE) retrieval, compaction & measured token telemetry.

Connects Operyn's existing CCE primitives (packer, retrieval, compactor, corrections)
directly into Planner, Orchestrator, Worker, Finalizer, and Chat model calls.

Measures BOTH:
  - scoped_tokens: tokens actually injected into the model call
  - full_context_tokens: baseline tokens if full repo + full chat history were sent
Never claims savings without real measured counts.
"""
from __future__ import annotations

import ast
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from operyn.cce.compactor import compact_history
from operyn.cce.corrections import MemoryFactStore
from operyn.cce.packer import SECRET_INLINE_RE, estimate_tokens, pack_context
from operyn.engine.evidence import IGNORE_DIRS

TEXT_EXTENSIONS = {".py", ".js", ".ts", ".jsx", ".tsx", ".json", ".md", ".yaml", ".yml", ".toml", ".txt", ".cfg", ".ini"}
MAX_FILE_BYTES_SCAN = 128_000


def _tokenize_query(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zA-Z_][a-zA-Z0-9_]{2,}", text.lower()) if w not in {"the", "and", "for", "with", "that", "this", "from", "into", "all", "are", "not"}}


def _extract_py_deps(py_path: Path, text: str) -> tuple[list[str], list[str]]:
    """Return (imports, defined_symbols) safely even on syntax errors."""
    try:
        tree = ast.parse(text, filename=str(py_path))
    except SyntaxError:
        return [], []
    imports: list[str] = []
    symbols: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            symbols.append(node.name)
    return sorted(set(imports)), sorted(set(symbols))


def scan_project_index(root: Path) -> list[dict[str, Any]]:
    """Incrementally collect safe, secret-filtered metadata & content lengths for project files."""
    rp = Path(root).resolve()
    if not rp.is_dir():
        return []
    entries: list[dict[str, Any]] = []
    for p in sorted(rp.rglob("*")):
        if not p.is_file():
            continue
        rel_parts = p.relative_to(rp).parts
        if any(part in IGNORE_DIRS for part in rel_parts):
            continue
        if p.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        try:
            raw_size = p.stat().st_size
            if raw_size > MAX_FILE_BYTES_SCAN:
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if SECRET_INLINE_RE.search(text):
            continue
        rel = p.relative_to(rp).as_posix()
        imports, symbols = _extract_py_deps(p, text) if p.suffix.lower() == ".py" else ([], [])
        entries.append({
            "rel_path": rel,
            "size": raw_size,
            "tokens": estimate_tokens(text),
            "imports": imports,
            "symbols": symbols,
            "text": text,
        })
    return entries


@dataclass
class ContextBundle:
    role: str
    query: str
    prompt_block: str
    included_files: list[str]
    provenance_ids: list[str]
    dropped_items: list[dict[str, Any]]
    scoped_tokens: int
    full_context_tokens: int
    tokens_saved: int
    savings_pct: float
    compacted_messages: int
    critical_facts_retained: int
    user_corrections: list[dict[str, Any]] = field(default_factory=list)

    def telemetry(self) -> dict[str, Any]:
        return {
            "role": self.role,
            "scoped_tokens": self.scoped_tokens,
            "full_context_tokens": self.full_context_tokens,
            "tokens_saved": self.tokens_saved,
            "savings_pct": self.savings_pct,
            "included_files": self.included_files,
            "provenance_count": len(self.provenance_ids),
            "dropped_count": len(self.dropped_items),
            "compacted_messages": self.compacted_messages,
            "critical_facts_retained": self.critical_facts_retained,
            "corrections_count": len(self.user_corrections),
        }


def build_scoped_context(
    project_root: Path | None,
    *,
    role: str,
    query: str,
    messages: list[dict[str, Any]] | None = None,
    decisions: list[dict[str, Any]] | None = None,
    fact_store: MemoryFactStore | None = None,
    task_owned_files: list[str] | None = None,
    max_tokens: int = 2400,
    max_recent_messages: int = 6,
) -> ContextBundle:
    """Build a bounded, provenance-tagged, secret-safe context block for any agent role."""
    msgs = list(messages or [])
    decs = list(decisions or [])
    owned = set()
    for f in (task_owned_files or []):
        if f and not f.startswith("__"):
            nf = f.replace("\\", "/").strip()
            while nf.startswith("./"):
                nf = nf[2:]
            owned.add(nf)
    q_terms = _tokenize_query(query)

    # Index project files (excludes secrets & ignored dirs)
    files_idx = scan_project_index(project_root) if project_root else []

    # Compute genuine baseline full-context cost (all indexed files + all messages + all decisions)
    full_tokens = sum(f["tokens"] for f in files_idx)
    full_tokens += sum(estimate_tokens(str(m.get("content", ""))) for m in msgs)
    full_tokens += sum(estimate_tokens(f"{d.get('topic','')}: {d.get('rationale','')}") for d in decs)

    # Dependency-aware relevance scoring
    owned_stems = {Path(f).stem for f in owned}
    items: list[dict[str, Any]] = []

    # 1. Explicit user corrections & non-stale authoritative facts (highest priority!)
    corrections: list[dict[str, Any]] = []
    if fact_store is not None:
        for k, rec in fact_store.facts.items():
            if rec.get("stale"):
                continue
            prio = 100 if rec.get("source") == "explicit_user_correction" else 85
            if rec.get("source") == "explicit_user_correction":
                corrections.append(dict(rec))
            items.append({
                "id": f"fact:{k}@v{rec['version']}",
                "priority": prio,
                "provenance": rec["source"],
                "content": f"[FACT {k} v{rec['version']} ({rec['source']})]: {rec['value']}",
            })

    # 2. Decisions ledger (high priority)
    for d in decs[-8:]:
        did = d.get("decision_id", "dec")
        items.append({
            "id": f"dec:{did}",
            "priority": 75,
            "provenance": "decision_ledger",
            "content": f"[DECISION {d.get('topic','')}] {str(d.get('rationale',''))[:280]}",
        })

    # 3. Compacted conversation history (verbatim critical facts + latest N messages)
    compact_in = [
        {
            "id": f"msg-{m.get('seq', i)}",
            "content": f"{m.get('role','user')}: {str(m.get('content',''))}",
            "provenance": str(m.get("provenance", "conversation")),
            "critical": bool(m.get("critical", False)) or "must " in str(m.get("content", "")).lower() or "never " in str(m.get("content", "")).lower(),
        }
        for i, m in enumerate(msgs)
    ]
    compacted = compact_history(compact_in, max_recent=max_recent_messages)
    for cf in compacted["critical_facts"]:
        items.append({
            "id": f"crit:{cf['id']}",
            "priority": 90,
            "provenance": cf["provenance"],
            "content": f"[CRITICAL {cf['id']}] {str(cf['content'])[:400]}",
        })
    if compacted["compacted_count"] > 0:
        items.append({
            "id": "history:compacted_summary",
            "priority": 60,
            "provenance": "compactor",
            "content": f"[HISTORY SUMMARY] {compacted['summary']}",
        })
    for rm in compacted["recent"]:
        items.append({
            "id": f"recent:{rm['id']}",
            "priority": 65,
            "provenance": rm["provenance"],
            "content": str(rm["content"])[:450],
        })

    # 4. Dependency-aware file tree summary (always compact & useful for Planner/Workers)
    if files_idx:
        tree_lines = [
            f"- {f['rel_path']} ({f['tokens']} tok"
            + (f"; defs={','.join(f['symbols'][:6])}" if f["symbols"] else "")
            + (f"; imports={','.join(f['imports'][:5])}" if f["imports"] else "")
            + ")"
            for f in files_idx[:40]
        ]
        items.append({
            "id": "repo:tree",
            "priority": 82,
            "provenance": "incremental_index",
            "content": "[PROJECT FILES & SYMBOLS]\n" + "\n".join(tree_lines),
        })

    # 5. Rank individual files by ownership, import/dependency edge, and symbol/token overlap
    for f in files_idx:
        rel = f["rel_path"]
        score = 10
        if rel in owned:
            score += 70
        elif owned_stems and any(stem in imp or imp.endswith(stem) for imp in f["imports"] for stem in owned_stems):
            score += 45
        elif any(Path(rel).stem in imp for of in files_idx if of["rel_path"] in owned for imp in of["imports"]):
            score += 50
        sym_hits = sum(1 for s in f["symbols"] if s.lower() in q_terms or any(t in s.lower() for t in q_terms))
        path_hits = sum(1 for t in q_terms if t in rel.lower())
        score += sym_hits * 12 + path_hits * 10
        if rel.lower().startswith("test_") or "/tests/" in f"/{rel.lower()}":
            score += 8
        # Include full file text if high score or small repo, bounded safely
        if score >= 20 or len(files_idx) <= 8:
            snippet = f["text"] if len(f["text"]) <= 3500 else (f["text"][:3500] + "\n... [truncated]")
            items.append({
                "id": f"file:{rel}",
                "priority": score,
                "provenance": "source_file",
                "content": f"[FILE {rel}]\n{snippet}",
            })

    packed_res = pack_context(items, max_tokens=max_tokens)
    packed_items = packed_res["packed"]
    included_files = sorted({p["id"][5:] for p in packed_items if p["id"].startswith("file:")})
    provenance_ids = [p["id"] for p in packed_items]
    scoped_tokens = int(packed_res["used_tokens"])
    tokens_saved = max(0, full_tokens - scoped_tokens)
    savings_pct = round((tokens_saved / full_tokens) * 100.0, 1) if full_tokens > 0 else 0.0

    block = "\n\n".join(p["content"] for p in packed_items)
    if block:
        header = (
            f"=== OPERYN CCE SCOPED CONTEXT (role={role}, "
            f"scoped={scoped_tokens} tok vs full={full_tokens} tok, saved={savings_pct}%) ==="
        )
        prompt_block = f"{header}\n{block}\n=== END CCE CONTEXT ==="
    else:
        prompt_block = ""

    return ContextBundle(
        role=role,
        query=query,
        prompt_block=prompt_block,
        included_files=included_files,
        provenance_ids=provenance_ids,
        dropped_items=packed_res["dropped"],
        scoped_tokens=scoped_tokens,
        full_context_tokens=full_tokens,
        tokens_saved=tokens_saved,
        savings_pct=savings_pct,
        compacted_messages=int(compacted["compacted_count"]),
        critical_facts_retained=len(compacted["critical_facts"]),
        user_corrections=corrections,
    )

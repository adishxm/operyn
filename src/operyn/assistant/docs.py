"""P091 document, CSV, markdown & slide artifact generators."""
from __future__ import annotations
def make_markdown_doc(title: str, sections: list[tuple[str, str]]) -> str:
    lines = [f"# {title}", ""]
    for h, body in sections:
        lines.extend([f"## {h}", "", body, ""])
    return "\n".join(lines)
def make_csv_table(headers: list[str], rows: list[list[str]]) -> str:
    return "\n".join([",".join(headers)] + [",".join(r) for r in rows]) + "\n"

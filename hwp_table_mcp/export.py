"""Markdown / CSV / text rendering of extracted tables and documents."""
from __future__ import annotations

import csv
import io


def _md_cell(s: str) -> str:
    return (s or "").replace("\\", "\\\\").replace("|", "\\|").replace("\n", "<br>").strip()


def table_to_markdown(table: dict, flatten_header: bool = True) -> str:
    grid = table.get("raw_grid") or []
    if not grid:
        return ""
    cols = max(len(r) for r in grid)
    grid = [list(r) + [""] * (cols - len(r)) for r in grid]
    h = table.get("header_row_count", 0) or 0
    if flatten_header and h >= 1:
        header = table.get("headers") or grid[0]
        body = grid[h:]
    elif h == 0:
        header = [""] * cols
        body = grid
    else:
        header = grid[0]
        body = grid[1:]
    lines = ["| " + " | ".join(_md_cell(x) for x in header) + " |",
             "| " + " | ".join(["---"] * cols) + " |"]
    for row in body:
        lines.append("| " + " | ".join(_md_cell(x) for x in row) + " |")
    return "\n".join(lines)


def table_to_csv(table: dict, include_headers: bool = True) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    grid = table.get("raw_grid") or []
    h = table.get("header_row_count", 0) or 0
    if include_headers and h >= 1:
        w.writerow(table.get("headers") or grid[0])
        for row in grid[h:]:
            w.writerow(row)
    else:
        for row in grid:
            w.writerow(row)
    return buf.getvalue()


def document_to_markdown(doc: dict) -> str:
    parts: list[str] = []
    tables = doc.get("tables", [])
    for block in doc.get("blocks", []):
        if block["type"] == "paragraph":
            if block["text"].strip():
                parts.append(block["text"])
        elif block["type"] == "table":
            t = tables[block["table_index"]]
            parts.append(table_to_markdown(t))
    return "\n\n".join(parts) + ("\n" if parts else "")


def document_to_text(doc: dict) -> str:
    parts: list[str] = []
    tables = doc.get("tables", [])
    for block in doc.get("blocks", []):
        if block["type"] == "paragraph":
            if block["text"].strip():
                parts.append(block["text"])
        elif block["type"] == "table":
            for row in tables[block["table_index"]]["raw_grid"]:
                parts.append("\t".join(row))
    return "\n".join(parts) + ("\n" if parts else "")

"""Shared operations used by both the MCP server and the REST API."""
from __future__ import annotations

from .document import HwpParseError, extract_document, load_bytes
from .export import table_to_csv, table_to_markdown

FORMATS = ("json", "markdown", "csv", "text")


def _load(path=None, content_base64=None, data=None, filename=None) -> dict:
    raw = load_bytes(path=path, content_base64=content_base64, data=data)
    return extract_document(raw, filename=filename or path)


def _select_tables(doc: dict, table_index: int | None, include_nested: bool) -> list[dict]:
    tables = doc["tables"] if include_nested else [t for t in doc["tables"] if not t["nested"]]
    if table_index is not None:
        if table_index < 0 or table_index >= len(doc["tables"]):
            raise HwpParseError(f"table_index {table_index} out of range (document has {doc['table_count']} tables)")
        tables = [doc["tables"][table_index]]
    return tables


def extract(path=None, content_base64=None, data=None, filename=None, output_format: str = "json",
            include_tables: bool = True) -> dict | str:
    if output_format not in FORMATS:
        raise HwpParseError(f"output_format must be one of {FORMATS}")
    doc = _load(path, content_base64, data, filename)
    if output_format == "markdown":
        return doc["markdown"]
    if output_format == "text":
        return doc["text"]
    if output_format == "csv":
        return "\n".join(t["csv"] for t in doc["tables"])
    if not include_tables:
        doc = dict(doc)
        doc["tables"] = [{k: t[k] for k in ("index", "section", "caption", "row_count", "col_count")}
                         for t in doc["tables"]]
    return doc


def tables(path=None, content_base64=None, data=None, filename=None, table_index: int | None = None,
           include_nested: bool = True, output_format: str = "json", include_cells: bool = False):
    if output_format not in ("json", "markdown", "csv"):
        raise HwpParseError("output_format must be one of ('json', 'markdown', 'csv')")
    doc = _load(path, content_base64, data, filename)
    sel = _select_tables(doc, table_index, include_nested)
    if output_format == "markdown":
        return "\n\n".join(table_to_markdown(t) for t in sel)
    if output_format == "csv":
        return "\n".join(table_to_csv(t) for t in sel)
    out = []
    for t in sel:
        t = dict(t)
        if not include_cells:
            t.pop("cells", None)
        out.append(t)
    return {"format": doc["format"], "filename": doc["filename"], "table_count": len(out), "tables": out}


def to_markdown(path=None, content_base64=None, data=None, filename=None, tables_only: bool = False) -> str:
    doc = _load(path, content_base64, data, filename)
    if tables_only:
        return "\n\n".join(table_to_markdown(t) for t in doc["tables"])
    return doc["markdown"]


def table_csv(path=None, content_base64=None, data=None, filename=None, table_index: int = 0,
              include_headers: bool = True) -> str:
    doc = _load(path, content_base64, data, filename)
    if not doc["tables"]:
        raise HwpParseError("document contains no tables")
    if table_index < 0 or table_index >= len(doc["tables"]):
        raise HwpParseError(f"table_index {table_index} out of range (document has {doc['table_count']} tables)")
    return table_to_csv(doc["tables"][table_index], include_headers=include_headers)

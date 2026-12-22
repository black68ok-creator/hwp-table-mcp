"""Unified entry point: detect format, parse, normalize, and render."""
from __future__ import annotations

import base64
import binascii
import os
from pathlib import Path

from .export import document_to_markdown, document_to_text, table_to_csv, table_to_markdown
from .normalize import normalize_table

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
ZIP_MAGIC = b"PK\x03\x04"
MAX_INPUT_BYTES = 100 * 1024 * 1024


class HwpParseError(ValueError):
    """Raised when a document cannot be parsed."""


class UnsupportedDocumentError(HwpParseError):
    """Raised for encrypted / distribution / DRM documents."""


def detect_format(data: bytes) -> str:
    if data.startswith(ZIP_MAGIC):
        return "hwpx"
    if data.startswith(OLE_MAGIC):
        return "hwp5"
    if data[:20].lstrip().startswith(b"<?xml") or b"HWPML" in data[:500]:
        return "hwpml"
    if data.startswith(b"HWP Document File V3.00"):
        return "hwp3"
    return "unknown"


def load_bytes(*, path: str | None = None, content_base64: str | None = None,
               data: bytes | None = None) -> bytes:
    given = [x is not None for x in (path, content_base64, data)]
    if sum(given) != 1:
        raise HwpParseError("provide exactly one of: file upload, path, content_base64")
    if path is not None:
        p = Path(path)
        allowed = os.environ.get("HWP_MCP_ALLOWED_DIR")
        if allowed:
            root = Path(allowed).resolve()
            if root not in p.resolve().parents and p.resolve() != root:
                raise HwpParseError("path is outside HWP_MCP_ALLOWED_DIR")
        if not p.is_file():
            raise HwpParseError(f"file not found: {path}")
        if p.stat().st_size > MAX_INPUT_BYTES:
            raise HwpParseError("file too large")
        data = p.read_bytes()
    elif content_base64 is not None:
        s = content_base64.strip()
        if s.startswith("data:") and "," in s:
            s = s.split(",", 1)[1]
        s = "".join(s.split())
        try:
            data = base64.b64decode(s, validate=True)
        except (binascii.Error, ValueError) as e:
            raise HwpParseError(f"invalid base64: {e}") from e
    assert data is not None
    if not data:
        raise HwpParseError("empty input")
    if len(data) > MAX_INPUT_BYTES:
        raise HwpParseError("input too large")
    return data


def _finalize_tables(raw_tables: list[dict]) -> list[dict]:
    out = []
    for t in raw_tables:
        cells = t["cells"]
        norm = normalize_table(t["raw_grid"], t["_owners"], cells, t["row_count"], t["col_count"])
        merged = [c.to_dict() for c in cells if c.row_span > 1 or c.col_span > 1]
        d = {
            "index": t["index"],
            "section": t.get("section"),
            "caption": t.get("caption", ""),
            "depth": t.get("depth", 0),
            "nested": t.get("depth", 0) > 0,
            "row_count": t["row_count"],
            "col_count": t["col_count"],
            "header_row_count": norm["header_row_count"],
            "headers": norm["headers"],
            "header_rows": norm["header_rows"],
            "rows": norm["rows"],
            "records": norm["records"],
            "typed_records": norm["typed_records"],
            "column_types": norm["column_types"],
            "merged_cells": merged,
            "cells": [c.to_dict() for c in cells],
            "raw_grid": t["raw_grid"],
            "warnings": t.get("warnings", []),
        }
        d["markdown"] = table_to_markdown(d)
        d["csv"] = table_to_csv(d)
        out.append(d)
    return out


def extract_document(data: bytes, filename: str | None = None) -> dict:
    fmt = detect_format(data)
    if fmt == "hwpx":
        from .hwpx import HwpxError, parse_hwpx
        try:
            raw = parse_hwpx(data)
        except RuntimeError as e:
            if "encrypted" in str(e).lower() or "password" in str(e).lower():
                raise UnsupportedDocumentError("encrypted/password-protected HWPX is not supported") from e
            raise HwpParseError(f"cannot read HWPX archive: {e}") from e
        except HwpxError as e:
            msg = str(e)
            if "encrypted" in msg:
                raise UnsupportedDocumentError(msg) from e
            raise HwpParseError(msg) from e
    elif fmt == "hwp5":
        from .hwp5 import Hwp5Error, Hwp5Unsupported, parse_hwp5
        try:
            raw = parse_hwp5(data)
        except Hwp5Unsupported as e:
            raise UnsupportedDocumentError(str(e)) from e
        except Hwp5Error as e:
            raise HwpParseError(str(e)) from e
    elif fmt == "hwpml":
        raise UnsupportedDocumentError("HWPML (.hml, XML) is not supported; save as HWPX")
    elif fmt == "hwp3":
        raise UnsupportedDocumentError("HWP 3.x format is not supported; save as HWP 5.x or HWPX")
    else:
        raise HwpParseError("unrecognized file format: expected .hwpx (ZIP) or .hwp (OLE2)")
    tables = _finalize_tables(raw["tables"])
    # section attribution for tables: from the block that references them
    for b in raw["blocks"]:
        if b["type"] == "table":
            tables[b["table_index"]]["section"] = b.get("section")
    # nested tables inherit the section of their parent cell's table
    changed = True
    while changed:
        changed = False
        for t in tables:
            if t["section"] is None:
                continue
            for c in t["cells"]:
                for n in c.get("nested_tables", []):
                    if tables[n]["section"] is None:
                        tables[n]["section"] = t["section"]
                        changed = True
    paragraphs = [b["text"] for b in raw["blocks"] if b["type"] == "paragraph" and b["text"].strip()]
    doc = {
        "format": raw["format"],
        "filename": filename,
        "metadata": raw["metadata"],
        "paragraphs": paragraphs,
        "blocks": raw["blocks"],
        "table_count": len(tables),
        "tables": tables,
        "warnings": raw.get("warnings", []),
    }
    doc["markdown"] = document_to_markdown(doc)
    doc["text"] = document_to_text(doc)
    return doc

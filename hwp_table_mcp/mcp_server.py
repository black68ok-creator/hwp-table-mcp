"""MCP server exposing HWP/HWPX table extraction tools (stdio by default)."""
from __future__ import annotations

import argparse
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer

from . import __version__, service
from .document import HwpParseError

mcp = MCPServer(
    name="hwp-table-mcp",
    version=__version__,
    instructions=("Extract complex tables (merged cells, multi-row headers) from Korean HWPX and legacy HWP 5.x "
                  "documents into structured JSON, GitHub-flavored Markdown or CSV. Provide each file either as "
                  "content_base64 or as a local path."),
)

_INPUT_DOC = "Provide the document as content_base64 (preferred for remote agents) or path (local file)."


def _err(e: Exception) -> dict[str, Any]:
    return {"error": str(e), "error_type": type(e).__name__}


@mcp.tool(description="Extract all tables from an HWPX (.hwpx) or HWP (.hwp) document as structured JSON: headers, "
                      "rows, records, typed_records, column_types, merged_cells, raw_grid, markdown and csv per table. "
                      + _INPUT_DOC)
def extract_hwpx_tables(content_base64: str | None = None, path: str | None = None,
                        table_index: int | None = None, include_nested: bool = True,
                        output_format: Literal["json", "markdown", "csv"] = "json",
                        include_cells: bool = False) -> dict[str, Any] | str:
    try:
        return service.tables(path=path, content_base64=content_base64, table_index=table_index,
                              include_nested=include_nested, output_format=output_format, include_cells=include_cells)
    except HwpParseError as e:
        return _err(e)


@mcp.tool(description="Extract a whole HWP/HWPX document: metadata, paragraphs in reading order, blocks, and all "
                      "tables (JSON), or the full document rendered as markdown/text/csv. " + _INPUT_DOC)
def extract_hwp_document(content_base64: str | None = None, path: str | None = None,
                         output_format: Literal["json", "markdown", "csv", "text"] = "json") -> dict[str, Any] | str:
    try:
        return service.extract(path=path, content_base64=content_base64, output_format=output_format)
    except HwpParseError as e:
        return _err(e)


@mcp.tool(description="Convert an HWP/HWPX document (paragraphs + tables) to GitHub-flavored Markdown. "
                      "Set tables_only=true to emit only the tables. " + _INPUT_DOC)
def hwpx_to_markdown(content_base64: str | None = None, path: str | None = None, tables_only: bool = False) -> str:
    try:
        return service.to_markdown(path=path, content_base64=content_base64, tables_only=tables_only)
    except HwpParseError as e:
        return f"ERROR: {e}"


@mcp.tool(description="Export one table (default: the first) from an HWP/HWPX document as CSV (RFC 4180). " + _INPUT_DOC)
def hwpx_table_to_csv(content_base64: str | None = None, path: str | None = None, table_index: int = 0,
                     include_headers: bool = True) -> str:
    try:
        return service.table_csv(path=path, content_base64=content_base64, table_index=table_index,
                                 include_headers=include_headers)
    except HwpParseError as e:
        return f"ERROR: {e}"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="HWP/HWPX table extraction MCP server")
    ap.add_argument("--transport", choices=["stdio", "sse", "streamable-http"], default="stdio")
    args = ap.parse_args(argv)
    mcp.run(args.transport)


if __name__ == "__main__":
    main()

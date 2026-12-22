"""Command-line interface: hwp-table FILE [--format json|markdown|csv|text] [--tables]"""
from __future__ import annotations

import argparse
import json
import sys

from . import service
from .document import HwpParseError


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="hwp-table", description="Extract HWP/HWPX tables and text")
    ap.add_argument("file")
    ap.add_argument("--format", choices=["json", "markdown", "csv", "text"], default="json")
    ap.add_argument("--tables", action="store_true", help="output tables only")
    ap.add_argument("--table-index", type=int, default=None)
    args = ap.parse_args(argv)
    try:
        if args.tables:
            fmt = "json" if args.format in ("json", "text") else args.format
            res = service.tables(path=args.file, table_index=args.table_index, output_format=fmt)
        else:
            res = service.extract(path=args.file, output_format=args.format)
    except HwpParseError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2) if not isinstance(res, str) else res, end="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

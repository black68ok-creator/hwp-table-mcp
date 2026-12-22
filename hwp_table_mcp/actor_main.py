"""Apify Actor entrypoint (works without the Apify SDK by using the local storage layout).

Input (JSON): {"fileBase64": "...", "fileUrl": "https://...", "outputFormat": "json|markdown|csv|text",
               "tablesOnly": false, "tableIndex": null, "includeNested": true}
Output: written to the default key-value store as OUTPUT.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request

from . import service
from .document import HwpParseError

MAX_DOWNLOAD = 100 * 1024 * 1024


def _storage_dir() -> str:
    return os.environ.get("APIFY_LOCAL_STORAGE_DIR", os.path.join(os.getcwd(), "storage"))


def _read_input() -> dict:
    path = os.path.join(_storage_dir(), "key_value_stores", "default", "INPUT.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    if not sys.stdin.isatty():
        raw = sys.stdin.read().strip()
        if raw:
            return json.loads(raw)
    return {}


def _download(url: str) -> bytes:
    if not url.lower().startswith(("https://", "http://")):
        raise HwpParseError("fileUrl must be http(s)")
    req = urllib.request.Request(url, headers={"User-Agent": "hwp-table-mcp/0.1"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read(MAX_DOWNLOAD + 1)
    if len(data) > MAX_DOWNLOAD:
        raise HwpParseError("downloaded file too large")
    return data


def run(inp: dict) -> tuple[dict | str, str]:
    fmt = inp.get("outputFormat", "json")
    if inp.get("fileBase64"):
        src = {"content_base64": inp["fileBase64"]}
    elif inp.get("fileUrl"):
        src = {"data": _download(inp["fileUrl"])}
    else:
        raise HwpParseError("provide 'fileBase64' or 'fileUrl'")
    if inp.get("tablesOnly"):
        return service.tables(**src, table_index=inp.get("tableIndex"),
                              include_nested=inp.get("includeNested", True),
                              output_format=fmt if fmt in ("json", "markdown", "csv") else "json"), fmt
    return service.extract(**src, output_format=fmt), fmt


def main() -> int:
    inp = _read_input()
    kv = os.path.join(_storage_dir(), "key_value_stores", "default")
    os.makedirs(kv, exist_ok=True)
    try:
        result, fmt = run(inp)
        status = 0
    except Exception as e:  # noqa: BLE001
        result, fmt, status = {"error": str(e), "error_type": type(e).__name__}, "json", 1
    if isinstance(result, str):
        ext = {"markdown": "md", "csv": "csv"}.get(fmt, "txt")
        with open(os.path.join(kv, "OUTPUT." + ext), "w", encoding="utf-8") as f:
            f.write(result)
        with open(os.path.join(kv, "OUTPUT.json"), "w", encoding="utf-8") as f:
            json.dump({"format": fmt, "content": result}, f, ensure_ascii=False)
    else:
        with open(os.path.join(kv, "OUTPUT.json"), "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    return status


if __name__ == "__main__":
    sys.exit(main())

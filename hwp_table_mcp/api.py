"""FastAPI REST API for HWP/HWPX table extraction."""
from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from . import __version__, service
from .document import HwpParseError, UnsupportedDocumentError, detect_format

app = FastAPI(
    title="HWP/HWPX Table-to-JSON API",
    version=__version__,
    description="Extract complex tables with merged cells from Korean HWPX and HWP 5.x documents as JSON, "
                "Markdown or CSV. Send files as multipart/form-data or JSON with content_base64.",
)


class ExtractRequest(BaseModel):
    content_base64: str = Field(..., description="Base64-encoded .hwpx or .hwp file")
    filename: str | None = None
    output_format: Literal["json", "markdown", "csv", "text"] = "json"


class TablesRequest(BaseModel):
    content_base64: str
    filename: str | None = None
    table_index: int | None = None
    include_nested: bool = True
    output_format: Literal["json", "markdown", "csv"] = "json"
    include_cells: bool = False


def _handle_error(e: Exception):
    if isinstance(e, UnsupportedDocumentError):
        raise HTTPException(status_code=422, detail={"error": str(e), "code": "unsupported_document"})
    if isinstance(e, HwpParseError):
        raise HTTPException(status_code=400, detail={"error": str(e), "code": "parse_error"})
    raise e


def _respond(result, output_format: str):
    if isinstance(result, str):
        media = {"markdown": "text/markdown; charset=utf-8", "csv": "text/csv; charset=utf-8"}.get(
            output_format, "text/plain; charset=utf-8")
        return PlainTextResponse(result, media_type=media)
    return JSONResponse(result)


async def _read_input(request: Request):
    ctype = request.headers.get("content-type", "")
    if ctype.startswith("multipart/form-data"):
        form = await request.form()
        up = form.get("file")
        if up is None or not hasattr(up, "read"):
            raise HTTPException(status_code=400, detail={"error": "multipart field 'file' is required"})
        data = await up.read()
        fields = {k: v for k, v in form.items() if k != "file"}
        return {"data": data, "filename": getattr(up, "filename", None)}, fields
    if ctype.startswith("application/json") or not ctype:
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail={"error": "invalid JSON body"})
        if not isinstance(body, dict) or "content_base64" not in body:
            raise HTTPException(status_code=400, detail={"error": "JSON body must contain 'content_base64'"})
        return {"content_base64": body["content_base64"], "filename": body.get("filename")}, body
    if ctype.startswith("application/octet-stream") or ctype.startswith("application/zip") \
            or ctype.startswith("application/x-hwp") or ctype.startswith("application/haansoft"):
        return {"data": await request.body(), "filename": request.headers.get("x-filename")}, dict(request.query_params)
    raise HTTPException(status_code=415, detail={"error": f"unsupported content-type: {ctype}"})


def _as_bool(v, default=True):
    if v is None:
        return default
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("1", "true", "yes", "on")


def _as_int(v):
    if v is None or v == "":
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail={"error": "table_index must be an integer"})


@app.get("/health")
def health():
    return {"status": "ok", "service": "hwp-table-mcp", "version": __version__,
            "formats": {"hwpx": "full", "hwp5": "text+tables (unencrypted)"}}


@app.post("/v1/extract")
async def v1_extract(request: Request):
    src, opts = await _read_input(request)
    fmt = opts.get("output_format", "json")
    try:
        return _respond(service.extract(**src, output_format=fmt), fmt)
    except Exception as e:  # noqa: BLE001
        _handle_error(e)


@app.post("/v1/tables")
async def v1_tables(request: Request):
    src, opts = await _read_input(request)
    fmt = opts.get("output_format", "json")
    try:
        res = service.tables(**src, table_index=_as_int(opts.get("table_index")),
                             include_nested=_as_bool(opts.get("include_nested"), True),
                             output_format=fmt, include_cells=_as_bool(opts.get("include_cells"), False))
        return _respond(res, fmt)
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        _handle_error(e)


@app.post("/v1/markdown")
async def v1_markdown(request: Request):
    src, opts = await _read_input(request)
    try:
        return _respond(service.to_markdown(**src, tables_only=_as_bool(opts.get("tables_only"), False)), "markdown")
    except Exception as e:  # noqa: BLE001
        _handle_error(e)


@app.post("/v1/csv")
async def v1_csv(request: Request):
    src, opts = await _read_input(request)
    try:
        return _respond(service.table_csv(**src, table_index=_as_int(opts.get("table_index")) or 0,
                                          include_headers=_as_bool(opts.get("include_headers"), True)), "csv")
    except Exception as e:  # noqa: BLE001
        _handle_error(e)


@app.post("/v1/detect")
async def v1_detect(request: Request):
    src, _ = await _read_input(request)
    from .document import load_bytes
    try:
        return {"format": detect_format(load_bytes(**{k: v for k, v in src.items() if k != "filename"}))}
    except Exception as e:  # noqa: BLE001
        _handle_error(e)


def main() -> None:
    import os
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))


if __name__ == "__main__":
    main()

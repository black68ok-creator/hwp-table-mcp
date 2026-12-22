import asyncio
import base64
import json

import pytest
from fastapi.testclient import TestClient

from conftest import EXPECTED_PROC_GRID
from hwp_table_mcp import fixtures as fx
from hwp_table_mcp.api import app
from hwp_table_mcp.mcp_server import mcp

client = TestClient(app)


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def call(tool: str, args: dict):
    res = asyncio.run(mcp.call_tool(tool, args))
    return res


def text_of(res) -> str:
    return "".join(c.text for c in res.content if getattr(c, "text", None) is not None)


# ---------------- REST ----------------

def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_tables_multipart_hwpx(hwpx_proc):
    r = client.post("/v1/tables", files={"file": ("p.hwpx", hwpx_proc, "application/octet-stream")})
    assert r.status_code == 200
    j = r.json()
    assert j["table_count"] == 1
    assert j["tables"][0]["raw_grid"] == EXPECTED_PROC_GRID
    assert "cells" not in j["tables"][0]


def test_tables_multipart_include_cells(hwpx_proc):
    r = client.post("/v1/tables", files={"file": ("p.hwpx", hwpx_proc)}, data={"include_cells": "true"})
    assert "cells" in r.json()["tables"][0]


def test_tables_base64_hwp(hwp_proc):
    r = client.post("/v1/tables", json={"content_base64": b64(hwp_proc)})
    assert r.status_code == 200
    assert r.json()["format"] == "hwp5"
    assert r.json()["tables"][0]["raw_grid"] == EXPECTED_PROC_GRID


def test_tables_markdown_output(hwpx_proc):
    r = client.post("/v1/tables", files={"file": ("p.hwpx", hwpx_proc)}, data={"output_format": "markdown"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/markdown")
    assert r.text.startswith("| 구분 | 품목 |")


def test_extract_json_base64(hwpx_proc):
    r = client.post("/v1/extract", json={"content_base64": b64(hwpx_proc), "filename": "p.hwpx"})
    j = r.json()
    assert r.status_code == 200 and j["filename"] == "p.hwpx"
    assert j["table_count"] == 1 and len(j["paragraphs"]) == 3


def test_extract_markdown(hwpx_multi):
    r = client.post("/v1/extract", files={"file": ("m.hwpx", hwpx_multi)}, data={"output_format": "markdown"})
    assert r.status_code == 200 and "제1장 총칙" in r.text and "| 항목 | 값 |" in r.text


def test_extract_text(hwpx_proc):
    r = client.post("/v1/extract", files={"file": ("p.hwpx", hwpx_proc)}, data={"output_format": "text"})
    assert r.status_code == 200 and "토너 카트리지" in r.text


def test_extract_raw_octet_stream(hwp_proc):
    r = client.post("/v1/extract", content=hwp_proc, headers={"content-type": "application/octet-stream"})
    assert r.status_code == 200 and r.json()["format"] == "hwp5"


def test_csv_endpoint(hwpx_proc):
    r = client.post("/v1/csv", files={"file": ("p.hwpx", hwpx_proc)})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert r.text.splitlines()[0] == "구분,품목,수량,금액(원) / 단가,금액(원) / 합계,비고"


def test_csv_endpoint_table_index_out_of_range(hwpx_proc):
    r = client.post("/v1/csv", json={"content_base64": b64(hwpx_proc), "table_index": 5})
    assert r.status_code == 400


def test_markdown_endpoint(hwpx_proc):
    r = client.post("/v1/markdown", json={"content_base64": b64(hwpx_proc), "tables_only": True})
    assert r.status_code == 200 and r.text.startswith("| 구분 |")


def test_tables_index_selection(hwpx_multi):
    r = client.post("/v1/tables", json={"content_base64": b64(hwpx_multi), "table_index": 1})
    assert r.json()["tables"][0]["caption"] == "<표 1> 물품 구매 내역"


def test_tables_exclude_nested(hwpx_multi):
    a = client.post("/v1/tables", json={"content_base64": b64(hwpx_multi)}).json()["table_count"]
    b = client.post("/v1/tables", json={"content_base64": b64(hwpx_multi), "include_nested": False}).json()
    assert a == 4 and b["table_count"] == 3


def test_detect_endpoint(hwpx_proc, hwp_proc):
    assert client.post("/v1/detect", json={"content_base64": b64(hwpx_proc)}).json() == {"format": "hwpx"}
    assert client.post("/v1/detect", json={"content_base64": b64(hwp_proc)}).json() == {"format": "hwp5"}


def test_data_url_base64(hwpx_proc):
    r = client.post("/v1/tables", json={"content_base64": "data:application/octet-stream;base64," + b64(hwpx_proc)})
    assert r.status_code == 200


def test_invalid_base64():
    r = client.post("/v1/extract", json={"content_base64": "!!!not base64!!!"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "parse_error"


def test_unknown_binary():
    r = client.post("/v1/extract", json={"content_base64": b64(b"random bytes here")})
    assert r.status_code == 400


def test_encrypted_returns_422():
    r = client.post("/v1/extract", json={"content_base64": b64(fx.sample_procurement_hwp5(flags_extra=0x02))})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "unsupported_document"


def test_missing_input():
    r = client.post("/v1/extract", json={})
    assert r.status_code == 400


def test_multipart_missing_file():
    r = client.post("/v1/extract", files={"other": ("x", b"1")})
    assert r.status_code == 400


def test_unsupported_content_type():
    r = client.post("/v1/extract", content=b"x", headers={"content-type": "text/plain"})
    assert r.status_code == 415


def test_bad_output_format(hwpx_proc):
    r = client.post("/v1/extract", json={"content_base64": b64(hwpx_proc), "output_format": "xml"})
    assert r.status_code == 400


def test_openapi_available():
    r = client.get("/openapi.json")
    assert r.status_code == 200
    assert {"/v1/extract", "/v1/tables", "/health"} <= set(r.json()["paths"])


# ---------------- MCP ----------------

def test_mcp_lists_four_tools():
    tools = asyncio.run(mcp.list_tools())
    assert {t.name for t in tools} == {"extract_hwpx_tables", "extract_hwp_document", "hwpx_to_markdown",
                                       "hwpx_table_to_csv"}


def test_mcp_tool_schemas_have_inputs():
    tools = {t.name: t for t in asyncio.run(mcp.list_tools())}
    props = tools["extract_hwpx_tables"].input_schema["properties"] if hasattr(tools["extract_hwpx_tables"], "input_schema") \
        else tools["extract_hwpx_tables"].inputSchema["properties"]
    assert "content_base64" in props and "path" in props


def test_mcp_extract_hwpx_tables(hwpx_proc):
    res = call("extract_hwpx_tables", {"content_base64": b64(hwpx_proc)})
    assert not res.is_error
    data = json.loads(text_of(res))
    assert data["tables"][0]["raw_grid"] == EXPECTED_PROC_GRID


def test_mcp_extract_hwp_document(hwp_proc):
    res = call("extract_hwp_document", {"content_base64": b64(hwp_proc)})
    data = json.loads(text_of(res))
    assert data["format"] == "hwp5" and data["table_count"] == 1


def test_mcp_document_markdown_format(hwpx_proc):
    res = call("extract_hwp_document", {"content_base64": b64(hwpx_proc), "output_format": "markdown"})
    assert "| 구분 | 품목 |" in text_of(res)


def test_mcp_to_markdown(hwpx_multi):
    res = call("hwpx_to_markdown", {"content_base64": b64(hwpx_multi), "tables_only": True})
    txt = text_of(res)
    assert sum(1 for l in txt.splitlines() if l.startswith("| --- |")) == 4


def test_mcp_table_to_csv(hwpx_multi):
    res = call("hwpx_table_to_csv", {"content_base64": b64(hwpx_multi), "table_index": 0})
    assert text_of(res).splitlines()[0] == "항목,값"


def test_mcp_path_input(tmp_path, hwp_proc):
    p = tmp_path / "doc.hwp"
    p.write_bytes(hwp_proc)
    res = call("extract_hwpx_tables", {"path": str(p)})
    assert json.loads(text_of(res))["format"] == "hwp5"


def test_mcp_allowed_dir_enforced(tmp_path, monkeypatch, hwp_proc):
    p = tmp_path / "doc.hwp"
    p.write_bytes(hwp_proc)
    monkeypatch.setenv("HWP_MCP_ALLOWED_DIR", str(tmp_path / "other"))
    res = call("extract_hwpx_tables", {"path": str(p)})
    assert "outside" in text_of(res)


def test_mcp_error_is_reported(hwpx_proc):
    res = call("extract_hwpx_tables", {"content_base64": b64(b"garbage input")})
    assert "error" in text_of(res)
    res2 = call("hwpx_table_to_csv", {"content_base64": b64(b"garbage input")})
    assert text_of(res2).startswith("ERROR:")


def test_mcp_missing_input():
    res = call("extract_hwp_document", {})
    assert "exactly one" in text_of(res)


def test_mcp_stdio_smoke(hwpx_proc):
    """Launch the server over stdio and call a tool through a real MCP client session."""
    import sys
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def run():
        params = StdioServerParameters(command=sys.executable, args=["-m", "hwp_table_mcp.mcp_server"])
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                result = await session.call_tool("hwpx_table_to_csv", {"content_base64": b64(hwpx_proc)})
                return [t.name for t in tools.tools], result

    names, result = asyncio.run(run())
    assert len(names) == 4
    assert "토너 카트리지" in result.content[0].text

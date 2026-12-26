# HWP / HWPX Complex Table → JSON, Markdown & CSV (MCP Server + REST API)


<!-- growth-hook-20261227 -->
> **Korean HWP and HWPX tables break when merged cells are flattened wrong.** A procurement or finance agent then reads the wrong amount under the wrong header.
>
> **한글 HWP/HWPX 표는 병합 셀을 잘못 펼치면 열이 밀립니다.** 조달·재무 에이전트가 다른 머리글 아래의 금액을 읽게 됩니다.

**Quickstart / 빠른 시작:**

```bash
pip install -r requirements.txt
python -m hwp_table_mcp.cli fixtures/procurement_complex.hwpx --tables --format markdown
```

- **Related kit ($17) / 관련 키트:** [Agent Memory Guard & Scoped MCP Trust Harness v1](https://apricotgeranium.gumroad.com/l/qoscaq) — for agents that read untrusted documents and then write memory or call MCP tools.
- **Free starter ($0) / 무료 스타터:** [Free AI Agent Quickstart Pack v1](https://apricotgeranium.gumroad.com/l/gdzrd)

Turn Korean **HWPX** (`.hwpx`, KS X 6101 OWPML) and legacy **HWP 5.x** (`.hwp`, OLE2 binary) documents into
structured data that AI agents can reason over: **merged cells (`colSpan`/`rowSpan`) resolved into a clean 2D grid**,
multi-row headers flattened, Korean amounts/units typed, and output as JSON, GitHub-flavored Markdown or CSV.

Built for procurement, legal and finance agents that receive Korean government/company documents as attachments.

## Features

| Capability | HWPX `.hwpx` | HWP 5.x `.hwp` |
|---|---|---|
| Body paragraphs in reading order, multi-section documents | yes | yes |
| Tables with merged cells resolved to a dense grid | yes | yes |
| Nested tables (table inside a cell) | yes | yes |
| Table captions, header-cell flags | yes | n/a (heuristic header detection) |
| Document metadata (title, creator, language / summary info) | yes | summary info when present |
| Encrypted / distribution / DRM files | clear error, no crash | clear error, no crash |

- **Structured JSON per table**: `headers`, `header_rows`, `header_row_count`, `rows`, `records`, `typed_records`,
  `column_types`, `merged_cells`, `cells`, `raw_grid`, `markdown`, `csv`, `caption`, `section`, `nested`.
- **Korean normalizer**: detects header rows (including 2–3 row headers), numeric columns, and parses
  `1,234`, `₩17,150,000`, `1억 2,500만원`, `3천만원`, `금1,000원정`, `(1,000)`/`△1,000` negatives, `87.5%`,
  quantities with units (`120박스`, `10대`, `33.5㎡`, `15평`), dates (`2026.12.31`, `2026년 3월 2일`).
- Pure-Python parsing: stdlib `zipfile` + `lxml` (HWPX), `olefile` + `zlib` (HWP5). No Hancom Office required.
- Hardened XML parsing (no entity resolution / no network), ZIP-bomb size checks, 100 MB input limit.
- Nothing is stored: files are processed in memory.

## MCP tools

| Tool | Purpose |
|---|---|
| `extract_hwpx_tables` | All tables (HWPX **or** HWP) as structured JSON, or Markdown/CSV. Options: `table_index`, `include_nested`, `output_format`, `include_cells`. |
| `extract_hwp_document` | Whole document: metadata, paragraphs, blocks, tables; `output_format` = `json`, `markdown`, `text`, `csv`. |
| `hwpx_to_markdown` | Document (or `tables_only=true`) as GitHub-flavored Markdown. |
| `hwpx_table_to_csv` | One table (default first) as RFC 4180 CSV. |

Every tool accepts `content_base64` (recommended for remote agents) or `path` (local file; optionally restrict with
`HWP_MCP_ALLOWED_DIR`).

MCP client config (stdio):

```json
{
  "mcpServers": {
    "hwp-tables": {
      "command": "python",
      "args": ["-m", "hwp_table_mcp.mcp_server"]
    }
  }
}
```

## REST API

```bash
pip install -r requirements.txt
python -m uvicorn hwp_table_mcp.api:app --host 0.0.0.0 --port 8000
```

| Endpoint | Input | Output |
|---|---|---|
| `GET /health` | – | status |
| `POST /v1/extract` | multipart `file`, JSON with `content_base64`, or raw `application/octet-stream` | full document (`output_format`: json/markdown/csv/text) |
| `POST /v1/tables` | same | tables only (`table_index`, `include_nested`, `include_cells`, `output_format`) |
| `POST /v1/markdown` | same | Markdown |
| `POST /v1/csv` | same | CSV of one table |
| `POST /v1/detect` | same | detected format |

```bash
curl -F file=@fixtures/procurement_complex.hwpx -F output_format=markdown http://localhost:8000/v1/tables
curl -H 'content-type: application/json' \
     -d "{\"content_base64\": \"$(base64 -w0 fixtures/procurement_complex.hwp)\"}" \
     http://localhost:8000/v1/extract
```

Errors: `400` parse/input error, `422` unsupported (encrypted, distribution, DRM, HWP 3.x, HWPML), `415` wrong content type.

CLI: `python -m hwp_table_mcp.cli fixtures/procurement_complex.hwpx --tables --format markdown`

## Example

Input: a Korean procurement table with a 2-row header (`금액(원)` spanning `단가`/`합계`), vertically merged
`구분`/`품목`/`수량`/`비고` header cells, a vertically merged `사무용품` category cell and a `합계` cell spanning 4 columns.

Markdown output:

```
| 구분 | 품목 | 수량 | 금액(원) / 단가 | 금액(원) / 합계 | 비고 |
| --- | --- | --- | --- | --- | --- |
| 사무용품 | A4 복사용지<br>(80g) | 120박스 | 25,000 | 3,000,000 |  |
| 사무용품 | 토너 카트리지 | 15개 | 110,000 | 1,650,000 | 재생품 |
| 전산장비 | 노트북<br>(15인치) | 10대 | 1,250,000 | 12,500,000 | 2026.12.31 납품 |
| 합계 | 합계 | 합계 | 합계 | ₩17,150,000 | 부가세 별도 |
```

JSON excerpt:

```json
{
  "headers": ["구분", "품목", "수량", "금액(원) / 단가", "금액(원) / 합계", "비고"],
  "records": [{"구분": "사무용품", "품목": "토너 카트리지", "수량": "15개", "금액(원) / 단가": "110,000", "금액(원) / 합계": "1,650,000", "비고": "재생품"}],
  "typed_records": [{"구분": "사무용품", "품목": "토너 카트리지", "수량": 15, "금액(원) / 단가": 110000, "금액(원) / 합계": 1650000, "비고": "재생품"}],
  "merged_cells": [{"row": 0, "col": 3, "row_span": 1, "col_span": 2, "text": "금액(원)"}, {"row": 5, "col": 0, "row_span": 1, "col_span": 4, "text": "합계"}]
}
```

`raw_grid` repeats a merged cell's text across every grid position it covers, so downstream code can index `[row][col]` directly.

## Docker

```bash
docker build -t hwp-table-mcp .
docker run --rm -p 8000:8000 hwp-table-mcp                      # REST API
docker run --rm -i hwp-table-mcp python -m hwp_table_mcp.mcp_server   # MCP over stdio
```

## Apify Actor

`.actor/actor.json` + `.actor/input_schema.json` are included. Input: `fileBase64` or `fileUrl`, `outputFormat`,
`tablesOnly`, `tableIndex`, `includeNested`. The result is stored as `OUTPUT` in the default key-value store.

## Tests

```bash
pip install -r requirements.txt pytest httpx
python -m pytest -q
```

Fixtures in `fixtures/` are synthetic documents generated by `hwp_table_mcp/fixtures.py`
(valid KS X 6101 HWPX packages and OLE2 HWP5 files with compressed/uncompressed streams).

## Limitations

- Password-encrypted, distribution (배포용) and DRM HWP files, HWP 3.x and HWPML (.hml) are not supported; the API returns a clear error.
- Header detection is heuristic when the file does not mark header cells.
- Drawings, images and equations are skipped (text boxes inside tables are read as cell paragraphs).
- The HWP5 reader follows the public Hancom HWP 5.0 specification; unusual producer variants may need extra fixtures.
- The Docker image has not been built on this machine (no Docker daemon available); the package itself installs cleanly with pip.

## Pricing draft (not published)

**Apify Store – pay per event (draft)**
- `document-processed`: $0.004 per document (includes all tables, JSON + Markdown + CSV)
- Free tier suggestion: first 200 documents / month for new users
- Optional: $0.001 per additional table beyond 20 tables in one document

**Polar – hosted API plans (draft)**
- Free: 100 documents / month
- Developer: $9 / month, 5,000 documents
- Team: $29 / month, 30,000 documents, priority support
- Self-hosted / commercial license (one-time): $149

These prices are proposals only; nothing has been listed or published.

<!-- gumroad-store-links -->
## Related kits on Gumroad / 관련 Gumroad 키트

- **Agent Memory Guard & Scoped MCP Trust Harness v1** ($17): provenance-gated memory and a fail-closed scoped MCP policy gate for agents that read untrusted documents — [apricotgeranium.gumroad.com/l/qoscaq](https://apricotgeranium.gumroad.com/l/qoscaq)
- **All products / 전체 상품**: [apricotgeranium.gumroad.com](https://apricotgeranium.gumroad.com)

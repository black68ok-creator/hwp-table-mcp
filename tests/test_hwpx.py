import csv
import io
import zipfile

import pytest

from conftest import EXPECTED_PROC_GRID
from hwp_table_mcp import fixtures as fx
from hwp_table_mcp.document import HwpParseError, UnsupportedDocumentError, detect_format, extract_document


def test_detect_hwpx(hwpx_proc):
    assert detect_format(hwpx_proc) == "hwpx"


def test_fixture_is_valid_zip_with_mimetype_first(hwpx_proc):
    z = zipfile.ZipFile(io.BytesIO(hwpx_proc))
    assert z.testzip() is None
    first = z.infolist()[0]
    assert first.filename == "mimetype" and first.compress_type == zipfile.ZIP_STORED
    assert z.read("mimetype") == b"application/hwp+zip"
    assert "Contents/section0.xml" in z.namelist()


def test_format_field(hwpx_proc):
    assert extract_document(hwpx_proc)["format"] == "hwpx"


def test_metadata(hwpx_proc):
    m = extract_document(hwpx_proc)["metadata"]
    assert m["title"] == "물품 구매 요구서"
    assert m["language"] == "ko"
    assert m["creator"] == "Fixture Generator"
    assert m["section_count"] == 1


def test_paragraphs_reading_order(hwpx_proc):
    d = extract_document(hwpx_proc)
    assert d["paragraphs"] == ["물품 구매 요구서", "아래와 같이 물품 구매를 요청합니다.", "※ 납품 기한은 계약일로부터 30일 이내."]


def test_blocks_order(hwpx_proc):
    b = extract_document(hwpx_proc)["blocks"]
    assert [x["type"] for x in b] == ["paragraph", "paragraph", "table", "paragraph"]
    assert b[2]["table_index"] == 0


def test_table_count(hwpx_proc):
    assert extract_document(hwpx_proc)["table_count"] == 1


def test_grid_exact(hwpx_proc):
    t = extract_document(hwpx_proc)["tables"][0]
    assert t["raw_grid"] == EXPECTED_PROC_GRID


def test_dimensions(hwpx_proc):
    t = extract_document(hwpx_proc)["tables"][0]
    assert (t["row_count"], t["col_count"]) == (6, 6)


def test_caption(hwpx_proc):
    assert extract_document(hwpx_proc)["tables"][0]["caption"] == "<표 1> 물품 구매 내역"


def test_header_rows_detected(hwpx_proc):
    t = extract_document(hwpx_proc)["tables"][0]
    assert t["header_row_count"] == 2
    assert t["header_rows"] == EXPECTED_PROC_GRID[:2]


def test_flattened_headers(hwpx_proc):
    t = extract_document(hwpx_proc)["tables"][0]
    assert t["headers"] == ["구분", "품목", "수량", "금액(원) / 단가", "금액(원) / 합계", "비고"]


def test_rows_exclude_headers(hwpx_proc):
    t = extract_document(hwpx_proc)["tables"][0]
    assert t["rows"] == EXPECTED_PROC_GRID[2:]


def test_records(hwpx_proc):
    recs = extract_document(hwpx_proc)["tables"][0]["records"]
    assert len(recs) == 4
    assert recs[1] == {"구분": "사무용품", "품목": "토너 카트리지", "수량": "15개", "금액(원) / 단가": "110,000",
                       "금액(원) / 합계": "1,650,000", "비고": "재생품"}


def test_typed_records(hwpx_proc):
    tr = extract_document(hwpx_proc)["tables"][0]["typed_records"]
    assert tr[0]["수량"] == 120
    assert tr[0]["금액(원) / 단가"] == 25000
    assert tr[2]["금액(원) / 합계"] == 12500000
    assert tr[3]["금액(원) / 합계"] == 17150000
    assert tr[0]["비고"] is None


def test_rowspan_fill(hwpx_proc):
    g = extract_document(hwpx_proc)["tables"][0]["raw_grid"]
    assert g[2][0] == g[3][0] == "사무용품"
    assert g[0][5] == g[1][5] == "비고"


def test_colspan_fill(hwpx_proc):
    g = extract_document(hwpx_proc)["tables"][0]["raw_grid"]
    assert g[0][3] == g[0][4] == "금액(원)"
    assert g[5][:4] == ["합계"] * 4


def test_merged_cells_list(hwpx_proc):
    m = extract_document(hwpx_proc)["tables"][0]["merged_cells"]
    spans = {(c["row"], c["col"], c["row_span"], c["col_span"]) for c in m}
    assert spans == {(0, 0, 2, 1), (0, 1, 2, 1), (0, 2, 2, 1), (0, 3, 1, 2), (0, 5, 2, 1), (2, 0, 2, 1),
                     (5, 0, 1, 4)}


def test_cells_have_origin_addresses(hwpx_proc):
    cells = extract_document(hwpx_proc)["tables"][0]["cells"]
    assert len(cells) == 27
    assert any(c["row"] == 1 and c["col"] == 3 and c["text"] == "단가" for c in cells)


def test_header_flag_recorded(hwpx_proc):
    m = extract_document(hwpx_proc)["tables"][0]["merged_cells"]
    assert all(c.get("is_header") for c in m if c["row"] == 0)


def test_multiparagraph_cell(hwpx_proc):
    cells = extract_document(hwpx_proc)["tables"][0]["cells"]
    c = next(c for c in cells if c["text"].startswith("노트북"))
    assert c["paragraphs"] == ["노트북", "(15인치)"]


def test_column_types(hwpx_proc):
    ct = {c["name"]: c for c in extract_document(hwpx_proc)["tables"][0]["column_types"]}
    assert ct["수량"]["type"] == "quantity" and ct["수량"]["numeric"]
    assert set(ct["수량"]["units"]) == {"박스", "개", "대"}
    assert ct["금액(원) / 단가"]["numeric"]
    assert ct["구분"]["type"] == "text"


def test_markdown_table(hwpx_proc):
    md = extract_document(hwpx_proc)["tables"][0]["markdown"]
    lines = md.splitlines()
    assert lines[0] == "| 구분 | 품목 | 수량 | 금액(원) / 단가 | 금액(원) / 합계 | 비고 |"
    assert lines[1] == "| --- | --- | --- | --- | --- | --- |"
    assert lines[2] == "| 사무용품 | A4 복사용지<br>(80g) | 120박스 | 25,000 | 3,000,000 |  |"
    assert len(lines) == 6


def test_csv_roundtrip(hwpx_proc):
    t = extract_document(hwpx_proc)["tables"][0]
    rows = list(csv.reader(io.StringIO(t["csv"])))
    assert rows[0] == t["headers"]
    assert rows[1:] == t["rows"]


def test_document_markdown_contains_paragraphs_and_table(hwpx_proc):
    md = extract_document(hwpx_proc)["markdown"]
    assert md.startswith("물품 구매 요구서\n\n아래와 같이")
    assert "| 구분 | 품목 |" in md
    assert md.rstrip().endswith("※ 납품 기한은 계약일로부터 30일 이내.")


def test_document_text(hwpx_proc):
    txt = extract_document(hwpx_proc)["text"]
    assert "토너 카트리지" in txt and "\t" in txt


def test_no_warnings(hwpx_proc):
    assert extract_document(hwpx_proc)["tables"][0]["warnings"] == []


# ---------- multi-section ----------

def test_multisection_count(hwpx_multi):
    assert extract_document(hwpx_multi)["metadata"]["section_count"] == 3


def test_multisection_paragraph_order(hwpx_multi):
    assert extract_document(hwpx_multi)["paragraphs"] == ["제1장 총칙", "제2장 세부내역", "다음 표를 참조", "끝.", "부록"]


def test_multisection_tables(hwpx_multi):
    d = extract_document(hwpx_multi)
    assert d["table_count"] == 4
    assert [t["section"] for t in d["tables"]] == [0, 1, 2, 2]


def test_multisection_simple_table(hwpx_multi):
    t = extract_document(hwpx_multi)["tables"][0]
    assert t["raw_grid"] == [["항목", "값"], ["계약금액", "1억 2,500만원"], ["낙찰률", "87.5%"]]
    assert t["typed_records"][0]["값"] == 125000000
    assert t["typed_records"][1]["값"] == 87.5


def test_inline_table_after_text_same_paragraph(hwpx_multi):
    b = extract_document(hwpx_multi)["blocks"]
    texts = [(x["type"], x.get("text")) for x in b]
    i = texts.index(("paragraph", "다음 표를 참조"))
    assert b[i + 1]["type"] == "table"


def test_nested_table(hwpx_multi):
    d = extract_document(hwpx_multi)
    outer, inner = d["tables"][2], d["tables"][3]
    assert not outer["nested"] and inner["nested"] and inner["depth"] == 1
    assert inner["raw_grid"] == [["세부", "값"], ["a", "1"]]
    assert "세부\t값" in outer["raw_grid"][1][1]
    cell = next(c for c in outer["cells"] if c.get("nested_tables"))
    assert cell["nested_tables"] == [3]


def test_spine_order_respected():
    s0 = fx.section_xml([fx.p("ZERO")])
    s1 = fx.section_xml([fx.p("ONE")])
    d = extract_document(fx.build_hwpx([s0, s1], spine_order=[1, 0]))
    assert d["paragraphs"] == ["ONE", "ZERO"]


def test_table_without_celladdr_falls_back_to_position():
    tc = lambda txt: (f'<hp:tc header="0"><hp:subList>{fx.p(txt)}</hp:subList></hp:tc>')
    tbl = ('<hp:tbl rowCnt="2" colCnt="2"><hp:tr>' + tc("a") + tc("b") + "</hp:tr><hp:tr>" + tc("c") + tc("d")
           + "</hp:tr></hp:tbl>")
    d = extract_document(fx.build_hwpx([fx.section_xml([fx.p([fx.run_table(tbl)])])]))
    assert d["tables"][0]["raw_grid"] == [["a", "b"], ["c", "d"]]


def test_special_chars_in_cells():
    rows = [[fx.cell(0, 0, "기호"), fx.cell(0, 1, "값")],
            [fx.cell(1, 0, "a|b & <c>"), fx.cell(1, 1, "\"quoted\"")]]
    d = extract_document(fx.build_hwpx([fx.section_xml([fx.p([fx.run_table(fx.table(rows, 2, 2))])])]))
    t = d["tables"][0]
    assert t["raw_grid"][1] == ["a|b & <c>", '"quoted"']
    assert "a\\|b & <c>" in t["markdown"]
    rows_csv = list(csv.reader(io.StringIO(t["csv"])))
    assert rows_csv[1] == ["a|b & <c>", '"quoted"']


def test_tab_and_linebreak_in_text():
    para = '<hp:p><hp:run><hp:t>앞<hp:tab/>뒤<hp:lineBreak/>다음</hp:t></hp:run></hp:p>'
    d = extract_document(fx.build_hwpx([fx.section_xml([para])]))
    assert d["paragraphs"] == ["앞\t뒤\n다음"]


def test_three_row_header():
    rows = [
        [fx.cell(0, 0, "사업", rs=3, header=True), fx.cell(0, 1, "예산", cs=2, header=True)],
        [fx.cell(1, 1, "국비", cs=1, header=True), fx.cell(1, 2, "지방비", header=True)],
        [fx.cell(2, 1, "금액", header=True), fx.cell(2, 2, "금액", header=True)],
        [fx.cell(3, 0, "A사업"), fx.cell(3, 1, "100"), fx.cell(3, 2, "200")],
    ]
    d = extract_document(fx.build_hwpx([fx.section_xml([fx.p([fx.run_table(fx.table(rows, 4, 3))])])]))
    t = d["tables"][0]
    assert t["header_row_count"] == 3
    assert t["headers"] == ["사업", "예산 / 국비 / 금액", "예산 / 지방비 / 금액"]
    assert t["records"] == [{"사업": "A사업", "예산 / 국비 / 금액": "100", "예산 / 지방비 / 금액": "200"}]


def test_duplicate_headers_made_unique():
    rows = [[fx.cell(0, 0, "이름"), fx.cell(0, 1, "이름")], [fx.cell(1, 0, "가"), fx.cell(1, 1, "나")]]
    t = extract_document(fx.build_hwpx([fx.section_xml([fx.p([fx.run_table(fx.table(rows, 2, 2))])])]))["tables"][0]
    assert t["headers"] == ["이름", "이름_2"]


def test_table_without_header():
    rows = [[fx.cell(0, 0, "1"), fx.cell(0, 1, "2")], [fx.cell(1, 0, "3"), fx.cell(1, 1, "4")]]
    t = extract_document(fx.build_hwpx([fx.section_xml([fx.p([fx.run_table(fx.table(rows, 2, 2))])])]))["tables"][0]
    assert t["header_row_count"] == 0
    assert t["headers"] == ["column_1", "column_2"]
    assert len(t["rows"]) == 2


def test_empty_table():
    tbl = '<hp:tbl rowCnt="0" colCnt="0"></hp:tbl>'
    d = extract_document(fx.build_hwpx([fx.section_xml([fx.p([fx.run_table(tbl)])])]))
    assert d["table_count"] == 1 and d["tables"][0]["raw_grid"] == []


def test_document_without_tables():
    d = extract_document(fx.build_hwpx([fx.section_xml([fx.p("표 없음")])]))
    assert d["table_count"] == 0 and d["paragraphs"] == ["표 없음"]


# ---------- error handling ----------

def test_encrypted_hwpx_rejected():
    with pytest.raises(UnsupportedDocumentError):
        extract_document(fx.build_hwpx([fx.section_xml([fx.p("x")])], encrypt=True))


def test_zip_without_sections_rejected():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("hello.txt", "hi")
    with pytest.raises(HwpParseError):
        extract_document(buf.getvalue())


def test_malformed_section_xml_rejected():
    with pytest.raises(HwpParseError):
        extract_document(fx.build_hwpx(["<hs:sec><unclosed>"]))


def test_truncated_zip_rejected():
    data = fx.sample_procurement_hwpx()
    with pytest.raises(HwpParseError):
        extract_document(data[: len(data) // 2])


def test_unknown_format_rejected():
    with pytest.raises(HwpParseError):
        extract_document(b"hello world, not a document")


def test_hwp3_rejected():
    with pytest.raises(UnsupportedDocumentError):
        extract_document(b"HWP Document File V3.00 \x1a\x01\x02\x03\x04\x05" + b"\x00" * 20)


def test_xxe_not_resolved():
    evil = ('<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/hostname">]>'
            '<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
            'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph"><hp:p><hp:run><hp:t>&x;</hp:t></hp:run></hp:p></hs:sec>')
    try:
        d = extract_document(fx.build_hwpx([evil]))
    except HwpParseError:
        return
    import socket
    host = socket.gethostname()
    assert all(host not in p for p in d["paragraphs"])

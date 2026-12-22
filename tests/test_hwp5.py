import io

import olefile
import pytest

from conftest import EXPECTED_PROC_GRID
from hwp_table_mcp import fixtures as fx
from hwp_table_mcp.document import HwpParseError, UnsupportedDocumentError, detect_format, extract_document
from hwp_table_mcp.hwp5 import decode_para_text, read_records
import struct


def test_detect_hwp5(hwp_proc):
    assert detect_format(hwp_proc) == "hwp5"


def test_generated_ole_is_valid(hwp_proc):
    ole = olefile.OleFileIO(io.BytesIO(hwp_proc))
    assert ole.exists("FileHeader") and ole.exists("BodyText/Section0")
    assert ole.openstream("FileHeader").read().startswith(b"HWP Document File")


def test_format_field(hwp_proc):
    d = extract_document(hwp_proc)
    assert d["format"] == "hwp5"
    assert d["metadata"]["version"] == "5.0.3.0"
    assert d["metadata"]["compressed"] is True


def test_hwp5_grid_exact(hwp_proc):
    assert extract_document(hwp_proc)["tables"][0]["raw_grid"] == EXPECTED_PROC_GRID


def test_hwp5_matches_hwpx(hwp_proc, hwpx_proc):
    a = extract_document(hwp_proc)["tables"][0]
    b = extract_document(hwpx_proc)["tables"][0]
    for k in ("raw_grid", "headers", "records", "typed_records", "markdown", "csv", "header_row_count"):
        assert a[k] == b[k], k
    spans = lambda t: {(c["row"], c["col"], c["row_span"], c["col_span"]) for c in t["merged_cells"]}
    assert spans(a) == spans(b)


def test_hwp5_uncompressed():
    d = extract_document(fx.sample_procurement_hwp5(compress=False))
    assert d["metadata"]["compressed"] is False
    assert d["tables"][0]["raw_grid"] == EXPECTED_PROC_GRID


def test_hwp5_paragraphs(hwp_proc):
    d = extract_document(hwp_proc)
    assert d["paragraphs"] == ["물품 구매 요구서", "아래와 같이 물품 구매를 요청합니다.", "※ 납품 기한은 계약일로부터 30일 이내."]
    assert [b["type"] for b in d["blocks"]] == ["paragraph", "paragraph", "table", "paragraph"]


def test_hwp5_headers(hwp_proc):
    t = extract_document(hwp_proc)["tables"][0]
    assert t["header_row_count"] == 2
    assert t["headers"] == ["구분", "품목", "수량", "금액(원) / 단가", "금액(원) / 합계", "비고"]


def test_hwp5_multiparagraph_cell(hwp_proc):
    cells = extract_document(hwp_proc)["tables"][0]["cells"]
    assert any(c["paragraphs"] == ["A4 복사용지", "(80g)"] for c in cells)


def test_hwp5_multisection(hwp_multi):
    d = extract_document(hwp_multi)
    assert d["metadata"]["section_count"] == 2
    assert d["paragraphs"] == ["제1장 총칙", "제2장", "탭\t구분 텍스트"]
    assert d["table_count"] == 1
    assert d["tables"][0]["typed_records"][0]["값"] == 125000000


def test_hwp5_nested_table(nested_hwp):
    d = extract_document(nested_hwp)
    assert d["table_count"] == 2
    assert d["tables"][0]["nested"] is False and d["tables"][1]["nested"] is True
    assert d["tables"][1]["raw_grid"] == [["세부", "값"], ["a", "1"]]
    assert d["tables"][1]["section"] == 0


def test_hwp5_password_protected():
    with pytest.raises(UnsupportedDocumentError, match="password"):
        extract_document(fx.sample_procurement_hwp5(flags_extra=0x02))


def test_hwp5_distribution_document():
    with pytest.raises(UnsupportedDocumentError, match="distribution"):
        extract_document(fx.sample_procurement_hwp5(flags_extra=0x04))


def test_hwp5_drm_document():
    with pytest.raises(UnsupportedDocumentError, match="DRM"):
        extract_document(fx.sample_procurement_hwp5(flags_extra=0x10))


def test_ole_without_fileheader():
    with pytest.raises(HwpParseError):
        extract_document(fx.build_ole({"DocInfo": b"\x00" * 10}, []))


def test_ole_bad_signature():
    with pytest.raises(HwpParseError, match="signature"):
        extract_document(fx.build_ole({"FileHeader": b"Not HWP".ljust(256, b"\x00")}, []))


def test_corrupt_ole():
    with pytest.raises(HwpParseError):
        extract_document(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 100)


def test_hwp5_large_stream_uses_fat_not_mini():
    paras = [f"문단 {i} " + "가나다라마바사아자차카타파하" * 20 for i in range(300)]
    data = fx.build_hwp5([fx.hwp_section(paras)], compress=False)
    ole = olefile.OleFileIO(io.BytesIO(data))
    assert ole.get_size("BodyText/Section0") >= 4096
    d = extract_document(data)
    assert d["paragraphs"] == paras


def test_decode_para_text_controls():
    units = [ord("A"), 9, 0, 0, 0, 0, 0, 0, 9, ord("B"), 10, ord("C"), 11, 0, 0, 0, 0, 0, 11, 13]
    data = struct.pack(f"<{len(units)}H", *units)
    assert decode_para_text(data) == "A\tB\nC"


def test_decode_surrogate_pair():
    data = struct.pack("<HHH", 0xD83D, 0xDE00, 13)
    assert decode_para_text(data) == "😀"


def test_record_extended_size():
    payload = b"x" * 5000
    recs = read_records(fx.rec(67, 1, payload))
    assert recs == [(67, 1, payload)]

import pytest

from hwp_table_mcp.grid import Cell, build_grid
from hwp_table_mcp.normalize import classify_cell, parse_korean_amount


@pytest.mark.parametrize("text,expected", [
    ("1,234", 1234),
    ("-5", -5),
    ("3.14", 3.14),
    ("(1,000)", -1000),
    ("△2,500", -2500),
])
def test_plain_numbers(text, expected):
    info = classify_cell(text)
    assert info["type"] == "number" and info["value"] == expected


@pytest.mark.parametrize("text,expected", [
    ("₩17,150,000", 17150000),
    ("1,000원", 1000),
    ("금 삼".replace("삼", "") + "1,000원정", 1000),
    ("1억 2,500만원", 125000000),
    ("3천만원", 30000000),
    ("2조 3억원", 2000300000000),
    ("5백만원", 5000000),
    ("12천원", 12000),
])
def test_currency(text, expected):
    info = classify_cell(text)
    assert info["type"] == "currency", info
    assert info["value"] == expected
    assert info["currency"] == "KRW"


def test_parse_korean_amount_direct():
    assert parse_korean_amount("1억2천만원") == 120000000


def test_percent():
    assert classify_cell("87.5%") == {"type": "percent", "value": 87.5, "unit": "%"}


@pytest.mark.parametrize("text,value,unit", [("120박스", 120, "박스"), ("10대", 10, "대"), ("33.5㎡", 33.5, "㎡"),
                                             ("15평", 15, "평")])
def test_quantity(text, value, unit):
    info = classify_cell(text)
    assert info == {"type": "quantity", "value": value, "unit": unit}


@pytest.mark.parametrize("text,iso", [("2026.12.31 납품".split()[0], "2026-12-31"), ("2026-01-05", "2026-01-05"),
                                      ("2026년 3월 2일", "2026-03-02"), ("2026.12", "2026-12")])
def test_dates(text, iso):
    info = classify_cell(text)
    assert info["type"] == "date" and info["value"] == iso


def test_business_number_format_kept_as_text():
    assert classify_cell("123-45-67890")["type"] == "business_number"


def test_leading_zero_code_is_text():
    assert classify_cell("0012")["type"] == "text"


def test_empty():
    assert classify_cell("  ")["type"] == "empty"


def test_text():
    assert classify_cell("사무용품") == {"type": "text", "value": "사무용품"}


def test_build_grid_spans():
    cells = [Cell(0, 0, row_span=2, col_span=2, text="A"), Cell(0, 2, text="B"), Cell(1, 2, text="C"),
             Cell(2, 0, text="D"), Cell(2, 1, text="E"), Cell(2, 2, text="F")]
    grid, owners, rows, cols, warns = build_grid(cells, 3, 3)
    assert grid == [["A", "A", "B"], ["A", "A", "C"], ["D", "E", "F"]]
    assert warns == []


def test_build_grid_overlap_warning():
    cells = [Cell(0, 0, col_span=2, text="A"), Cell(0, 1, text="B")]
    grid, owners, rows, cols, warns = build_grid(cells)
    assert warns and grid[0][1] == "A"


def test_build_grid_zero_span_clamped_by_parser():
    cells = [Cell(0, 0, text="x")]
    grid, *_ = build_grid(cells)
    assert grid == [["x"]]

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hwp_table_mcp import fixtures as fx  # noqa: E402


@pytest.fixture(scope="session")
def hwpx_proc() -> bytes:
    return (ROOT / "fixtures" / "procurement_complex.hwpx").read_bytes()


@pytest.fixture(scope="session")
def hwpx_multi() -> bytes:
    return (ROOT / "fixtures" / "multisection.hwpx").read_bytes()


@pytest.fixture(scope="session")
def hwp_proc() -> bytes:
    return (ROOT / "fixtures" / "procurement_complex.hwp").read_bytes()


@pytest.fixture(scope="session")
def hwp_multi() -> bytes:
    return (ROOT / "fixtures" / "multisection.hwp").read_bytes()


@pytest.fixture(scope="session")
def nested_hwp() -> bytes:
    inner = {"cells": [{"row": 0, "col": 0, "paras": ["세부"]}, {"row": 0, "col": 1, "paras": ["값"]},
                       {"row": 1, "col": 0, "paras": ["a"]}, {"row": 1, "col": 1, "paras": ["1"]}],
             "rows": 2, "cols": 2}
    cells = [{"row": 0, "col": 0, "paras": ["구분"]}, {"row": 0, "col": 1, "paras": ["내용"]},
             {"row": 1, "col": 0, "paras": ["내부표"]}, {"row": 1, "col": 1, "paras": ["아래 표 참조", inner]}]
    return fx.build_hwp5([fx.hwp_section(["부록", ("table", cells, 2, 2)])])


EXPECTED_PROC_GRID = [
    ["구분", "품목", "수량", "금액(원)", "금액(원)", "비고"],
    ["구분", "품목", "수량", "단가", "합계", "비고"],
    ["사무용품", "A4 복사용지\n(80g)", "120박스", "25,000", "3,000,000", ""],
    ["사무용품", "토너 카트리지", "15개", "110,000", "1,650,000", "재생품"],
    ["전산장비", "노트북\n(15인치)", "10대", "1,250,000", "12,500,000", "2026.12.31 납품"],
    ["합계", "합계", "합계", "합계", "₩17,150,000", "부가세 별도"],
]

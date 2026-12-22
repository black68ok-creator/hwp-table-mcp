"""Heuristic normalizer for Korean procurement / legal / financial tables."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

_UNIT_MULT = {"조": 10**12, "억": 10**8, "만": 10**4, "천": 10**3, "백": 10**2, "십": 10}
_CURRENCIES = {"원": "KRW", "₩": "KRW", "￦": "KRW", "KRW": "KRW", "달러": "USD", "$": "USD",
               "USD": "USD", "엔": "JPY", "¥": "JPY", "€": "EUR", "유로": "EUR"}
_COUNT_UNITS = ["백만원", "천원", "만원", "억원", "개", "식", "명", "건", "대", "매", "세트", "SET", "set",
                "EA", "ea", "㎡", "m2", "m²", "평", "kg", "g", "t", "톤", "km", "m", "L", "ℓ", "박스", "권",
                "시간", "일", "개월", "월", "년", "회", "%", "점", "주", "본", "장", "부", "호"]

_NUM_RE = re.compile(r"^[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?$|^[+-]?\d+(?:\.\d+)?$")
_KOREAN_AMOUNT_RE = re.compile(r"^[\d,.조억만천백십\s]+$")
_KOREAN_NUMERAL_RE = re.compile(r"^[일이삼사오육칠팔구십백천만억조영공]+\s*(?:원정|원)$")
_DATE_RE = re.compile(
    r"^\s*(?:(\d{4})\s*[.\-/년]\s*)?(\d{1,2})\s*[.\-/월]\s*(\d{1,2})\s*[.일]?\s*$|^\s*(\d{4})\s*[.\-/년]\s*(\d{1,2})\s*[.월]?\s*$")
_BIZNO_RE = re.compile(r"^\d{3}-\d{2}-\d{5}$")


def _to_number(s: str):
    try:
        d = Decimal(s.replace(",", ""))
    except InvalidOperation:
        return None
    if d == d.to_integral_value():
        return int(d)
    return float(d)


def parse_korean_amount(text: str):
    """Parse '1억 2,500만원', '3천만원', '금1,000원정', '2조 3억원' -> int/float."""
    s = text.replace(" ", "")
    if s.startswith("금"):
        s = s[1:]
    if s.endswith("정"):
        s = s[:-1]
    if s.endswith("원"):
        s = s[:-1]
    tokens = re.findall(r"[\d,.]+|[조억만천백십]", s)
    if not tokens or "".join(tokens) != s:
        return None
    total = 0
    group = 0
    pending = None
    for tok in tokens:
        if tok in ("천", "백", "십"):
            n = pending if pending is not None else 1
            group += n * _UNIT_MULT[tok]
            pending = None
        elif tok in ("만", "억", "조"):
            group += pending if pending is not None else 0
            if group == 0:
                group = 1
            total += group * _UNIT_MULT[tok]
            group = 0
            pending = None
        else:
            if pending is not None:
                return None
            pending = _to_number(tok)
            if pending is None:
                return None
    group += pending if pending is not None else 0
    return total + group


def classify_cell(text: str) -> dict:
    """Classify a cell's text and return {type, value, unit?, currency?}."""
    t = (text or "").strip()
    if t == "":
        return {"type": "empty", "value": None}
    # business registration number checksum-format
    if _BIZNO_RE.match(t):
        return {"type": "business_number", "value": t}
    # year.month (e.g. 2026.12) - only when written with a 4-digit year and 2-digit month
    m = re.fullmatch(r"((?:19|20)\d{2})\.(\d{2})", t)
    if m and 1 <= int(m.group(2)) <= 12:
        return {"type": "date", "value": f"{m.group(1)}-{m.group(2)}"}
    neg = False
    core = t
    if (core.startswith("(") and core.endswith(")")) or (core.startswith("△") or core.startswith("▲")):
        neg = True
        core = core.strip("()△▲ ").strip()
    # percent
    m = re.fullmatch(r"([+-]?[\d,.]+)\s*%", core)
    if m and _to_number(m.group(1)) is not None:
        v = _to_number(m.group(1))
        return {"type": "percent", "value": -v if neg else v, "unit": "%"}
    # currency prefix/suffix
    cur = None
    if core.startswith("금") and core.rstrip().endswith(("원", "원정")):
        core = core[1:].strip()
        cur = "KRW"
    body = core
    for sym in ("₩", "￦", "$", "¥", "€", "KRW", "USD"):
        if body.startswith(sym):
            cur = _CURRENCIES[sym]
            body = body[len(sym):].strip()
            break
    for suf in ("원정", "원", "달러", "엔", "유로"):
        if body.endswith(suf):
            cur = cur or _CURRENCIES[suf.replace("정", "")]
            body = body[: -len(suf)].strip()
            break
    if _NUM_RE.match(body):
        v = _to_number(body)
        if cur:
            return {"type": "currency", "value": -v if neg else v, "currency": cur}
        # plain number: keep leading-zero codes (e.g. '0012') as text
        if re.fullmatch(r"0\d+", body):
            return {"type": "text", "value": t}
        return {"type": "number", "value": -v if neg else v}
    if (cur or re.search(r"[조억만천백십]", body)) and re.search(r"[조억만천백십]", body) \
            and _KOREAN_AMOUNT_RE.match(body):
        v = parse_korean_amount(body)
        if v is not None:
            return {"type": "currency", "value": -v if neg else v, "currency": cur}
    # number + unit
    for u in sorted(_COUNT_UNITS, key=len, reverse=True):
        if core.endswith(u):
            b = core[: -len(u)].strip()
            if _NUM_RE.match(b):
                v = _to_number(b)
                if u in ("백만원", "천원", "만원", "억원"):
                    mult = {"백만원": 10**6, "천원": 10**3, "만원": 10**4, "억원": 10**8}[u]
                    return {"type": "currency", "value": (-v if neg else v) * mult, "currency": "KRW",
                            "unit": u}
                return {"type": "quantity", "value": -v if neg else v, "unit": u}
            if re.search(r"[조억만천백십]", b) and u.endswith("원"):
                pass
    # date
    m = _DATE_RE.match(t)
    if m:
        if m.group(1) or m.group(2):
            y, mo, d = m.group(1), m.group(2), m.group(3)
            if 1 <= int(mo) <= 12 and 1 <= int(d) <= 31:
                iso = f"{int(y):04d}-{int(mo):02d}-{int(d):02d}" if y else f"--{int(mo):02d}-{int(d):02d}"
                return {"type": "date", "value": iso}
        elif m.group(4):
            y, mo = m.group(4), m.group(5)
            if 1 <= int(mo) <= 12:
                return {"type": "date", "value": f"{int(y):04d}-{int(mo):02d}"}
    return {"type": "text", "value": t}


_NUMERIC_TYPES = {"number", "currency", "percent", "quantity"}


def _is_numeric_like(text: str) -> bool:
    return classify_cell(text)["type"] in _NUMERIC_TYPES


def _uniq(names: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for i, n in enumerate(names):
        n = n.strip() or f"column_{i + 1}"
        if n in seen:
            seen[n] += 1
            n = f"{n}_{seen[n]}"
        else:
            seen[n] = 1
        out.append(n)
    return out


def detect_header_rows(grid, owners, cells, rows, cols) -> int:
    """Return the number of header rows at the top of the table."""
    if rows == 0 or cols == 0:
        return 0
    # explicit header flags from the file (HWPX header="1")
    flagged = 0
    for r in range(rows):
        idxs = {owners[r][c] for c in range(cols) if owners[r][c] is not None}
        if idxs and all(cells[i].is_header for i in idxs):
            flagged = r + 1
        else:
            break
    if flagged:
        return flagged
    if rows == 1:
        # single-row table: header only if all text
        return 1 if all(not _is_numeric_like(x) for x in grid[0]) and any(grid[0]) else 0

    def text_ratio(r):
        vals = [grid[r][c] for c in range(cols)]
        nonempty = [v for v in vals if v.strip()]
        if not nonempty:
            return 0.0
        return sum(1 for v in nonempty if not _is_numeric_like(v)) / len(nonempty)

    def has_hspan_origin(r):
        for c in range(cols):
            i = owners[r][c]
            if i is not None and cells[i].row == r and cells[i].col_span > 1:
                return True
        return False

    def has_vspan_from(r):
        for c in range(cols):
            i = owners[r][c]
            if i is not None and cells[i].row == r and cells[i].row_span > 1:
                return True
        return False

    if text_ratio(0) < 0.6:
        return 0
    h = 1
    # multi-row headers: continue while the row above merged horizontally/vertically into this row
    while h < rows - 1 and h < 4:
        prev_spans = has_hspan_origin(h - 1) or has_vspan_from(h - 1) or any(
            owners[h][c] is not None and cells[owners[h][c]].row < h for c in range(cols))
        if prev_spans and text_ratio(h) >= 0.6:
            h += 1
        else:
            break
    # don't let headers swallow all rows
    if h >= rows:
        h = rows - 1
    return h


def normalize_table(grid, owners, cells, rows, cols) -> dict:
    header_rows = detect_header_rows(grid, owners, cells, rows, cols)
    if header_rows:
        headers = []
        for c in range(cols):
            parts: list[str] = []
            for r in range(header_rows):
                v = " ".join(grid[r][c].split())
                if v and (not parts or parts[-1] != v):
                    parts.append(v)
            headers.append(" / ".join(parts))
        headers = _uniq(headers)
    else:
        headers = [f"column_{c + 1}" for c in range(cols)]
    data_rows = [list(grid[r]) for r in range(header_rows, rows)]
    records = []
    typed_records = []
    for row in data_rows:
        records.append({headers[c]: row[c] for c in range(cols)})
        typed_records.append({headers[c]: classify_cell(row[c])["value"] for c in range(cols)})
    column_types = []
    for c in range(cols):
        counts: dict[str, int] = {}
        units = set()
        for row in data_rows:
            info = classify_cell(row[c])
            if info["type"] == "empty":
                continue
            counts[info["type"]] = counts.get(info["type"], 0) + 1
            if info.get("unit"):
                units.add(info["unit"])
            if info.get("currency"):
                units.add(info["currency"])
        ctype = max(counts, key=counts.get) if counts else "empty"
        if len(counts) > 1 and ctype != "text":
            # mixed numeric/text -> text unless numeric majority
            total = sum(counts.values())
            if counts[ctype] / total < 0.6:
                ctype = "text"
        entry = {"index": c, "name": headers[c], "type": ctype,
                 "numeric": ctype in _NUMERIC_TYPES}
        if units:
            entry["units"] = sorted(units)
        column_types.append(entry)
    return {
        "header_row_count": header_rows,
        "headers": headers,
        "header_rows": [list(grid[r]) for r in range(header_rows)],
        "rows": data_rows,
        "records": records,
        "typed_records": typed_records,
        "column_types": column_types,
    }

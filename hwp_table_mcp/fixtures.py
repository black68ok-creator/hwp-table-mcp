"""Programmatic generators for synthetic but structurally valid HWPX and HWP5 files."""
from __future__ import annotations

import io
import struct
import zipfile
import zlib
from xml.sax.saxutils import escape

HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
HS = "http://www.hancom.co.kr/hwpml/2011/section"
HC = "http://www.hancom.co.kr/hwpml/2011/core"
HH = "http://www.hancom.co.kr/hwpml/2011/head"
OPF = "http://www.idpf.org/2007/opf/"


def p(text_or_runs) -> str:
    """Paragraph. text_or_runs: str or list of run XML fragments."""
    if isinstance(text_or_runs, str):
        runs = f'<hp:run charPrIDRef="0"><hp:t>{escape(text_or_runs)}</hp:t></hp:run>'
    else:
        runs = "".join(text_or_runs)
    return f'<hp:p id="0" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">{runs}</hp:p>'


def run_text(text: str) -> str:
    return f'<hp:run charPrIDRef="0"><hp:t>{escape(text)}</hp:t></hp:run>'


def run_table(tbl_xml: str) -> str:
    return f'<hp:run charPrIDRef="0">{tbl_xml}<hp:t/></hp:run>'


def cell(r, c, text, cs=1, rs=1, header=False, extra_paras=None, nested_tbl: str | None = None) -> str:
    paras = "".join(p(t) for t in ([text] if isinstance(text, str) else list(text)))
    if extra_paras:
        paras += "".join(p(t) for t in extra_paras)
    if nested_tbl:
        paras += p([run_table(nested_tbl)])
    return (f'<hp:tc name="" header="{1 if header else 0}" hasMargin="0" protect="0" editable="0" dirty="0" '
            f'borderFillIDRef="1"><hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" '
            f'vertAlign="CENTER" linkListIDRef="0" linkListNextIDRef="0" textWidth="0" textHeight="0" '
            f'hasTextRef="0" hasNumRef="0">{paras}</hp:subList>'
            f'<hp:cellAddr colAddr="{c}" rowAddr="{r}"/><hp:cellSpan colSpan="{cs}" rowSpan="{rs}"/>'
            f'<hp:cellSz width="5000" height="1000"/><hp:cellMargin left="141" right="141" top="141" bottom="141"/></hp:tc>')


def table(rows: list[list[str]], row_cnt: int, col_cnt: int, caption: str | None = None) -> str:
    trs = "".join("<hp:tr>" + "".join(cells) + "</hp:tr>" for cells in rows)
    cap = ""
    if caption:
        cap = (f'<hp:caption side="TOP" fullSz="0" width="8504" gap="850" lastWidth="0"><hp:subList id="" '
               f'textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="TOP">{p(caption)}</hp:subList></hp:caption>')
    return (f'<hp:tbl id="1" zOrder="0" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" '
            f'lock="0" dropcapstyle="None" pageBreak="CELL" repeatHeader="1" rowCnt="{row_cnt}" colCnt="{col_cnt}" '
            f'cellSpacing="0" borderFillIDRef="3" noAdjust="0"><hp:sz width="42520" widthRelTo="ABSOLUTE" '
            f'height="5000" heightRelTo="ABSOLUTE" protect="0"/><hp:pos treatAsChar="0" affectLSpacing="0" '
            f'flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" vertRelTo="PARA" horzRelTo="COLUMN" '
            f'vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"/><hp:outMargin left="0" right="0" '
            f'top="0" bottom="0"/><hp:inMargin left="0" right="0" top="0" bottom="0"/>{cap}{trs}</hp:tbl>')


def section_xml(paragraphs: list[str]) -> str:
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
            f'<hs:sec xmlns:hs="{HS}" xmlns:hp="{HP}" xmlns:hc="{HC}">{ "".join(paragraphs)}</hs:sec>')


def build_hwpx(sections: list[str], title: str = "테스트 문서", creator: str = "Fixture Generator",
               mimetype: str = "application/hwp+zip", spine_order: list[int] | None = None,
               encrypt: bool = False, include_preview: bool = True) -> bytes:
    buf = io.BytesIO()
    n = len(sections)
    order = spine_order if spine_order is not None else list(range(n))
    items = "".join(f'<opf:item id="section{i}" href="Contents/section{i}.xml" media-type="application/xml"/>' for i in range(n))
    spine = "".join(f'<opf:itemref idref="section{i}" linear="yes"/>' for i in order)
    hpf = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?><opf:package xmlns:opf="{OPF}" version="" '
           f'unique-identifier="" id=""><opf:metadata><opf:title>{escape(title)}</opf:title>'
           f'<opf:language>ko</opf:language><opf:meta name="creator" content="text">{escape(creator)}</opf:meta>'
           f'</opf:metadata><opf:manifest><opf:item id="header" href="Contents/header.xml" media-type="application/xml"/>'
           f'{items}</opf:manifest><opf:spine>{spine}</opf:spine></opf:package>')
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), mimetype, compress_type=zipfile.ZIP_STORED)
        z.writestr("version.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
                   '<hv:HCFVersion xmlns:hv="http://www.hancom.co.kr/hwpml/2011/version" tagetApplication="WORDPROCESSOR" '
                   'major="5" minor="1" micro="1" buildNumber="0" os="1" xmlVersion="1.4" application="Hancom Office Hangul" '
                   'appVersion="11, 0, 0, 0000"/>', compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("META-INF/container.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
                   '<ocf:container xmlns:ocf="urn:oasis:names:tc:opendocument:xmlns:container"><ocf:rootfiles>'
                   '<ocf:rootfile full-path="Contents/content.hpf" media-type="application/hwpml-package+xml"/>'
                   '</ocf:rootfiles></ocf:container>', compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("Contents/content.hpf", hpf, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("Contents/header.xml", f'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
                   f'<hh:head xmlns:hh="{HH}" version="1.4" secCnt="{n}"/>', compress_type=zipfile.ZIP_DEFLATED)
        for i, s in enumerate(sections):
            z.writestr(f"Contents/section{i}.xml", s, compress_type=zipfile.ZIP_DEFLATED)
        if include_preview:
            z.writestr("Preview/PrvText.txt", "preview", compress_type=zipfile.ZIP_DEFLATED)
    data = buf.getvalue()
    if encrypt:
        data = _set_zip_encrypted_flag(data)
    return data


def _set_zip_encrypted_flag(data: bytes) -> bytes:
    b = bytearray(data)
    i = 0
    while True:
        i = b.find(b"PK\x03\x04", i)
        if i < 0:
            break
        b[i + 6] |= 0x1
        i += 4
    i = 0
    while True:
        i = b.find(b"PK\x01\x02", i)
        if i < 0:
            break
        b[i + 8] |= 0x1
        i += 4
    return bytes(b)


# ---------------- sample documents ----------------

def procurement_table_xml() -> str:
    """Complex Korean procurement table: 2-row header with colSpan/rowSpan, merged category cells."""
    rows = [
        [cell(0, 0, "구분", rs=2, header=True), cell(0, 1, "품목", rs=2, header=True),
         cell(0, 2, "수량", rs=2, header=True), cell(0, 3, "금액(원)", cs=2, header=True),
         cell(0, 5, "비고", rs=2, header=True)],
        [cell(1, 3, "단가", header=True), cell(1, 4, "합계", header=True)],
        [cell(2, 0, "사무용품", rs=2), cell(2, 1, "A4 복사용지\n(80g)".split("\n")),
         cell(2, 2, "120박스"), cell(2, 3, "25,000"), cell(2, 4, "3,000,000"), cell(2, 5, "")],
        [cell(3, 1, "토너 카트리지"), cell(3, 2, "15개"), cell(3, 3, "110,000"), cell(3, 4, "1,650,000"),
         cell(3, 5, "재생품")],
        [cell(4, 0, "전산장비"), cell(4, 1, "노트북", extra_paras=["(15인치)"]), cell(4, 2, "10대"),
         cell(4, 3, "1,250,000"), cell(4, 4, "12,500,000"), cell(4, 5, "2026.12.31 납품")],
        [cell(5, 0, "합계", cs=4), cell(5, 4, "₩17,150,000"), cell(5, 5, "부가세 별도")],
    ]
    return table(rows, 6, 6, caption="<표 1> 물품 구매 내역")


def simple_table_xml() -> str:
    rows = [
        [cell(0, 0, "항목", header=True), cell(0, 1, "값", header=True)],
        [cell(1, 0, "계약금액"), cell(1, 1, "1억 2,500만원")],
        [cell(2, 0, "낙찰률"), cell(2, 1, "87.5%")],
    ]
    return table(rows, 3, 2)


def nested_table_xml() -> str:
    inner = table([[cell(0, 0, "세부"), cell(0, 1, "값")], [cell(1, 0, "a"), cell(1, 1, "1")]], 2, 2)
    rows = [[cell(0, 0, "구분"), cell(0, 1, "내용")],
            [cell(1, 0, "내부표"), cell(1, 1, "아래 표 참조", nested_tbl=inner)]]
    return table(rows, 2, 2)


def sample_procurement_hwpx() -> bytes:
    sec = section_xml([
        p("물품 구매 요구서"),
        p("아래와 같이 물품 구매를 요청합니다."),
        p([run_table(procurement_table_xml())]),
        p("※ 납품 기한은 계약일로부터 30일 이내."),
    ])
    return build_hwpx([sec], title="물품 구매 요구서")


def sample_multisection_hwpx() -> bytes:
    s0 = section_xml([p("제1장 총칙"), p([run_table(simple_table_xml())])])
    s1 = section_xml([p("제2장 세부내역"), p([run_text("다음 표를 참조"), run_table(procurement_table_xml())]),
                      p("끝.")])
    s2 = section_xml([p("부록"), p([run_table(nested_table_xml())])])
    return build_hwpx([s0, s1, s2], title="다중 구역 문서")


# ---------------- HWP5 (OLE2) ----------------

def rec(tag: int, level: int, data: bytes) -> bytes:
    size = len(data)
    if size < 0xFFF:
        return struct.pack("<I", tag | (level << 10) | (size << 20)) + data
    return struct.pack("<I", tag | (level << 10) | (0xFFF << 20)) + struct.pack("<I", size) + data


def _encode_text(text: str) -> bytes:
    out = bytearray()
    for ch in text:
        if ch == "\t":
            out += struct.pack("<8H", 9, 0, 0, 0, 0, 0, 0, 9)
        elif ch == "\n":
            out += struct.pack("<H", 10)
        else:
            o = ord(ch)
            if o > 0xFFFF:
                o -= 0x10000
                out += struct.pack("<HH", 0xD800 + (o >> 10), 0xDC00 + (o & 0x3FF))
            else:
                out += struct.pack("<H", o)
    out += struct.pack("<H", 13)
    return bytes(out)


def _ctrl_placeholder() -> bytes:
    return struct.pack("<8H", 11, 0x6C62, 0x2074, 0, 0, 0, 11, 0)  # extended ctrl 'tbl '


def _para(level: int, text: str = "", children: bytes = b"", has_ctrl: bool = False) -> bytes:
    body = _encode_text(text)
    if has_ctrl:
        body = _ctrl_placeholder() + body
    nchars = len(body) // 2
    header = struct.pack("<IIHHHHHH", nchars, 0, 0, 0, 1 if (has_ctrl or children) else 0, 0, 0, 0)
    out = rec(HWP_PARA_HEADER, level, header)
    if body:
        out += rec(HWP_PARA_TEXT, level + 1, body)
    return out + children


HWP_PARA_HEADER = 0x10 + 50
HWP_PARA_TEXT = 0x10 + 51
HWP_CTRL_HEADER = 0x10 + 55
HWP_LIST_HEADER = 0x10 + 56
HWP_TABLE = 0x10 + 61


def hwp_table_ctrl(level: int, cells: list[dict], row_cnt: int, col_cnt: int) -> bytes:
    """CTRL_HEADER(tbl) + TABLE + cell LIST_HEADERs with paragraphs. level = level of CTRL_HEADER."""
    ctrl = rec(HWP_CTRL_HEADER, level, b"tbl "[::-1] + struct.pack("<I", 0) + b"\x00" * 40)
    tprops = (struct.pack("<IHHH", 0, row_cnt, col_cnt, 0) + b"\x00" * 8 + b"\x00\x00" * row_cnt
              + struct.pack("<HH", 1, 0))
    out = ctrl + rec(HWP_TABLE, level + 1, tprops)
    for c in cells:
        lh = struct.pack("<HI", len(c.get("paras", [""])) or 1, 0)
        lh += struct.pack("<HHHHII", c["col"], c["row"], c.get("cs", 1), c.get("rs", 1), 5000, 1000)
        lh += b"\x00" * 8 + struct.pack("<H", 1)
        out += rec(HWP_LIST_HEADER, level + 1, lh)
        for t in c.get("paras", [""]):
            if isinstance(t, dict):  # nested table
                out += _para(level + 2, "", hwp_table_ctrl(level + 3, t["cells"], t["rows"], t["cols"]), True)
            else:
                out += _para(level + 2, t)
    return out


def hwp_section(paragraphs: list) -> bytes:
    """paragraphs: str, or ('table', cells, rows, cols). First paragraph carries section definition."""
    out = b""
    for i, para in enumerate(paragraphs):
        if isinstance(para, tuple) and para[0] == "table":
            out += _para(0, "", hwp_table_ctrl(1, para[1], para[2], para[3]), True)
        else:
            out += _para(0, para)
    return out


def build_ole(streams: dict[str, bytes], storages: list[str]) -> bytes:
    """Minimal OLE2 compound file writer (v3, 512-byte sectors; streams < 4096 go to the mini stream)."""
    SECTOR, MINI, CUTOFF = 512, 64, 4096
    FREE, END, FATSECT, DIFSECT = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD, 0xFFFFFFFC
    sectors: list[bytes] = []
    fat: list[int] = []

    def alloc_chain(data: bytes) -> int:
        if not data:
            return END
        chunks = [data[i:i + SECTOR].ljust(SECTOR, b"\x00") for i in range(0, len(data), SECTOR)]
        start = len(sectors)
        for k, ch in enumerate(chunks):
            sectors.append(ch)
            fat.append(start + k + 1 if k < len(chunks) - 1 else END)
        return start

    names = [("Root Entry", 5)] + [(s, 1) for s in storages]
    stream_names = list(streams.keys())
    names += [(s, 2) for s in stream_names]
    index = {n: i for i, (n, _) in enumerate(names)}

    # mini stream
    mini_data = bytearray()
    minifat: list[int] = []
    loc: dict[str, tuple[int, int]] = {}
    for s in stream_names:
        data = streams[s]
        if len(data) < CUTOFF:
            if not data:
                loc[s] = (END, 0)
                continue
            start = len(minifat)
            n = (len(data) + MINI - 1) // MINI
            for k in range(n):
                mini_data += data[k * MINI:(k + 1) * MINI].ljust(MINI, b"\x00")
                minifat.append(start + k + 1 if k < n - 1 else END)
            loc[s] = (start, len(data))
        else:
            loc[s] = (alloc_chain(data), len(data))
    mini_start = alloc_chain(bytes(mini_data)) if mini_data else END
    mini_size = len(mini_data)
    if minifat:
        mf = minifat + [FREE] * ((-len(minifat)) % (SECTOR // 4))
        minifat_start = alloc_chain(struct.pack(f"<{len(mf)}I", *mf))
        n_minifat = len(mf) // (SECTOR // 4)
    else:
        minifat_start, n_minifat = END, 0

    def chain_siblings(children: list[int]):
        links = {}
        children = sorted(children, key=lambda i: (len(names[i][0].split("/")[-1]), names[i][0].split("/")[-1].upper()))

        def build(lo, hi):
            if lo > hi:
                return FREE
            mid = (lo + hi) // 2
            node = children[mid]
            links[node] = (build(lo, mid - 1), build(mid + 1, hi))
            return node
        return build(0, len(children) - 1), links

    children_of = {0: [index[s] for s in storages]}
    for s in storages:
        children_of[index[s]] = []
    for s in stream_names:
        if "/" in s:
            children_of[index[s.split("/", 1)[0]]].append(index[s])
        else:
            children_of[0].append(index[s])
    child_root, links_all = {}, {}
    for parent, kids in children_of.items():
        r, links = chain_siblings(kids)
        child_root[parent] = r
        links_all.update(links)

    dir_bytes = b""
    for i, (n, t) in enumerate(names):
        short = n.split("/")[-1]
        nm = short.encode("utf-16-le") + b"\x00\x00"
        left, right = links_all.get(i, (FREE, FREE))
        if t == 2:
            start, size = loc[n]
        elif t == 5:
            start, size = mini_start, mini_size
        else:
            start, size = END, 0
        dir_bytes += (nm.ljust(64, b"\x00") + struct.pack("<HBB", len(nm), t, 1)
                      + struct.pack("<III", left, right, child_root.get(i, FREE)) + b"\x00" * 16 + b"\x00" * 4
                      + b"\x00" * 8 + b"\x00" * 8 + struct.pack("<IQ", start, size))
    dir_start = alloc_chain(dir_bytes)

    per = SECTOR // 4
    n_fat = 1
    while True:
        total = len(sectors) + n_fat
        need_fat = -(-total // per)
        need_difat = 0 if need_fat <= 109 else -(-(need_fat - 109) // (per - 1))
        if need_fat + need_difat <= n_fat:
            n_fat_final, n_difat = need_fat, need_difat
            break
        n_fat = need_fat + need_difat
    fat_ids = list(range(len(sectors), len(sectors) + n_fat_final))
    difat_ids = list(range(len(sectors) + n_fat_final, len(sectors) + n_fat_final + n_difat))
    full_fat = fat + [FATSECT] * n_fat_final + [DIFSECT] * n_difat
    full_fat += [FREE] * ((n_fat_final + n_difat) * per - len(full_fat))
    fat_bytes = struct.pack(f"<{len(full_fat)}I", *full_fat)
    for k in range(n_fat_final + n_difat):
        sectors.append(fat_bytes[k * SECTOR:(k + 1) * SECTOR])
    for k, did in enumerate(difat_ids):
        chunk = fat_ids[109 + k * (per - 1): 109 + (k + 1) * (per - 1)]
        chunk += [FREE] * ((per - 1) - len(chunk))
        nxt = difat_ids[k + 1] if k + 1 < len(difat_ids) else END
        sectors[did] = struct.pack(f"<{per - 1}I", *chunk) + struct.pack("<I", nxt)

    header = bytearray(512)
    header[0:8] = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
    struct.pack_into("<HHHHHH", header, 0x18, 0x3E, 3, 0xFFFE, 9, 6, 0)
    struct.pack_into("<I", header, 0x2C, n_fat_final)
    struct.pack_into("<I", header, 0x30, dir_start)
    struct.pack_into("<I", header, 0x38, CUTOFF)
    struct.pack_into("<I", header, 0x3C, minifat_start)
    struct.pack_into("<I", header, 0x40, n_minifat)
    struct.pack_into("<I", header, 0x44, difat_ids[0] if difat_ids else END)
    struct.pack_into("<I", header, 0x48, len(difat_ids))
    difat = (fat_ids + [FREE] * 109)[:109]
    struct.pack_into("<109I", header, 0x4C, *difat)
    return bytes(header) + b"".join(sectors)


def build_hwp5(sections: list[bytes], compress: bool = True, flags_extra: int = 0) -> bytes:
    flags = (1 if compress else 0) | flags_extra
    fh = b"HWP Document File".ljust(32, b"\x00") + struct.pack("<II", 0x05000300, flags) + b"\x00" * (256 - 40)
    docinfo = rec(0x10, 0, struct.pack("<H", len(sections)) + b"\x00" * 28)
    streams = {"FileHeader": fh,
               "DocInfo": zlib.compress(docinfo)[2:-4] if compress else docinfo}
    for i, s in enumerate(sections):
        streams[f"BodyText/Section{i}"] = zlib.compress(s)[2:-4] if compress else s
    return build_ole(streams, ["BodyText"])


def sample_procurement_hwp5(compress: bool = True, flags_extra: int = 0) -> bytes:
    cells = [
        {"row": 0, "col": 0, "rs": 2, "paras": ["구분"]},
        {"row": 0, "col": 1, "rs": 2, "paras": ["품목"]},
        {"row": 0, "col": 2, "rs": 2, "paras": ["수량"]},
        {"row": 0, "col": 3, "cs": 2, "paras": ["금액(원)"]},
        {"row": 0, "col": 5, "rs": 2, "paras": ["비고"]},
        {"row": 1, "col": 3, "paras": ["단가"]},
        {"row": 1, "col": 4, "paras": ["합계"]},
        {"row": 2, "col": 0, "rs": 2, "paras": ["사무용품"]},
        {"row": 2, "col": 1, "paras": ["A4 복사용지", "(80g)"]},
        {"row": 2, "col": 2, "paras": ["120박스"]},
        {"row": 2, "col": 3, "paras": ["25,000"]},
        {"row": 2, "col": 4, "paras": ["3,000,000"]},
        {"row": 2, "col": 5, "paras": [""]},
        {"row": 3, "col": 1, "paras": ["토너 카트리지"]},
        {"row": 3, "col": 2, "paras": ["15개"]},
        {"row": 3, "col": 3, "paras": ["110,000"]},
        {"row": 3, "col": 4, "paras": ["1,650,000"]},
        {"row": 3, "col": 5, "paras": ["재생품"]},
        {"row": 4, "col": 0, "paras": ["전산장비"]},
        {"row": 4, "col": 1, "paras": ["노트북", "(15인치)"]},
        {"row": 4, "col": 2, "paras": ["10대"]},
        {"row": 4, "col": 3, "paras": ["1,250,000"]},
        {"row": 4, "col": 4, "paras": ["12,500,000"]},
        {"row": 4, "col": 5, "paras": ["2026.12.31 납품"]},
        {"row": 5, "col": 0, "cs": 4, "paras": ["합계"]},
        {"row": 5, "col": 4, "paras": ["₩17,150,000"]},
        {"row": 5, "col": 5, "paras": ["부가세 별도"]},
    ]
    sec = hwp_section(["물품 구매 요구서", "아래와 같이 물품 구매를 요청합니다.",
                       ("table", cells, 6, 6), "※ 납품 기한은 계약일로부터 30일 이내."])
    return build_hwp5([sec], compress=compress, flags_extra=flags_extra)


def sample_multisection_hwp5() -> bytes:
    s0 = hwp_section(["제1장 총칙", ("table", [
        {"row": 0, "col": 0, "paras": ["항목"]}, {"row": 0, "col": 1, "paras": ["값"]},
        {"row": 1, "col": 0, "paras": ["계약금액"]}, {"row": 1, "col": 1, "paras": ["1억 2,500만원"]},
        {"row": 2, "col": 0, "paras": ["낙찰률"]}, {"row": 2, "col": 1, "paras": ["87.5%"]}], 3, 2)])
    inner = {"cells": [{"row": 0, "col": 0, "paras": ["세부"]}, {"row": 0, "col": 1, "paras": ["값"]},]
    }
    return build_hwp5([s0, hwp_section(["제2장", "탭\t구분 텍스트"])])

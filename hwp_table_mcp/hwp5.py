"""Legacy HWP 5.x (OLE2 compound binary) parser."""
from __future__ import annotations

import io
import re
import struct
import zlib

import olefile

from .grid import Cell, build_grid

HWPTAG_BEGIN = 0x10
HWPTAG_DOCUMENT_PROPERTIES = HWPTAG_BEGIN
HWPTAG_PARA_HEADER = HWPTAG_BEGIN + 50
HWPTAG_PARA_TEXT = HWPTAG_BEGIN + 51
HWPTAG_CTRL_HEADER = HWPTAG_BEGIN + 55
HWPTAG_LIST_HEADER = HWPTAG_BEGIN + 56
HWPTAG_TABLE = HWPTAG_BEGIN + 61

TBL_ID = struct.unpack("<I", b"tbl "[::-1])[0]  # MAKE_4CHID('t','b','l',' ')

CHAR_CTRL = {0, 10, 13, 24, 25, 26, 27, 28, 29, 30, 31}
INLINE_CTRL = {4, 5, 6, 7, 8, 9, 19, 20}


class Hwp5Error(ValueError):
    pass


class Hwp5Unsupported(Hwp5Error):
    pass


def _decompress(data: bytes) -> bytes:
    try:
        return zlib.decompress(data, -15)
    except zlib.error:
        try:
            return zlib.decompress(data)
        except zlib.error as e:
            raise Hwp5Error(f"cannot decompress stream: {e}") from e


def read_records(buf: bytes):
    recs = []
    pos = 0
    n = len(buf)
    while pos + 4 <= n:
        h = struct.unpack_from("<I", buf, pos)[0]
        pos += 4
        tag = h & 0x3FF
        level = (h >> 10) & 0x3FF
        size = (h >> 20) & 0xFFF
        if size == 0xFFF:
            if pos + 4 > n:
                break
            size = struct.unpack_from("<I", buf, pos)[0]
            pos += 4
        data = buf[pos:pos + size]
        pos += size
        recs.append((tag, level, data))
    return recs


def decode_para_text(data: bytes) -> str:
    out = []
    units = len(data) // 2
    i = 0
    while i < units:
        c = struct.unpack_from("<H", data, 2 * i)[0]
        if c >= 32:
            # surrogate pairs
            if 0xD800 <= c <= 0xDBFF and i + 1 < units:
                c2 = struct.unpack_from("<H", data, 2 * (i + 1))[0]
                out.append(chr(0x10000 + ((c - 0xD800) << 10) + (c2 - 0xDC00)))
                i += 2
                continue
            out.append(chr(c))
            i += 1
        elif c in CHAR_CTRL:
            if c == 10:
                out.append("\n")
            elif c in (30, 31):
                out.append(" ")
            elif c == 24:
                out.append("-")
            i += 1
        elif c in INLINE_CTRL:
            if c == 9:
                out.append("\t")
            i += 8
        else:  # extended control (8 WCHAR)
            i += 8
    return "".join(out)


def _summary_info(ole) -> dict:
    meta = {}
    try:
        props = ole.getproperties("\x05HwpSummaryInformation")
        names = {2: "title", 3: "subject", 4: "author", 5: "keywords", 6: "comments",
                 8: "last_saved_by", 9: "revision", 11: "last_printed", 12: "created",
                 13: "modified", 14: "page_count"}
        for pid, name in names.items():
            if pid in props and props[pid] not in (None, ""):
                v = props[pid]
                meta[name] = v.isoformat() if hasattr(v, "isoformat") else v
    except Exception:
        pass
    return meta


class _SectionWalker:
    def __init__(self):
        self.tables: list[dict] = []
        self.blocks: list[dict] = []
        self.warnings: list[str] = []

    def walk_list(self, recs, start, end, section_index, blocks, depth, collect_text: list | None):
        """Walk records [start,end) that form a paragraph list. If blocks is not None,
        emit body blocks; otherwise collect paragraph texts into collect_text."""
        i = start
        while i < end:
            tag, level, data = recs[i]
            if tag == HWPTAG_PARA_HEADER:
                # paragraph spans until next PARA_HEADER at same or lower level
                j = i + 1
                while j < end:
                    t2, l2, _ = recs[j]
                    if t2 == HWPTAG_PARA_HEADER and l2 <= level:
                        break
                    j += 1
                self._paragraph(recs, i, j, level, section_index, blocks, depth, collect_text)
                i = j
            else:
                i += 1

    def _paragraph(self, recs, i, j, level, section_index, blocks, depth, collect_text):
        text = ""
        segments = [""]
        nested_in_para: list[int] = []
        k = i + 1
        while k < j:
            tag, lv, data = recs[k]
            if lv != level + 1:
                k += 1
                continue
            if tag == HWPTAG_PARA_TEXT:
                segments[-1] += decode_para_text(data)
                k += 1
            elif tag == HWPTAG_CTRL_HEADER:
                ctrl_id = struct.unpack_from("<I", data, 0)[0] if len(data) >= 4 else 0
                # control subtree ends at next record with level <= lv
                m = k + 1
                while m < j and recs[m][1] > lv:
                    m += 1
                if ctrl_id == TBL_ID or self._subtree_has_table(recs, k + 1, m):
                    idx = self._table(recs, k, m, section_index, depth)
                    if idx is not None:
                        nested_in_para.append(idx)
                        if blocks is not None:
                            if segments[-1].strip():
                                blocks.append({"type": "paragraph", "text": segments[-1].strip(),
                                               "section": section_index})
                            blocks.append({"type": "table", "table_index": idx, "section": section_index})
                            segments = [""]
                        else:
                            segments[-1] += "\n" + "\n".join("\t".join(r) for r in self.tables[idx]["raw_grid"]) + "\n"
                k = m
            else:
                k += 1
        if blocks is not None:
            for s in segments:
                if s.strip() or not nested_in_para:
                    blocks.append({"type": "paragraph", "text": s.strip(), "section": section_index})
        if collect_text is not None:
            for s in segments:
                collect_text.extend(s.split("\n"))
        return nested_in_para

    @staticmethod
    def _subtree_has_table(recs, a, b):
        return any(recs[x][0] == HWPTAG_TABLE for x in range(a, b))

    def _table(self, recs, k, m, section_index, depth):
        tbl_rec = None
        for x in range(k + 1, m):
            if recs[x][0] == HWPTAG_TABLE:
                tbl_rec = x
                break
        row_count = col_count = None
        if tbl_rec is not None:
            d = recs[tbl_rec][2]
            if len(d) >= 8:
                _attr, row_count, col_count = struct.unpack_from("<IHH", d, 0)
        idx = len(self.tables)
        self.tables.append({})
        cells: list[Cell] = []
        # cells: LIST_HEADER records directly under the table control
        ctrl_level = recs[k][1]
        x = k + 1
        while x < m:
            tag, lv, data = recs[x]
            if tag == HWPTAG_LIST_HEADER and lv <= ctrl_level + 1 and len(data) >= 32:
                y = x + 1
                while y < m:
                    t2, l2, d2 = recs[y]
                    if t2 == HWPTAG_LIST_HEADER and l2 <= lv and len(d2) >= 32:
                        break
                    if l2 <= ctrl_level:
                        break
                    y += 1
                col, row, cs, rs = struct.unpack_from("<HHHH", data, 6)
                paras: list[str] = []
                before = len(self.tables)
                self.walk_list(recs, x + 1, y, section_index, None, depth + 1, paras)
                nested = list(range(before, len(self.tables)))
                # nested tables were appended after idx; they are > idx
                text = "\n".join(p for p in paras).strip("\n")
                cells.append(Cell(row=row, col=col, row_span=max(1, rs), col_span=max(1, cs),
                                  text=text, paragraphs=paras, nested_tables=nested))
                x = y
            else:
                x += 1
        grid, owners, rows, cols, warns = build_grid(cells, row_count or None, col_count or None)
        self.tables[idx] = {
            "index": idx, "caption": "", "section": section_index,
            "row_count": rows, "col_count": cols,
            "declared_row_count": row_count, "declared_col_count": col_count,
            "depth": depth, "cells": cells, "raw_grid": grid, "_owners": owners,
            "warnings": warns, "repeat_header": False,
        }
        return idx


def parse_hwp5(data: bytes) -> dict:
    try:
        ole = olefile.OleFileIO(io.BytesIO(data))
    except Exception as e:
        raise Hwp5Error(f"not a valid HWP 5.x (OLE compound) file: {e}") from e
    try:
        if not ole.exists("FileHeader"):
            raise Hwp5Error("missing FileHeader stream; not an HWP 5.x document")
        fh = ole.openstream("FileHeader").read()
        if not fh.startswith(b"HWP Document File"):
            raise Hwp5Error("bad HWP signature")
        version = struct.unpack_from("<I", fh, 32)[0] if len(fh) >= 36 else 0
        flags = struct.unpack_from("<I", fh, 36)[0] if len(fh) >= 40 else 0
        compressed = bool(flags & 0x01)
        ver = f"{(version >> 24) & 0xFF}.{(version >> 16) & 0xFF}.{(version >> 8) & 0xFF}.{version & 0xFF}"
        if flags & 0x02:
            raise Hwp5Unsupported("password-encrypted HWP documents are not supported; "
                                  "save the file without a password or export it as HWPX")
        if flags & 0x04:
            raise Hwp5Unsupported("distribution (배포용) HWP documents are encrypted and not supported; "
                                  "export the document as HWPX or an unprotected HWP")
        if flags & (0x10 | 0x100 | 0x400):
            raise Hwp5Unsupported("DRM-protected HWP documents are not supported")
        sections = []
        for entry in ole.listdir():
            if len(entry) == 2 and entry[0] == "BodyText" and re.fullmatch(r"Section\d+", entry[1]):
                sections.append(entry[1])
        view = "BodyText"
        if not sections and ole.exists("ViewText"):
            raise Hwp5Unsupported("only ViewText streams found (distribution document); not supported")
        if not sections:
            raise Hwp5Error("no BodyText/Section streams found")
        sections.sort(key=lambda s: int(s[7:]))
        meta = _summary_info(ole)
        meta.update({"version": ver, "compressed": compressed, "section_count": len(sections),
                     "sections": [f"{view}/{s}" for s in sections]})
        w = _SectionWalker()
        for si, s in enumerate(sections):
            raw = ole.openstream([view, s]).read()
            if compressed:
                raw = _decompress(raw)
            recs = read_records(raw)
            w.walk_list(recs, 0, len(recs), si, w.blocks, 0, None)
        return {"format": "hwp5", "metadata": meta, "blocks": w.blocks, "tables": w.tables,
                "warnings": w.warnings}
    finally:
        ole.close()

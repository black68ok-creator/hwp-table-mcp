"""HWPX (KS X 6101, OWPML XML in ZIP) parser."""
from __future__ import annotations

import io
import re
import zipfile

from lxml import etree

from .grid import Cell, build_grid

MAX_UNCOMPRESSED = 300 * 1024 * 1024
MAX_ENTRIES = 5000


class HwpxError(ValueError):
    pass


def _local(tag) -> str:
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def _parser():
    return etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False, recover=False)


def _parse_xml(data: bytes):
    return etree.fromstring(data, parser=_parser())


def _children(el, name):
    return [c for c in el if _local(c.tag) == name]


def _first_child(el, name):
    for c in el:
        if _local(c.tag) == name:
            return c
    return None


def _int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


class _HwpxReader:
    def __init__(self, zf: zipfile.ZipFile):
        self.zf = zf
        self.tables: list[dict] = []
        self.blocks: list[dict] = []
        self.warnings: list[str] = []

    # ---------- text ----------
    def t_text(self, t) -> str:
        out = [t.text or ""]
        for ch in t:
            name = _local(ch.tag)
            if name == "tab":
                out.append("\t")
            elif name in ("lineBreak",):
                out.append("\n")
            elif name in ("nbSpace", "fwSpace"):
                out.append(" ")
            elif name == "hyphen":
                out.append("-")
            elif isinstance(ch.tag, str) and (len(ch) or ch.text):
                out.append("".join(x for x in ch.itertext() if isinstance(x, str)))
            if ch.tail:
                out.append(ch.tail)
        return "".join(out)

    def paragraph(self, p, blocks: list | None, container_tables: list[int], depth: int) -> list[str]:
        """Return text segments of paragraph p. Nested tables split segments and are
        appended to blocks (if given) in reading order."""
        segments = [""]
        for run in p:
            if _local(run.tag) != "run":
                continue
            for ch in run:
                name = _local(ch.tag)
                if name == "t":
                    segments[-1] += self.t_text(ch)
                elif name == "tbl":
                    idx = self.table(ch, depth)
                    container_tables.append(idx)
                    if blocks is not None:
                        if segments[-1].strip():
                            blocks.append({"type": "paragraph", "text": segments[-1].strip()})
                        blocks.append({"type": "table", "table_index": idx})
                        segments = [""]
                    else:
                        segments[-1] += "\n" + self.table_text(idx) + "\n"
                elif name == "ctrl":
                    # header/footer/footnote controls etc. -> include their text inline? skip headers/footers
                    pass
                elif name in ("tab",):
                    segments[-1] += "\t"
                elif name == "lineBreak":
                    segments[-1] += "\n"
        return segments

    def table_text(self, idx: int) -> str:
        return "\n".join("\t".join(r) for r in self.tables[idx]["raw_grid"])

    # ---------- tables ----------
    def table(self, tbl, depth: int) -> int:
        idx = len(self.tables)
        self.tables.append({})  # reserve index (document order of table start)
        row_count = _int(tbl.get("rowCnt"), 0) or None
        col_count = _int(tbl.get("colCnt"), 0) or None
        cells: list[Cell] = []
        caption = ""
        cap = _first_child(tbl, "caption")
        if cap is not None:
            caption = " ".join(x.strip() for x in self._sublist_paragraphs(cap, depth) if x.strip())
        auto_row = 0
        for tr in _children(tbl, "tr"):
            auto_col = 0
            for tc in _children(tr, "tc"):
                addr = _first_child(tc, "cellAddr")
                span = _first_child(tc, "cellSpan")
                if addr is not None:
                    r = _int(addr.get("rowAddr"), auto_row)
                    c = _int(addr.get("colAddr"), auto_col)
                else:
                    r, c = auto_row, auto_col
                cs = max(1, _int(span.get("colSpan"), 1)) if span is not None else 1
                rs = max(1, _int(span.get("rowSpan"), 1)) if span is not None else 1
                sub = _first_child(tc, "subList")
                paras: list[str] = []
                nested: list[int] = []
                if sub is not None:
                    paras, nested = self._sublist(sub, depth)
                text = "\n".join(paras).strip("\n")
                hdr = tc.get("header")
                cell = Cell(row=r, col=c, row_span=rs, col_span=cs, text=text, paragraphs=paras,
                            nested_tables=nested,
                            is_header=(hdr in ("1", "true")) if hdr is not None else None)
                cells.append(cell)
                auto_col = c + cs
            auto_row += 1
        grid, owners, rows, cols, warns = build_grid(cells, row_count, col_count)
        self.tables[idx] = {
            "index": idx,
            "caption": caption,
            "row_count": rows,
            "col_count": cols,
            "declared_row_count": row_count,
            "declared_col_count": col_count,
            "depth": depth,
            "cells": cells,
            "raw_grid": grid,
            "_owners": owners,
            "warnings": warns,
            "repeat_header": tbl.get("repeatHeader") in ("1", "true"),
        }
        return idx

    def _sublist(self, sub, depth) -> tuple[list[str], list[int]]:
        paras: list[str] = []
        nested: list[int] = []
        for p in sub:
            if _local(p.tag) == "p":
                segs = self.paragraph(p, None, nested, depth + 1)
                paras.extend(s for s in segs)
            elif _local(p.tag) == "tbl":
                nested.append(self.table(p, depth + 1))
        # split paragraphs on newlines introduced by nested table text
        flat: list[str] = []
        for para in paras:
            flat.extend(para.split("\n"))
        return flat, nested

    def _sublist_paragraphs(self, el, depth) -> list[str]:
        out = []
        for sub in el.iter():
            if _local(sub.tag) == "p":
                nested: list[int] = []
                out.extend(self.paragraph(sub, None, nested, depth))
        return out

    def section(self, root, section_index: int):
        start = len(self.blocks)
        for p in root:
            if _local(p.tag) != "p":
                continue
            nested: list[int] = []
            segs = self.paragraph(p, self.blocks, nested, 0)
            for s in segs:
                if s.strip() or not nested:
                    self.blocks.append({"type": "paragraph", "text": s.strip()})
        for b in self.blocks[start:]:
            b["section"] = section_index


def _section_order(zf: zipfile.ZipFile, names: set[str]) -> list[str]:
    """Use content.hpf spine order when available, else numeric sort of sectionN.xml."""
    secs = [n for n in names if re.fullmatch(r"Contents/section\d+\.xml", n)]
    numeric = sorted(secs, key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[-1]).group(1)))
    if "Contents/content.hpf" in names:
        try:
            root = _parse_xml(zf.read("Contents/content.hpf"))
            manifest = {}
            spine = []
            for el in root.iter():
                ln = _local(el.tag)
                if ln == "item":
                    manifest[el.get("id")] = el.get("href")
                elif ln == "itemref":
                    spine.append(el.get("idref"))
            ordered = []
            for sid in spine:
                href = manifest.get(sid)
                if not href:
                    continue
                full = href if href.startswith("Contents/") else "Contents/" + href.lstrip("/")
                if full in secs and full not in ordered:
                    ordered.append(full)
            if ordered:
                ordered += [s for s in numeric if s not in ordered]
                return ordered
        except etree.XMLSyntaxError:
            pass
    return numeric


def _metadata(zf: zipfile.ZipFile, names: set[str]) -> dict:
    meta: dict = {}
    if "Contents/content.hpf" in names:
        try:
            root = _parse_xml(zf.read("Contents/content.hpf"))
            for el in root.iter():
                ln = _local(el.tag)
                if ln in ("title", "creator", "subject", "description", "language", "publisher",
                          "date", "keyword", "generator") and el.text and el.text.strip():
                    key = {"creator": "author"}.get(ln, ln)
                    if key == "date":
                        key = (el.get("type") or el.get("{http://www.idpf.org/2007/opf}type") or "date")
                    meta.setdefault(key, el.text.strip())
                elif ln == "meta" and el.get("name") and (el.text or el.get("content")):
                    meta.setdefault(el.get("name"), (el.text or el.get("content")).strip())
        except etree.XMLSyntaxError:
            pass
    if "version.xml" in names:
        try:
            root = _parse_xml(zf.read("version.xml"))
            for k in ("xmlVersion", "application", "appVersion", "tagetApplication"):
                if root.get(k):
                    meta[k] = root.get(k)
        except etree.XMLSyntaxError:
            pass
    return meta


def parse_hwpx(data: bytes) -> dict:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise HwpxError(f"not a valid HWPX (ZIP) file: {e}") from e
    infos = zf.infolist()
    if len(infos) > MAX_ENTRIES:
        raise HwpxError("HWPX archive has too many entries")
    if sum(i.file_size for i in infos) > MAX_UNCOMPRESSED:
        raise HwpxError("HWPX archive too large when decompressed")
    if any(i.flag_bits & 0x1 for i in infos):
        raise HwpxError("encrypted/password-protected HWPX is not supported")
    # ODF-style encryption manifest used by some protected HWPX writers
    if "META-INF/manifest.xml" in zf.namelist() and b"encryption-data" in zf.read("META-INF/manifest.xml"):
        raise HwpxError("encrypted/password-protected HWPX is not supported")
    names = set(zf.namelist())
    sections = _section_order(zf, names)
    if not sections:
        raise HwpxError("no Contents/section*.xml found; not an HWPX document")
    reader = _HwpxReader(zf)
    for si, name in enumerate(sections):
        try:
            root = _parse_xml(zf.read(name))
        except etree.XMLSyntaxError as e:
            raise HwpxError(f"malformed XML in {name}: {e}") from e
        reader.section(root, si)
    meta = _metadata(zf, names)
    meta["section_count"] = len(sections)
    meta["sections"] = sections
    return {"format": "hwpx", "metadata": meta, "blocks": reader.blocks,
            "tables": reader.tables, "warnings": reader.warnings}

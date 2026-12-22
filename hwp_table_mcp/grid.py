"""Merged-cell grid reconstruction shared by the HWPX and HWP5 parsers."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Cell:
    row: int
    col: int
    row_span: int = 1
    col_span: int = 1
    text: str = ""
    paragraphs: list[str] = field(default_factory=list)
    nested_tables: list[int] = field(default_factory=list)  # indices of nested tables (document-wide)
    is_header: bool | None = None

    def to_dict(self) -> dict:
        d = {
            "row": self.row, "col": self.col,
            "row_span": self.row_span, "col_span": self.col_span,
            "text": self.text,
        }
        d["paragraphs"] = self.paragraphs
        if self.nested_tables:
            d["nested_tables"] = self.nested_tables
        if self.is_header is not None:
            d["is_header"] = self.is_header
        return d


def build_grid(cells: list[Cell], row_count: int | None = None, col_count: int | None = None):
    """Resolve cells (with spans) into a dense 2D grid.

    Returns (grid, owners, rows, cols, warnings) where grid[r][c] is the text of the
    cell covering that position (merged values are repeated across the span) and
    owners[r][c] is the index into ``cells`` of the covering cell (or None).
    """
    warnings: list[str] = []
    max_r = max((c.row + c.row_span for c in cells), default=0)
    max_c = max((c.col + c.col_span for c in cells), default=0)
    rows = max(row_count or 0, max_r)
    cols = max(col_count or 0, max_c)
    grid: list[list[str]] = [["" for _ in range(cols)] for _ in range(rows)]
    owners: list[list[int | None]] = [[None for _ in range(cols)] for _ in range(rows)]
    for idx, cell in enumerate(cells):
        for r in range(cell.row, min(cell.row + cell.row_span, rows)):
            for c in range(cell.col, min(cell.col + cell.col_span, cols)):
                if r < 0 or c < 0:
                    continue
                if owners[r][c] is not None and owners[r][c] != idx:
                    warnings.append(f"overlapping cells at ({r},{c})")
                    continue
                owners[r][c] = idx
                grid[r][c] = cell.text
    return grid, owners, rows, cols, warnings

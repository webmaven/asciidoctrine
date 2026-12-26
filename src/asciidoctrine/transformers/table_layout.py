"""
Pure table grid layout and column-count inference helpers.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ..columns import parse_cols
from ..nodes import TableCell, TableRow

__all__ = ["build_table_rows", "infer_table_column_count"]


def infer_table_column_count(cols_val: Any) -> int:
    """
    Infer the number of columns from a table `cols` attribute value.

    Delegates to `columns.parse_cols` for DSL parsing.

    *Parameters:*

    `cols_val`:: Raw `cols` attribute value (`str`, `Node`, or list of `Node`s).

    *Returns:*

    Positive integer column count, or `0` if `cols_val` is empty or invalid.
    """
    if isinstance(cols_val, list):
        cols_str = "".join(n.value for n in cols_val if hasattr(n, "value"))
    elif hasattr(cols_val, "value"):
        cols_str = str(cols_val.value)
    else:
        cols_str = str(cols_val)

    cols_str = cols_str.strip()
    if not cols_str:
        return 0
    if cols_str.isdigit():
        return int(cols_str)
    specs = parse_cols(cols_str)
    return len(specs)


def build_table_rows(cells: Sequence[TableCell], num_cols: int) -> list[TableRow]:
    """
    Arrange flat `TableCell` nodes into a 2D grid of `TableRow` nodes honoring spans.

    *Parameters:*

    `cells`:: Flat sequence of `TableCell` nodes (with multipliers already expanded).
    `num_cols`:: Target column count for the table grid.

    *Returns:*

    List of `TableRow` instances populated with cells in row-major order.
    """
    if num_cols <= 0 or not cells:
        return []

    grid: list[list[Any]] = []
    cell_idx = 0
    while cell_idx < len(cells):
        r = 0
        c = 0
        found = False
        while not found:
            if r >= len(grid):
                grid.append([None] * num_cols)
            for col in range(num_cols):
                if grid[r][col] is None:
                    c = col
                    found = True
                    break
            if not found:
                r += 1

        cell = cells[cell_idx]
        cell_idx += 1

        colspan = getattr(cell, "colspan", 1) or 1
        rowspan = getattr(cell, "rowspan", 1) or 1

        for dr in range(rowspan):
            for dc in range(colspan):
                nr = r + dr
                nc = c + dc
                if nc < num_cols:
                    while nr >= len(grid):
                        grid.append([None] * num_cols)
                    if dr == 0 and dc == 0:
                        grid[nr][nc] = cell
                    else:
                        grid[nr][nc] = "spanned"

    rows: list[TableRow] = []
    for row_slots in grid:
        row_cells: list[TableCell] = [
            cell for cell in row_slots if isinstance(cell, TableCell)
        ]
        if row_cells:
            rows.append(TableRow(cells=row_cells))
    return rows

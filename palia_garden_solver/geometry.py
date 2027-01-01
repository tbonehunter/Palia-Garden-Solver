# geometry.py - Garden shape and tile neighbourhoods
"""
Plots are 3x3 squares on a 3-tile grid. A Garden lists its plot positions;
the player draws the shape, or compact_shape() gives the tightest one for a
plot count.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from errors import InputError

MAX_PLOTS = 9  # the most the game allows


def check_plot_count(n):
    if not 1 <= n <= MAX_PLOTS:
        raise InputError(f"A garden has from 1 to {MAX_PLOTS} plots, not {n}.")


@dataclass
class Garden:
    """The garden's plots as (plot row, plot col) inside its bounding box."""
    rows: int                 # plot rows in the bounding box
    cols: int                 # plot cols in the bounding box
    candidates: list          # [(pr, pc)] the placed plots
    n_plots: int              # how many plots

    @property
    def tiles(self):
        return [(r, c) for r in range(self.rows * 3) for c in range(self.cols * 3)]

    def plot_of(self, tile):
        return tile[0] // 3, tile[1] // 3


def neighbours(tile, n_rows, n_cols):
    r, c = tile
    for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        if 0 <= r + dr < n_rows and 0 <= c + dc < n_cols:
            yield r + dr, c + dc


def border(cells, n_rows, n_cols):
    inside = set(cells)
    return sorted({n for t in cells for n in neighbours(t, n_rows, n_cols) if n not in inside})


def garden_from_shape(shape):
    """'###/#.#/###' -> Garden. '#' = plot, '.' = empty."""
    lines = [ln.strip() for ln in shape.replace("\\n", "/").split("/") if ln.strip()]
    if any(ch not in "#." for ln in lines for ch in ln):
        raise InputError("Use only '#' (plot), '.' (empty) and '/' (next row).")
    cols = max(len(ln) for ln in lines)
    cand = [(r, c) for r, ln in enumerate(lines) for c, ch in enumerate(ln) if ch == "#"]
    if not cand:
        raise InputError("The layout has no plots ('#').")
    check_plot_count(len(cand))
    return Garden(len(lines), cols, cand, len(cand))


def compact_shape(n):
    """The most compact shape for n plots, as a plot map: as near square as
    possible, filled row by row (9 -> ###/###/###, 7 -> ###/###/#..).
    Border tiles give no buffs, so the fewest of them is almost always best."""
    check_plot_count(n)
    cols = math.isqrt(n - 1) + 1          # ceil(sqrt(n)): wider rather than taller
    rows = -(-n // cols)                  # ceil(n / cols)
    cells = ["#" if i < n else "." for i in range(rows * cols)]
    return "/".join("".join(cells[r * cols:(r + 1) * cols]) for r in range(rows))

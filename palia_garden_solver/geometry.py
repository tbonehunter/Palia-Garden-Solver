# geometry.py - Garden shape and tile neighbourhoods
"""
Plots are 3x3 squares on a 3-tile grid. A Garden lists the plot positions
that may hold soil; fixed gardens use them all, free ones let the solver
choose which positions to fill.
"""
from __future__ import annotations

from dataclasses import dataclass

from errors import InputError

MAX_PLOTS = 9  # the most the game allows


def check_plot_count(n):
    if not 1 <= n <= MAX_PLOTS:
        raise InputError(f"A garden has from 1 to {MAX_PLOTS} plots, not {n}.")


@dataclass
class Garden:
    """Candidate plot positions (plot row, plot col) and which are fixed on."""
    rows: int                 # plot rows in the candidate area
    cols: int                 # plot cols in the candidate area
    candidates: list          # [(pr, pc)] positions a plot may occupy
    fixed: bool               # True: every candidate is a placed plot
    n_plots: int              # plots to place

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
    return Garden(len(lines), cols, cand, True, len(cand))


def garden_for_plot_count(n, span=None):
    """Free arrangement of n plots inside a span x span area of plot spots."""
    check_plot_count(n)
    span = span or min(n, 5)
    cand = [(r, c) for r in range(span) for c in range(span)]
    return Garden(span, span, cand, False, n)

# analysis.py - Check a finished layout against the buff rules
"""Independent of the solver, so it can verify the solver's own results as
well as layouts pasted in from the planner."""
from __future__ import annotations

from crops import CROPS, FERT_BUFF, NEED
from geometry import border, neighbours


def receives(layout, tile, buff, dims):
    """Does the single-tile crop at `tile` receive `buff`?"""
    own = layout.grid[tile]
    for n in neighbours(tile, *dims):
        k = layout.grid.get(n)
        if k and k != own and CROPS[k].buff == buff:
            return True
    return False


def big_givers(layout, cells, buff, dims):
    """Givers of `buff` along a tree or bush's edge, as the Garden Planner
    counts them: each edge tile holding a crop with that buff, single or part
    of another tree or bush, but not one of the same kind."""
    own = layout.grid[cells[0]]
    return sum(1 for n in border(cells, *dims)
               if n in layout.grid and layout.grid[n] != own
               and CROPS[layout.grid[n]].buff == buff)


def fertiliser_tiles(layout, letter, dims):
    """Where fertiliser `letter` must go for every crop to have its buff:
    each single-tile crop that doesn't receive the buff from a neighbour,
    and the first tile of each tree or bush short of givers. Speedy Gro
    matches no crop buff, so it goes on every crop."""
    buff = FERT_BUFF[letter]
    big_cells = {t for _, cells in layout.big for t in cells}
    tiles = [t for t in sorted(layout.grid) if t not in big_cells
             and (buff is None or not receives(layout, t, buff, dims))]
    tiles += [cells[0] for k, cells in layout.big
              if buff is None or big_givers(layout, cells, buff, dims) < NEED[CROPS[k].size]]
    return sorted(tiles)


def analyse(layout, buffs, dims):
    """Per buff: tiles receiving it, total tiles, and a list of gaps."""
    big_cells = {t for _, cells in layout.big for t in cells}
    singles = [t for t in layout.grid if t not in big_cells]
    total = len(layout.grid)
    report = {}
    for b in buffs:
        got, gaps = 0, []
        for t in singles:
            if receives(layout, t, b, dims):
                got += 1
            else:
                gaps.append(f"row {t[0] + 1} col {t[1] + 1} {CROPS[layout.grid[t]].name}")
        for k, cells in layout.big:
            g = big_givers(layout, cells, b, dims)
            if g >= NEED[CROPS[k].size]:
                got += len(cells)
            else:
                r, c = cells[0]
                gaps.append(f"{CROPS[k].name} at row {r + 1} col {c + 1} "
                            f"({g}/{NEED[CROPS[k].size]} givers)")
        report[b] = (got, total, gaps)
    touching = sorted({(min(t, n), max(t, n)) for t in singles
                       for n in neighbours(t, *dims)
                       if n in layout.grid and n not in big_cells
                       and layout.grid[n] == layout.grid[t]})
    return report, touching

# planner_code.py - Read and write Palia Garden Planner v0.5 codes
"""
Code format, as confirmed against real planner codes:
  0.5_D-<width>x<height>_CR-<plot>-<plot>-..._<settings>
  plot     = <x>x<y> then 9 tile tokens, row by row
  token    = crop code, optional ".F" fertiliser, optional repeat count
             (count comes last: "P4" = four potatoes, "T.H2" = two tomatoes
             with Harvest Boost)
  N        = another tile of the big crop that started earlier; a tree or
             bush's fertiliser goes on its own token only ("A.YN8")
  settings = e.g. "L25Fr0.Hn"; L<number> is the Gardening skill level
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from crops import CODE_TO_KEY, CROPS, PLANNER_PART
from errors import InputError
from geometry import Garden, check_plot_count

# Tiles each way: room for 9 plots in a line with one empty tile between each.
MAX_SIDE = 35


@dataclass
class Layout:
    grid: dict        # (r, c) -> crop key, for every tile that exists
    big: list         # [(key, [cells])]
    suffix: str = ""  # planner settings tail, e.g. "_L25Fr0.Hn"
    ferts: dict = field(default_factory=dict)  # (r, c) -> fertiliser letter;
                      # a tree or bush's fertiliser is on its first (top-left) tile


def decode(code):
    """Planner v0.5 code -> (Garden, Layout)."""
    m = re.match(r"0\.5_D-(\d+)x(\d+)_CR-(.*?)(_.*)?$", code.strip())
    if not m:
        raise InputError("Not a planner v0.5 code (it should start with 0.5_D-).")
    body, suffix = m[3], m[4] or ""
    grid, ferts = {}, {}
    plots = body.split("-")
    check_plot_count(len(plots))
    for plot in plots:
        pm = re.match(r"(\d+)x(\d+)(.*)", plot)
        if not pm:
            raise InputError("The planner code looks cut off or damaged. Copy it again.")
        # Length is checked first, as int() itself fails on thousands of digits.
        if any(len(v) > 2 or int(v) > MAX_SIDE - 3 for v in (pm[1], pm[2])):
            raise InputError("The planner code places a plot outside the "
                             f"{MAX_SIDE}x{MAX_SIDE} tile garden area.")
        px, py, rest = int(pm[1]), int(pm[2]), pm[3]
        tiles, tile_ferts = [], []
        # token = crop code, optional ".F" fertiliser, optional repeat count
        for key, fert, count in re.findall(r"([A-Z][a-z]?)(?:\.([A-Z]))?(\d*)", rest):
            # Checked before building the lists, so a huge count can't use up memory.
            if len(count) > 1 or len(tiles) + int(count or 1) > 9:
                raise InputError(f"Plot {px}x{py} has more than 9 tiles.")
            n = int(count) if count else 1
            if key == PLANNER_PART:
                tiles += [PLANNER_PART] * n
                tile_ferts += [""] * n
                continue
            if key not in CODE_TO_KEY:
                raise InputError(f"Unknown crop code '{key}' in the planner code.")
            tiles += [CODE_TO_KEY[key]] * n
            tile_ferts += [fert] * n
        if len(tiles) != 9:
            raise InputError(f"Plot {px}x{py} has {len(tiles)} tiles, expected 9.")
        for i, k in enumerate(tiles):
            grid[(py + i // 3, px + i % 3)] = k
            if tile_ferts[i]:
                ferts[(py + i // 3, px + i % 3)] = tile_ferts[i]
    big = _resolve_big(grid)
    rows = max(r for r, _ in grid) // 3 + 1
    cols = max(c for _, c in grid) // 3 + 1
    cand = sorted({(r // 3, c // 3) for r, c in grid})
    return Garden(rows, cols, cand, True, len(cand)), Layout(grid, big, suffix, ferts)


def _resolve_big(grid):
    """Replace planner 'N' markers with the big crop's key; list big crops."""
    big, done = [], set()
    for (r, c) in sorted(grid):
        k = grid[(r, c)]
        if k in CROPS and CROPS[k].size > 1 and (r, c) not in done:
            s = CROPS[k].size
            cells = [(r + i, c + j) for i in range(s) for j in range(s)]
            if any(grid.get(t) != PLANNER_PART for t in cells[1:]):
                raise InputError(f"The {CROPS[k].name} in the planner code is incomplete.")
            for t in cells:
                grid[t] = k
                done.add(t)
            big.append((k, cells))
    if PLANNER_PART in grid.values():
        raise InputError("The planner code has an 'N' tile with no tree or bush.")
    return big


PLANNER_URL = "https://palia-garden-planner.vercel.app/"


def planner_link(code):
    """A link that opens the Garden Planner with this layout loaded: the
    planner reads a "layout" value from its address when it starts. Codes use
    only letters, digits, "." "_" and "-", which need no escaping."""
    return f"{PLANNER_URL}?layout={code}" if code else ""


def encode(layout):
    """Layout -> planner v0.5 code. Fails if a crop has no known code."""
    missing = sorted({CROPS[k].name for k in layout.grid.values() if not CROPS[k].code})
    if missing:
        return None, f"No planner code known for: {', '.join(missing)}"
    first = {cells[0]: k for k, cells in layout.big}
    rmin = min(r for r, _ in layout.grid)
    cmin = min(c for _, c in layout.grid)
    plots = sorted({((r - rmin) // 3, (c - cmin) // 3) for r, c in layout.grid})
    parts = []
    for pr, pc in plots:
        toks = []
        for i in range(9):
            t = (rmin + pr * 3 + i // 3, cmin + pc * 3 + i % 3)
            k = layout.grid[t]
            if CROPS[k].size > 1 and t not in first:
                toks.append(PLANNER_PART)
            else:
                f = layout.ferts.get(t)
                toks.append(CROPS[k].code + (f".{f}" if f else ""))
        parts.append(f"{pc * 3}x{pr * 3}" + _run_length(toks))
    h = (max(r for r, _ in layout.grid) - rmin) + 1
    w = (max(c for _, c in layout.grid) - cmin) + 1
    code = f"0.5_D-{w}x{h}_CR-" + "-".join(parts) + layout.suffix
    unverified = sorted({CROPS[k].name for k in layout.grid.values()
                         if not CROPS[k].code_verified})
    note = f"Unconfirmed planner codes used for: {', '.join(unverified)}" if unverified else ""
    return code, note


def _run_length(toks):
    """Tokens (code plus any ".F") joined, repeats shortened to a count."""
    out, i = "", 0
    while i < len(toks):
        j = i
        while j + 1 < len(toks) and toks[j + 1] == toks[i]:
            j += 1
        n = j - i + 1
        out += toks[i] + (str(n) if n > 1 else "")
        i = j + 1
    return out




def level_in(suffix):
    """Gardening level stored in a planner settings tail like '_L25Fr0.Hn'."""
    m = re.search(r"L(\d+)", suffix)
    return int(m[1]) if m else None


def with_level(suffix, level):
    """Settings tail with the level set (other settings kept as they were)."""
    if not level:
        return suffix
    if level_in(suffix) is not None:
        return re.sub(r"L\d+", f"L{level}", suffix, count=1)
    return f"_L{level}" + suffix.lstrip("_")

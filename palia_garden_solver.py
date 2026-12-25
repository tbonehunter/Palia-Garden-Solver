# palia_garden_solver.py
"""
Palia garden layout generator: a starting point for the Palia Garden Planner.

Given a garden shape (or a number of plots to arrange), the trees and bushes
you want, up to two buffs that every crop must receive, and a ranked list of
buffs to maximise, it finds a layout and prints it as a grid plus a planner
code. Swap crops of the same buff in the planner to tune for profit.

Game rules modelled
  * A crop buffs the 4 tiles directly beside it, never diagonally, and never
    a crop of its own species. The garden edge buffs nothing.
  * A tree (3x3) needs 3 givers of a buff around it; a bush (2x2) needs 2.
    Only single-tile crops are counted as givers to trees and bushes
    (conservative: the game's rule for big-crop-to-big-crop is unconfirmed).
  * Trees and bushes do buff single-tile crops next to them.
  * Two identical single-tile crops never touch (wasted buff).
  * Each 3x3 soil plot sits on a 3-tile grid, edge to edge.
  * Trees and bushes may sit anywhere their footprint fits on soil,
    including across the joins between plots (as the game allows).

Scoring of a ranked buff: tiles that actually receive it. A single-tile crop
counts 1; a tree or bush that receives it counts its area (9 or 4).

Requires: Python 3.9+ and OR-Tools:  py -m pip install ortools

How to run
  Easiest: run it with nothing after the name and answer the questions.
      py palia_garden_solver.py

  For scripted runs, flags do the same job on one line (see --help), e.g.
      py palia_garden_solver.py --code "<planner code>" --check
      py palia_garden_solver.py --shape "###/###/###" --big A=2,B=1,Bt=1 --require water,weed --rank harvest
      py palia_garden_solver.py --plots 9 --big A=3 --require water,weed --rank harvest
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from dataclasses import dataclass

from ortools.sat.python import cp_model

# --------------------------------------------------------------------------
# Crop table. Update here after game patches or when planner codes change.
# code: the planner's letter code (None = unknown, crop left out by default).
# code_verified: seen in a real planner v0.5 code.
# pref: tie-break preference among crops of the same buff (higher = chosen
#       first); roughly gold per tile per day. Not a profit optimisation.
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Crop:
    name: str
    buff: str  # water, weed, harvest, quality, none
    size: int  # 1, 2 or 3 tiles wide
    code: str | None
    code_verified: bool
    pref: int


CROPS = {
    "T":  Crop("Tomato",          "water",   1, "T",  True,  20),
    "P":  Crop("Potato",          "water",   1, "P",  True,  19),
    "Cb": Crop("Napa Cabbage",    "water",   1, "Cb", True,  17),
    "Bk": Crop("Bok Choy",        "weed",    1, "Bk", True,  20),
    "C":  Crop("Carrot",          "weed",    1, "C",  True,  18),
    "O":  Crop("Onion",           "weed",    1, "O",  True,  17),
    "R":  Crop("Rice",            "harvest", 1, "R",  True,  19),
    "W":  Crop("Wheat",           "harvest", 1, "W",  True,  18),
    "Cr": Crop("Corn",            "harvest", 1, "Cr", True,  18),
    "Co": Crop("Cotton",          "quality", 1, "Co", True,  15),
    "A":  Crop("Apple Tree",      "harvest", 3, "A",  True,  0),
    "B":  Crop("Blueberry Bush",  "harvest", 2, "B",  True,  0),
    "Bt": Crop("Batterfly Beans", "harvest", 2, "Bt", True,  0),
    "Pm": Crop("Rockhopper Pumpkin", "quality", 2, "Pm", True, 0),
    "S":  Crop("Spicy Pepper",    "quality", 2, "S",  True,  0),
}
BUFFS = ("water", "weed", "harvest", "quality")  # crop buffs in the game
# Planner fertiliser letters, confirmed against planner test codes.
FERTILISERS = {"H": "Harvest Boost", "Q": "Quality Up", "S": "Speedy Gro",
               "Y": "Hydrate Pro", "W": "Weed Block"}
NEED = {2: 2, 3: 3}  # givers a big crop needs, by size
PLANNER_PART = "N"   # planner marker for the other tiles of a big crop
CODE_TO_KEY = {c.code: k for k, c in CROPS.items() if c.code}


class InputError(ValueError):
    """Bad input from the user: shown as a message, never a traceback."""


# --------------------------------------------------------------------------
# Garden geometry
# --------------------------------------------------------------------------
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
    return Garden(len(lines), cols, cand, True, len(cand))


def garden_for_plot_count(n, span=None):
    """Free arrangement of n plots inside a span x span area of plot spots."""
    span = span or min(n, 5)
    cand = [(r, c) for r in range(span) for c in range(span)]
    return Garden(span, span, cand, False, n)


# --------------------------------------------------------------------------
# Planner code: decode and encode (v0.5)
# --------------------------------------------------------------------------
@dataclass
class Layout:
    grid: dict        # (r, c) -> crop key, for every tile that exists
    big: list         # [(key, [cells])]
    suffix: str = ""  # planner settings tail, e.g. "_L25Fr0.Hn"
    fert: str = ""    # fertiliser letter applied to every crop ("" = none)


def decode(code):
    """Planner v0.5 code -> (Garden, Layout)."""
    m = re.match(r"0\.5_D-(\d+)x(\d+)_CR-(.*?)(_.*)?$", code.strip())
    if not m:
        raise InputError("Not a planner v0.5 code (it should start with 0.5_D-).")
    body, suffix = m[3], m[4] or ""
    grid, fert_seen = {}, set()
    for plot in body.split("-"):
        pm = re.match(r"(\d+)x(\d+)(.*)", plot)
        px, py, rest = int(pm[1]), int(pm[2]), pm[3]
        tiles = []
        # token = crop code, optional ".F" fertiliser, optional repeat count
        for key, fert, count in re.findall(r"([A-Z][a-z]?)(?:\.([A-Z]))?(\d*)", rest):
            n = int(count) if count else 1
            if key == PLANNER_PART:
                tiles += [PLANNER_PART] * n
                continue
            if key not in CODE_TO_KEY:
                raise InputError(f"Unknown crop code '{key}' in the planner code.")
            tiles += [CODE_TO_KEY[key]] * n
            if fert:
                fert_seen.add(fert)
        if len(tiles) != 9:
            raise InputError(f"Plot {px}x{py} has {len(tiles)} tiles, expected 9.")
        for i, k in enumerate(tiles):
            grid[(py + i // 3, px + i % 3)] = k
    big = _resolve_big(grid)
    rows = max(r for r, _ in grid) // 3 + 1
    cols = max(c for _, c in grid) // 3 + 1
    cand = sorted({(r // 3, c // 3) for r, c in grid})
    fert = fert_seen.pop() if len(fert_seen) == 1 else ""
    return Garden(rows, cols, cand, True, len(cand)), Layout(grid, big, suffix, fert)


def _resolve_big(grid):
    """Replace planner 'N' markers with the big crop's key; list big crops."""
    big, done = [], set()
    for (r, c) in sorted(grid):
        k = grid[(r, c)]
        if k in CROPS and CROPS[k].size > 1 and (r, c) not in done:
            s = CROPS[k].size
            cells = [(r + i, c + j) for i in range(s) for j in range(s)]
            for t in cells:
                grid[t] = k
                done.add(t)
            big.append((k, cells))
    return big


def encode(layout):
    """Layout -> planner v0.5 code. Fails if a crop has no known code."""
    missing = sorted({CROPS[k].name for k in layout.grid.values() if not CROPS[k].code})
    if missing:
        return None, f"No planner code known for: {', '.join(missing)}"
    first = {cells[0]: k for k, cells in layout.big}
    rmin = min(r for r, _ in layout.grid)
    cmin = min(c for _, c in layout.grid)
    plots = sorted({((r - rmin) // 3, (c - cmin) // 3) for r, c in layout.grid})
    fert = f".{layout.fert}" if layout.fert else ""
    parts = []
    for pr, pc in plots:
        toks = []
        for i in range(9):
            t = (rmin + pr * 3 + i // 3, cmin + pc * 3 + i % 3)
            k = layout.grid[t]
            toks.append(PLANNER_PART if CROPS[k].size > 1 and t not in first else k)
        parts.append(f"{pc * 3}x{pr * 3}" + _run_length(toks, fert))
    h = (max(r for r, _ in layout.grid) - rmin) + 1
    w = (max(c for _, c in layout.grid) - cmin) + 1
    code = f"0.5_D-{w}x{h}_CR-" + "-".join(parts) + layout.suffix
    unverified = sorted({CROPS[k].name for k in layout.grid.values()
                         if not CROPS[k].code_verified})
    note = f"Unconfirmed planner codes used for: {', '.join(unverified)}" if unverified else ""
    return code, note


def _run_length(toks, fert):
    out, i = "", 0
    while i < len(toks):
        j = i
        while j + 1 < len(toks) and toks[j + 1] == toks[i]:
            j += 1
        n = j - i + 1
        count = str(n) if n > 1 else ""
        if toks[i] == PLANNER_PART:
            out += PLANNER_PART + count
        else:
            out += CROPS[toks[i]].code + fert + count
        i = j + 1
    return out


# --------------------------------------------------------------------------
# Checking a finished layout
# --------------------------------------------------------------------------
def receives(layout, tile, buff, dims):
    """Does the single-tile crop at `tile` receive `buff`?"""
    own = layout.grid[tile]
    for n in neighbours(tile, *dims):
        k = layout.grid.get(n)
        if k and k != own and CROPS[k].buff == buff:
            return True
    return False


def big_givers(layout, cells, buff, dims):
    return sum(1 for n in border(cells, *dims)
               if n in layout.grid and CROPS[layout.grid[n]].size == 1
               and CROPS[layout.grid[n]].buff == buff)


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


# --------------------------------------------------------------------------
# The solver model
# --------------------------------------------------------------------------
class GardenModel:
    """CP-SAT model: one object per solve, one job per method."""

    def __init__(self, garden, big_counts, singles, required, fixed_big=None,
                 cross_joins=True):
        self.g = garden
        self.cross_joins = cross_joins
        self.dims = (garden.rows * 3, garden.cols * 3)
        self.singles = singles
        self.m = cp_model.CpModel()
        self._make_plots()
        self._make_big(big_counts, fixed_big)
        self._make_singles()
        self._no_identical_touching()
        self._big_crop_rules(required)
        self.score = {b: self._make_buff_score(b, b in required) for b in BUFFS}

    # --- variables -------------------------------------------------------
    def _make_plots(self):
        self.plot = {p: (1 if self.g.fixed else self.m.NewBoolVar(f"plot{p}"))
                     for p in self.g.candidates}
        if not self.g.fixed:
            self.m.Add(sum(self.plot.values()) == self.g.n_plots)
            # symmetry: shape touches the top row and the left column
            self.m.AddBoolOr([self.plot[p] for p in self.plot if p[0] == 0])
            self.m.AddBoolOr([self.plot[p] for p in self.plot if p[1] == 0])
        self.exists = {}
        for t in self.g.tiles:
            p = self.g.plot_of(t)
            self.exists[t] = self.plot.get(p, 0)

    def _anchors(self, size):
        """Top-left tiles a big crop may use: anywhere its whole footprint
        lies on soil, across plot joins only if cross_joins is set."""
        cand = set(self.g.candidates)
        out = []
        for r in range(self.dims[0] - size + 1):
            for c in range(self.dims[1] - size + 1):
                plots = {self.g.plot_of((r + i, c + j))
                         for i in range(size) for j in range(size)}
                if plots <= cand and (self.cross_joins or len(plots) == 1):
                    out.append((r, c))
        return out

    def _make_big(self, counts, fixed):
        self.place = []  # (key, cells, var)
        for key, n in counts.items():
            if n == 0:
                continue
            size = CROPS[key].size
            opts = []
            for (r0, c0) in self._anchors(size):
                cells = [(r0 + i, c0 + j) for i in range(size) for j in range(size)]
                if fixed is not None and (key, cells) not in fixed:
                    continue
                v = self.m.NewBoolVar(f"{key}{r0}_{c0}")
                for p in {self.g.plot_of(t) for t in cells}:
                    if not isinstance(self.plot[p], int):
                        self.m.AddImplication(v, self.plot[p])
                opts.append((key, cells, v))
            if len(opts) < n:
                raise InputError(f"Not enough room for {n} x {CROPS[key].name}.")
            self.m.Add(sum(v for _, _, v in opts) == n)
            self.place += opts
        self.cover = {t: [v for _, cells, v in self.place if t in cells] for t in self.g.tiles}

    def _make_singles(self):
        self.x = {(t, k): self.m.NewBoolVar(f"x{t}{k}") for t in self.g.tiles for k in self.singles}
        for t in self.g.tiles:
            self.m.Add(sum(self.x[t, k] for k in self.singles) + sum(self.cover[t])
                       == self.exists[t])

    # --- rules -----------------------------------------------------------
    def _no_identical_touching(self):
        for t in self.g.tiles:
            for n in neighbours(t, *self.dims):
                if n > t:
                    for k in self.singles:
                        self.m.AddBoolOr([self.x[t, k].Not(), self.x[n, k].Not()])

    def _single_givers(self, tile, buff, exclude=None):
        return [self.x[tile, k] for k in self.singles
                if CROPS[k].buff == buff and k != exclude]

    def _big_givers_at(self, tile, buff):
        return [v for key, cells, v in self.place if tile in cells and CROPS[key].buff == buff]

    def _big_count(self, cells, buff):
        return sum(v for n in border(cells, *self.dims) for v in self._single_givers(n, buff))

    def _big_crop_rules(self, required):
        for key, cells, v in self.place:
            need = NEED[CROPS[key].size]
            for b in required:
                self.m.Add(self._big_count(cells, b) >= need).OnlyEnforceIf(v)

    def _make_buff_score(self, buff, required):
        """Tiles receiving `buff`; enforced on every crop if required."""
        terms = []
        for t in self.g.tiles:
            recv = self.m.NewBoolVar(f"r{t}{buff}")
            for k in self.singles:
                lits = [lit for n in neighbours(t, *self.dims)
                        for lit in self._single_givers(n, buff, k) + self._big_givers_at(n, buff)]
                if lits:
                    self.m.AddBoolOr(lits).OnlyEnforceIf([recv, self.x[t, k]])
                else:
                    self.m.AddBoolOr([recv.Not(), self.x[t, k].Not()])
            self.m.Add(sum(self.x[t, k] for k in self.singles) >= 1).OnlyEnforceIf(recv)
            if required:
                self.m.Add(recv + sum(self.cover[t]) == self.exists[t])
            terms.append(recv)
        for key, cells, v in self.place:
            rb = self.m.NewBoolVar(f"rb{cells[0]}{buff}")
            self.m.AddImplication(rb, v)
            self.m.Add(self._big_count(cells, buff) >= NEED[CROPS[key].size]).OnlyEnforceIf(rb)
            terms.append(len(cells) * rb)
        return sum(terms)

    def require_crop(self, key):
        self.m.Add(sum(self.x[t, key] for t in self.g.tiles) >= 1)

    def preference(self):
        return sum(CROPS[k].pref * self.x[t, k] for t in self.g.tiles for k in self.singles)

    # --- solving ---------------------------------------------------------
    def solve_ranked(self, ranked, seconds):
        """Lexicographic: maximise each goal in turn, then crop preference."""
        goals = [(b, self.score[b]) for b in ranked] + [("crop preference", self.preference())]
        per = max(5.0, seconds / len(goals))
        solver, results = None, []
        for name, expr in goals:
            self.m.Maximize(expr)
            solver = cp_model.CpSolver()
            solver.parameters.max_time_in_seconds = per
            solver.parameters.num_workers = 2
            st = solver.Solve(self.m)
            status = solver.StatusName(st)
            if status not in ("OPTIMAL", "FEASIBLE"):
                return None, results, status
            value = int(round(solver.ObjectiveValue()))
            results.append((name, value, status == "OPTIMAL"))
            self.m.Add(expr >= value)
            self._hint(solver)
        return self._read(solver), results, "OK"

    def _hint(self, solver):
        self.m.ClearHints()
        for v in self.x.values():
            self.m.AddHint(v, solver.Value(v))
        for _, _, v in self.place:
            self.m.AddHint(v, solver.Value(v))

    def _read(self, solver):
        grid, big = {}, []
        for key, cells, v in self.place:
            if solver.Value(v):
                big.append((key, cells))
                for t in cells:
                    grid[t] = key
        for (t, k), v in self.x.items():
            if solver.Value(v):
                grid[t] = k
        return Layout(grid, big)


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------
def print_grid(layout):
    rows = [r for r, _ in layout.grid]
    cols = [c for _, c in layout.grid]
    for r in range(min(rows), max(rows) + 1):
        if r > min(rows) and r % 3 == 0:
            print()
        line = []
        for c in range(min(cols), max(cols) + 1):
            if c > min(cols) and c % 3 == 0:
                line.append(" ")
            line.append(f"{layout.grid.get((r, c), '.'):>2}")
        print(" ".join(line))


def print_legend(layout):
    used = sorted(set(layout.grid.values()), key=lambda k: (CROPS[k].buff, k))
    counts = {k: sum(1 for v in layout.grid.values() if v == k) for k in used}
    for k in used:
        c = CROPS[k]
        n = counts[k] // (c.size * c.size)
        print(f"  {k:>2} = {c.name:<20} {c.buff:<8} x{n}")


def print_report(layout, buffs, dims):
    report, touching = analyse(layout, buffs, dims)
    for b in buffs:
        got, total, gaps = report[b]
        print(f"  {b:<8} {got}/{total} tiles ({100 * got // total}%)")
    if touching:
        print("  Identical crops touching:",
              ", ".join(f"r{a[0]+1}c{a[1]+1}/r{b[0]+1}c{b[1]+1}" for a, b in touching))
    return report


# --------------------------------------------------------------------------
# Options: one record, filled either by questions or by command-line flags
# --------------------------------------------------------------------------
@dataclass
class Options:
    code: str = ""            # planner code to start from ("" = none)
    shape: str = ""           # plot map ("" = solver arranges the plots)
    plots: int = 0            # plot count when the solver arranges them
    span: int = 0             # max plots across when arranging (0 = auto)
    big: dict = None          # {"A": 2, ...}; None = take from the code
    keep_big: bool = False    # keep the code's trees/bushes where they are
    cross_joins: bool = True  # trees/bushes may straddle plot joins
    required: list = None     # up to 2 buffs every crop must receive
    ranked: list = None       # buffs to maximise, in order
    exclude: list = None      # single-tile crops never used
    include: list = None      # single-tile crops used at least once
    fert: str | None = None   # fertiliser letter for output (None = from code)
    level: int | None = None  # gardening skill level for the planner (None = from code)
    time: float = 120         # solver seconds in total
    check: bool = False       # only report on the code's layout

    def __post_init__(self):
        for name in ("required", "ranked", "exclude", "include"):
            if getattr(self, name) is None:
                setattr(self, name, [])


SINGLE_KEYS = [k for k, c in CROPS.items() if c.size == 1]
BIG_KEYS = [k for k, c in CROPS.items() if c.size > 1]


def crop_key(text, allowed):
    """Match a crop code without caring about capitals."""
    for k in allowed:
        if k.lower() == text.strip().lower():
            return k
    raise InputError(f"'{text.strip()}' is not one of: {', '.join(allowed)}")


def crop_list(text, allowed):
    return [crop_key(t, allowed) for t in text.replace(" ", ",").split(",") if t.strip()]


def buff_list(text, limit=None, exclude=()):
    names = [t.strip().lower() for t in text.replace(" ", ",").split(",") if t.strip()]
    for b in names:
        if b not in BUFFS:
            raise InputError(f"'{b}' is not a buff. Choose from: {', '.join(BUFFS)}")
        if b in exclude:
            raise InputError(f"'{b}' is already required, so it can't be ranked too.")
    if len(set(names)) != len(names):
        raise InputError("Each buff can appear only once.")
    if limit and len(names) > limit:
        raise InputError(f"At most {limit} buffs.")
    return names


def big_counts_text(text):
    counts = {}
    for item in text.replace(" ", ",").split(","):
        if item.strip():
            k, _, n = item.partition("=")
            counts[crop_key(k, BIG_KEYS)] = int(n or 1)
    return counts


# --------------------------------------------------------------------------
# Question mode
# --------------------------------------------------------------------------
def ask(prompt, convert=str, default=None):
    """Ask until the answer converts cleanly. Enter takes the default."""
    shown = f" [{default}]" if default not in (None, "") else ""
    while True:
        text = input(f"{prompt}{shown}: ").strip()
        if not text and default is not None:
            text = str(default)
        try:
            return convert(text)
        except (InputError, ValueError) as e:
            print(f"  {e if str(e) else 'Please try again.'}")


def yes_no(text):
    t = text.lower()
    if t in ("y", "yes"):
        return True
    if t in ("n", "no"):
        return False
    raise InputError("Please answer y or n.")


def whole_number(low, high=None):
    def convert(text):
        n = int(text)
        if n < low or (high is not None and n > high):
            raise InputError(f"Enter a number from {low} to {high}." if high
                             else f"Enter a number of at least {low}.")
        return n
    return convert


def print_heading(text):
    print(f"\n--- {text} ---")


def print_crop_table(keys):
    print(f"  {'Code':<5} {'Crop':<20} {'Buff it gives':<14} Notes")
    for k in keys:
        c = CROPS[k]
        size = f"{c.size}x{c.size}" if c.size > 1 else ""
        note = size + ("  (no planner code known)" if not c.code else "")
        print(f"  {k:<5} {c.name:<20} {c.buff:<14} {note}")


def ask_code(o):
    print_heading("Starting point")
    print("Paste a Palia Garden Planner code to start from it,")
    print("or press Enter to design a new garden.")
    o.code = ask("Planner code", lambda t: (decode(t), t)[1] if t else "", default="")
    if not o.code:
        return
    print("\nWhat should I do with it?")
    print("  1 = check it for gaps only")
    print("  2 = rebuild it, keeping its trees and bushes where they are")
    print("  3 = rebuild it, with trees and bushes free to move")
    mode = ask("Choice", whole_number(1, 3), default=3)
    o.check, o.keep_big = mode == 1, mode == 2


def ask_shape(o):
    print_heading("Garden shape")
    o.plots = ask("How many 3x3 soil plots do you have", whole_number(1, 25))
    print("\nDraw the layout with one character per plot: '#' = plot, '.' = empty,")
    print("'/' = start the next row. Examples:")
    print("  ###/###/###   a 3x3 square of 9 plots")
    print("  ##/##/##/###  9 plots: three rows of 2, then a row of 3")
    print("  #.#/###       5 plots: a U shape")
    print("Press Enter to let the solver choose the best arrangement (slower).")

    def convert(text):
        if not text:
            return ""
        g = garden_from_shape(text)
        if g.n_plots != o.plots:
            raise InputError(f"That layout has {g.n_plots} plots, not {o.plots}.")
        return text
    o.shape = ask("Plot layout", convert, default="")


def ask_big(o, start):
    print_heading("Trees and bushes")
    print_crop_table(BIG_KEYS)
    current = {}
    for k, _ in (start.big if start else []):
        current[k] = current.get(k, 0) + 1
    if o.keep_big:
        o.big = current
        print("Keeping the trees and bushes from your code: "
              + (", ".join(f"{n} {CROPS[k].name}" for k, n in current.items()) or "none"))
        return
    print("How many of each? Press Enter for the number shown.")
    o.big = {}
    for k in BIG_KEYS:
        n = ask(f"  {CROPS[k].name} ({k})", whole_number(0), default=current.get(k, 0))
        if n:
            o.big[k] = n
    if o.big:
        print("\nTrees and bushes can be planted across the join between two plots.")
        o.cross_joins = ask("Allow that", yes_no, default="y")


def ask_buffs(o):
    print_heading("Buffs")
    print("  water    = Water Retain  (tile needn't be watered)")
    print("  weed     = Weed Block    (no weeds grow)")
    print("  harvest  = Harvest Boost (bigger harvests)")
    print("  quality  = Quality Boost (more star-quality crops)")
    print("\nRequired buffs are given to every crop, or no layout is produced.")
    print("Type up to 2, separated by commas (e.g. water,weed), or press Enter for none.")
    o.required = ask("Required buffs", lambda t: buff_list(t, 2), default="")
    left = [b for b in BUFFS if b not in o.required]
    print("\nRanked buffs are then maximised in the order you type them.")
    print(f"Choose from: {', '.join(left)}. Leave out any you cover with fertiliser.")
    o.ranked = ask("Ranked buffs, highest priority first",
                   lambda t: buff_list(t, exclude=o.required), default="")


def ask_crops(o):
    print_heading("Single-tile crops")
    print_crop_table(SINGLE_KEYS)
    print("\nCrops with no planner code known are left out unless you include them,")
    print("but then no planner code can be produced.")
    print("Type crop codes separated by commas, or press Enter for none.")
    o.exclude = ask("Never use these crops", lambda t: crop_list(t, SINGLE_KEYS), default="")

    def convert(text):
        keys = crop_list(text, SINGLE_KEYS)
        clash = [k for k in keys if k in o.exclude]
        if clash:
            raise InputError(f"{', '.join(clash)} is also in the 'never use' list.")
        return keys
    o.include = ask("Use each of these at least once", convert, default="")


def ask_output(o, start):
    print_heading("Output")
    for letter, name in FERTILISERS.items():
        print(f"  {letter} = {name}")
    default = start.fert if start and start.fert else ""
    print("Fertiliser to show on every crop in the planner code, or Enter for none.")
    o.fert = ask("Fertiliser letter",
                 lambda t: crop_key(t, list(FERTILISERS)) if t else "", default=default)
    print("\nThe planner uses your Gardening skill level to estimate star quality.")
    default = level_in(start.suffix) if start else None
    o.level = ask("Gardening skill level (Enter to skip)",
                  lambda t: whole_number(1, 100)(t) if t else None,
                  default="" if default is None else default)
    print("\nMore time can find a better layout; small gardens finish sooner.")
    o.time = ask("Maximum solver time in seconds", whole_number(10, 3600), default=int(o.time))


def print_summary(o):
    print_heading("Summary")
    if o.code:
        print("  Start from:     planner code"
              + (" (check only)" if o.check else
                 " (trees/bushes stay put)" if o.keep_big else " (trees/bushes move)"))
    else:
        print(f"  Plots:          {o.plots}"
              + (f", layout {o.shape}" if o.shape else ", solver chooses the layout"))
    if o.check:
        return
    big = ", ".join(f"{n} {CROPS[k].name}" for k, n in (o.big or {}).items()) or "none"
    print(f"  Trees/bushes:   {big}"
          + ("" if not o.big else ", may cross plot joins" if o.cross_joins
             else ", within one plot each"))
    print(f"  Required buffs: {', '.join(o.required) or 'none'}")
    print(f"  Ranked buffs:   {', '.join(o.ranked) or 'none'}")
    print(f"  Never use:      {', '.join(o.exclude) or 'none'}")
    print(f"  Use at least:   {', '.join(o.include) or 'none'}")
    print(f"  Fertiliser:     {FERTILISERS.get(o.fert, 'none')}")
    print(f"  Gardening lvl:  {o.level if o.level else 'not set'}")
    print(f"  Time limit:     {o.time:.0f} s")


def ask_options():
    """Walk the player through every option; return a filled Options."""
    o = Options()
    ask_code(o)
    start = decode(o.code)[1] if o.code else None
    if not o.check:
        if not o.code:
            ask_shape(o)
        ask_big(o, start)
        ask_buffs(o)
        ask_crops(o)
        ask_output(o, start)
    print_summary(o)
    return o if ask("\nRun with these settings", yes_no, default="y") else None


def interactive():
    print("Palia garden layout generator")
    print("Answer each question, or press Enter to take the value in [brackets].")
    print("Press Ctrl+C at any time to quit.")
    while True:
        o = ask_options()
        if o:
            try:
                run(o)
            except InputError as e:
                print(f"\n{e}")
        if not ask("\nStart again with new settings", yes_no, default="n"):
            break


# --------------------------------------------------------------------------
# Command-line flags (for scripted runs)
# --------------------------------------------------------------------------
def options_from_flags(argv):
    p = argparse.ArgumentParser(
        description="Generate a Palia garden starting layout. "
                    "Run with no arguments to be asked questions instead.")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--code", help="planner v0.5 code to start from")
    src.add_argument("--shape", help="plot map, e.g. ###/#.#/### ('#' plot, '.' empty)")
    src.add_argument("--plots", type=int, help="number of plots; the solver arranges them")
    p.add_argument("--span", type=int, default=0, help="with --plots: max plots across")
    p.add_argument("--big", help="trees/bushes, e.g. A=2,B=1,Bt=1 (default: from --code)")
    p.add_argument("--keep-big", action="store_true", help="keep the code's trees/bushes in place")
    p.add_argument("--no-cross-joins", action="store_true",
                   help="keep each tree/bush inside one plot")
    p.add_argument("--require", default="", help="up to 2 buffs, e.g. water,weed")
    p.add_argument("--rank", default="", help="buffs to maximise in order, e.g. harvest,quality")
    p.add_argument("--exclude", default="", help="crops never to use, e.g. O,W")
    p.add_argument("--include", default="", help="crops to use at least once, e.g. Cr,Co")
    p.add_argument("--fert", help="fertiliser letter for the output code, e.g. H")
    p.add_argument("--level", type=int, help="gardening skill level for the planner code")
    p.add_argument("--time", type=float, default=120, help="solver seconds (default 120)")
    p.add_argument("--check", action="store_true", help="only report on the --code layout")
    a = p.parse_args(argv)
    required = buff_list(a.require, 2)
    shape_garden = garden_from_shape(a.shape) if a.shape else None
    return Options(
        code=a.code or "", shape=a.shape or "",
        plots=a.plots or (shape_garden.n_plots if shape_garden else 0), span=a.span,
        big=big_counts_text(a.big) if a.big else None, keep_big=a.keep_big,
        cross_joins=not a.no_cross_joins, required=required,
        ranked=buff_list(a.rank, exclude=required),
        exclude=crop_list(a.exclude, SINGLE_KEYS), include=crop_list(a.include, SINGLE_KEYS),
        fert=a.fert, level=a.level, time=a.time, check=a.check)


# --------------------------------------------------------------------------
# Running a job
# --------------------------------------------------------------------------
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


def build_garden(o):
    """Garden and optional starting layout from the options."""
    if o.code:
        return decode(o.code)
    if o.shape:
        return garden_from_shape(o.shape), None
    return garden_for_plot_count(o.plots, o.span or None), None


def report_check(start, garden, shown):
    dims = (garden.rows * 3, garden.cols * 3)
    print("\nLayout:\n"); print_grid(start); print(); print_legend(start)
    print("\nBuff coverage:")
    report = print_report(start, list(dict.fromkeys(shown + list(BUFFS))), dims)
    for b in shown:
        for gap in report[b][2]:
            print(f"    no {b}: {gap}")


def singles_for(o):
    return [k for k in SINGLE_KEYS
            if k not in o.exclude and (CROPS[k].code or k in o.include)]


def report_solution(layout, results, garden, shown, seconds):
    dims = (garden.rows * 3, garden.cols * 3)
    print(f"\nSolved in {seconds:.0f}s\n")
    print_grid(layout); print(); print_legend(layout)
    print("\nBuff coverage:")
    print_report(layout, list(dict.fromkeys(shown + list(BUFFS))), dims)
    print("\nRanking results:")
    for name, value, proven in results:
        print(f"  {name:<16} {value:>4}  {'best possible' if proven else 'best found (not proven)'}")
    code, note = encode(layout)
    print("\nPlanner code:" if code else "\nPlanner code: not available")
    print(code or note)
    if code and note:
        print(f"Note: {note}")
    print("\nTip: in the planner, swapping a crop for another with the same buff keeps every")
    print("buff, as long as the new crop doesn't end up touching another of its own kind.")


def run(o):
    """Do the job the options describe and print the result."""
    garden, start = build_garden(o)
    shown = list(dict.fromkeys(o.required + o.ranked)) or ["water", "weed"]
    if o.check:
        if not start:
            raise InputError("Checking needs a planner code.")
        report_check(start, garden, shown)
        return
    big = o.big if o.big is not None else (
        {k: sum(1 for b, _ in start.big if b == k) for k, _ in start.big} if start else {})
    fixed = start.big if (o.keep_big and start) else None
    model = GardenModel(garden, big, singles_for(o), o.required, fixed, o.cross_joins)
    for k in o.include:
        model.require_crop(k)
    print(f"\nSearching (up to {o.time:.0f} seconds)...")
    t0 = time.time()
    layout, results, status = model.solve_ranked(o.ranked, o.time)
    if layout is None:
        if status == "INFEASIBLE":
            raise InputError("No layout can meet these requirements. Try fewer required "
                             "buffs, fewer trees/bushes, or a different shape.")
        raise InputError(f"No layout found in the time allowed ({status}). Try more time.")
    layout.suffix = with_level(start.suffix if start else "", o.level)
    layout.fert = o.fert if o.fert is not None else (start.fert if start else "")
    report_solution(layout, results, garden, shown, time.time() - t0)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        if argv:
            run(options_from_flags(argv))
        else:
            interactive()
            input("\nPress Enter to close.")
    except InputError as e:
        print(f"\n{e}")
        sys.exit(1)
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.")


if __name__ == "__main__":
    main()

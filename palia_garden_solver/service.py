# service.py - Run a job (check or solve) and package the result
"""
The one place that turns Options into an answer. The command line, the
question mode and the browser page all call check() or solve() here, so they
can never disagree. Nothing in this module prints or touches a user interface.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from analysis import analyse, fertiliser_tiles, receives
from crops import (BIG_KEYS, BUFF_NAMES, BUFFS, COOKING_MAIN, CROP_CHOICES, CROPS,
                   FERT_BUFF, FERTILISERS, SINGLE_KEYS)
from errors import InputError
from geometry import compact_shape, garden_from_shape
from model import GardenModel
from planner_code import (Layout, decode, encode, level_in, planner_link, star_seeds_in,
                          with_level, with_processing, with_star_seeds)
from values import crop_use, tile_value, value_terms
from version import VERSION


@dataclass
class Result:
    """Everything a user interface needs to show the outcome of a job."""
    layout: Layout
    dims: tuple                      # (tile rows, tile cols) of the garden area
    shown: list                      # buffs the player cares about, in order
    report: dict                     # buff -> (tiles receiving, total, gaps)
    touching: list                   # pairs of identical single crops touching
    code: str | None                 # planner code, or None if it can't be made
    note: str                        # why there's no code, or a caution
    ranking: list = field(default_factory=list)  # [(goal, value, proven)]
    crop_choice: str = "gold"
    missing: list = field(default_factory=list)  # Cooking: allowed crops that didn't fit
    fill: str = ""                   # fertiliser letter placed for full coverage
    fill_count: int = 0              # how many of it: a tree or bush counts once
    value: float = 0.0               # gold per day from the single-tile crops
    uses: dict = field(default_factory=dict)  # crop key -> how a star crop is used
    status: str = "OK"               # "OK", "STOPPED" or "CHECK"
    seconds: float = 0.0


def build_garden(o):
    """Garden and optional starting layout from the options."""
    if o.code:
        return decode(o.code)
    if o.shape:
        return garden_from_shape(o.shape), None
    if o.plots < 1:
        raise InputError("Enter how many plots the garden has.")
    return garden_from_shape(compact_shape(o.plots)), None


def shown_buffs(o):
    return list(dict.fromkeys(o.required + o.ranked)) or ["water", "weed"]


def singles_for(o):
    """Single-tile crops the solver may use."""
    return [k for k in SINGLE_KEYS
            if k not in o.exclude and (CROPS[k].code or k in o.include)]


def big_counts_for(o, start):
    if o.big is not None:
        return o.big
    counts = {}
    for k, _ in (start.big if start else []):
        counts[k] = counts.get(k, 0) + 1
    return counts


def _package(layout, garden, o, **extra):
    dims = (garden.rows * 3, garden.cols * 3)
    shown = shown_buffs(o)
    report, touching = analyse(layout, list(dict.fromkeys(shown + list(BUFFS))), dims)
    code, note = encode(layout)
    return Result(layout, dims, shown, report, touching, code, note, **extra)


def check(o):
    """Report on the layout in the options' planner code."""
    if not o.code:
        raise InputError("Checking needs a planner code.")
    garden, start = decode(o.code)
    return _package(start, garden, o, status="CHECK")


def solve(o, on_progress=None, stop=None):
    """Design a garden for the options. See GardenModel.solve_ranked for
    on_progress and stop. Raises InputError if no layout can be found."""
    garden, start = build_garden(o)
    fixed = start.big if (o.keep_big and start) else None
    model = GardenModel(garden, big_counts_for(o, start), singles_for(o),
                        o.required, fixed, o.cross_joins)
    for k in o.include:
        model.require_crop(k)
    level, star_seeds = growing_settings(o, start)
    choice = value_choice(o.crop_choice)
    terms = {k: value_terms(k, choice, level, star_seeds) for k in singles_for(o)}
    covered = [FERT_BUFF[o.fill]] if o.fill and FERT_BUFF[o.fill] else []
    t0 = time.time()
    layout, ranking, status = model.solve_ranked(o.ranked, o.time, on_progress, stop,
                                                 o.crop_choice, terms, covered)
    if layout is None:
        if status == "INFEASIBLE":
            raise InputError("No layout can meet these requirements. Try fewer required "
                             "buffs, fewer trees/bushes, or a different shape.")
        if status == "STOPPED":
            raise InputError("Stopped before any layout was found.")
        raise InputError(f"No layout found in the time allowed ({status}). Try more time.")
    layout.suffix = planner_settings(start.suffix if start else "", layout, o,
                                     level, star_seeds)
    fill_count = add_fertiliser(layout, garden, o.fill)
    missing = []
    if o.crop_choice == "cooking":
        used = set(layout.grid.values())
        missing = [CROPS[k].name for k in singles_for(o) if k not in used]
    dims = (garden.rows * 3, garden.cols * 3)
    choice = value_choice(o.crop_choice)
    uses = {k: crop_use(CROPS[k].produce, choice, True)
            for k in set(layout.grid.values()) if CROPS[k].produce}
    return _package(layout, garden, o, ranking=ranking, status=status,
                    seconds=time.time() - t0, crop_choice=o.crop_choice, missing=missing,
                    fill=o.fill, fill_count=fill_count,
                    value=estimate_value(layout, dims, o, level, star_seeds), uses=uses)


def growing_settings(o, start):
    """Gardening level and star seeds: as entered, else from the starting
    code, else the planner's defaults (level 0, star seeds)."""
    suffix = start.suffix if start else ""
    level = o.level if o.level is not None else (level_in(suffix) or 0)
    star = o.star_seeds if o.star_seeds is not None else star_seeds_in(suffix)
    return level, star


def value_choice(crop_choice):
    """The crop value a crop choice uses: cooking breaks its last ties by gold."""
    return "gold" if crop_choice == "cooking" else crop_choice


def crop_uses(keys, crop_choice):
    """{(planner code, star): use} for the crops in a layout."""
    choice = value_choice(crop_choice)
    return {(CROPS[k].code, star): crop_use(CROPS[k].produce, choice, star)
            for k in keys if CROPS[k].produce and CROPS[k].code for star in (True, False)}


def planner_settings(suffix, layout, o, level, star_seeds):
    """The output code's settings: the level, star seeds, and (for every crop
    choice but Gold and Cooking) how the planner should process each crop."""
    suffix = with_star_seeds(with_level(suffix, level or None), star_seeds)
    if o.crop_choice in ("gold", "cooking"):
        return suffix
    return with_processing(suffix, crop_uses(set(layout.grid.values()), o.crop_choice))


def estimate_value(layout, dims, o, level, star_seeds):
    """Gold per day from the layout's single-tile crops, counting the buffs
    each tile actually gets (and the fill fertiliser, if any)."""
    choice = value_choice(o.crop_choice)
    covered = FERT_BUFF[o.fill] if o.fill else None
    big = {t for _, cells in layout.big for t in cells}
    total = 0.0
    for t, k in layout.grid.items():
        if t in big or not CROPS[k].produce:
            continue
        h = covered == "harvest" or receives(layout, t, "harvest", dims)
        q = covered == "quality" or receives(layout, t, "quality", dims)
        total += tile_value(k, choice, h, q, level, star_seeds)
    return total


def add_fertiliser(layout, garden, letter):
    """Put fertiliser `letter` on every crop that needs it for full coverage
    of its buff (none if letter is ""); return how many are needed."""
    dims = (garden.rows * 3, garden.cols * 3)
    tiles = fertiliser_tiles(layout, letter, dims) if letter else []
    layout.ferts = {t: letter for t in tiles}
    return len(tiles)


def result_to_dict(r):
    """A Result as plain JSON-ready data for the browser page."""
    grid = r.layout.grid
    rows = [t[0] for t in grid]
    cols = [t[1] for t in grid]
    anchors = {cells[0] for _, cells in r.layout.big}
    group = {t: i for i, (_, cells) in enumerate(r.layout.big) for t in cells}
    cells = []
    for row in range(min(rows), max(rows) + 1):
        line = []
        for col in range(min(cols), max(cols) + 1):
            k = grid.get((row, col))
            line.append(None if k is None else {
                "key": k, "buff": CROPS[k].buff, "size": CROPS[k].size,
                "anchor": (row, col) in anchors, "group": group.get((row, col)),
                "fert": r.layout.ferts.get((row, col), "")})
        cells.append(line)
    used = sorted(set(grid.values()), key=lambda k: (BUFFS.index(CROPS[k].buff), k))
    legend = [{"key": k, "name": CROPS[k].name, "buff": CROPS[k].buff,
               "count": sum(1 for v in grid.values() if v == k) // CROPS[k].size ** 2,
               "use": r.uses.get(k, "")}
              for k in used]
    coverage = [{"buff": b, "name": BUFF_NAMES[b], "got": r.report[b][0],
                 "total": r.report[b][1], "gaps": r.report[b][2],
                 "shown": b in r.shown} for b in BUFFS]
    return {
        "status": r.status, "seconds": round(r.seconds, 1),
        "origin": [min(rows), min(cols)], "cells": cells, "legend": legend,
        "coverage": coverage,
        "touching": [[list(a), list(b)] for a, b in r.touching],
        "ranking": [{"goal": g, "value": v, "proven": p} for g, v, p in r.ranking],
        "crop_choice": r.crop_choice, "missing": r.missing,
        "value": round(r.value), "show_uses": r.crop_choice in ("preserves", "seeds", "best"),
        "fill": ({"key": r.fill, "name": FERTILISERS[r.fill], "count": r.fill_count,
                  "buff": BUFF_NAMES.get(FERT_BUFF[r.fill])} if r.fill else None),
        "code": r.code, "link": planner_link(r.code), "note": r.note,
    }


# --------------------------------------------------------------------------
# Data for the browser page (shared by the Flask and PHP versions)
# --------------------------------------------------------------------------
def meta_dict():
    """Crops, buffs and fertilisers for building the page's form."""
    def crop(k):
        c = CROPS[k]
        return {"key": k, "name": c.name, "buff": c.buff, "size": c.size,
                "has_code": bool(c.code)}
    return {"version": VERSION,
            "singles": [crop(k) for k in SINGLE_KEYS],
            "bigs": [crop(k) for k in BIG_KEYS],
            "buffs": [{"key": b, "name": BUFF_NAMES[b]} for b in BUFFS],
            "fertilisers": [{"key": k, "name": v} for k, v in FERTILISERS.items()],
            "crop_choices": [{"key": k, "name": v} for k, v in CROP_CHOICES.items()],
            "cooking_main": list(COOKING_MAIN)}


def decode_summary(code):
    """What the page needs to pre-fill its form from a planner code."""
    garden, layout = decode(code)
    cand = set(garden.candidates)
    shape = "/".join("".join("#" if (r, c) in cand else "." for c in range(garden.cols))
                     for r in range(garden.rows))
    counts = {}
    for k, _ in layout.big:
        counts[k] = counts.get(k, 0) + 1
    return {"shape": shape, "plots": len(cand), "big": counts,
            "level": level_in(layout.suffix), "star_seeds": star_seeds_in(layout.suffix)}

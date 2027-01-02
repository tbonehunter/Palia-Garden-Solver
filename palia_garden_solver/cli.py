# cli.py - Command-line flags and the question-and-answer mode
"""
Two text front ends on the same service: flags for one-line scripted runs,
and a question mode that walks the player through every option. Run with
`py main.py --ask` for questions, or `py main.py --help` for the flags.
"""
from __future__ import annotations

import argparse
import threading

from crops import (BIG_KEYS, BUFF_NAMES, BUFFS, COOKING_MAIN, CROP_CHOICES, CROPS,
                   FERT_BUFF, FERTILISERS, SINGLE_KEYS)
from errors import InputError
from geometry import MAX_PLOTS, compact_shape, garden_from_shape
from options import (DEFAULT_TIME, Options, big_counts_text, buff_list, crop_choice_text,
                     crop_key, crop_list)
from planner_code import decode, level_in, planner_link, star_seeds_in
from service import check, solve


# --------------------------------------------------------------------------
# Printing results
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


USE_TEXT = {"raw": "sell raw", "preserve": "Preserve Jar", "seed": "Seed Collector"}


def print_legend(layout, uses=None):
    """Crops used; with `uses`, also how to process each (star quality)."""
    used = sorted(set(layout.grid.values()), key=lambda k: (CROPS[k].buff, k))
    counts = {k: sum(1 for v in layout.grid.values() if v == k) for k in used}
    for k in used:
        c = CROPS[k]
        n = counts[k] // (c.size * c.size)
        use = f"  -> {USE_TEXT[uses[k]]}" if uses and k in uses else ""
        print(f"  {k:>2} = {c.name:<20} {c.buff:<8} x{n}{use}")


def print_coverage(r):
    print("\nBuff coverage:")
    for b in BUFFS:
        got, total, _ = r.report[b]
        print(f"  {b:<8} {got}/{total} tiles ({100 * got // total}%)")
    if r.touching:
        print("  Identical crops touching:",
              ", ".join(f"r{a[0]+1}c{a[1]+1}/r{b[0]+1}c{b[1]+1}" for a, b in r.touching))


def print_check(r):
    print("\nLayout:\n"); print_grid(r.layout); print(); print_legend(r.layout)
    print_coverage(r)
    for b in r.shown:
        got, total, gaps = r.report[b]
        if gaps:
            print(f"  {len(gaps)} crop{'s' if len(gaps) != 1 else ''} without {b} "
                  f"({total - got} tiles):")
        for gap in gaps:
            print(f"    {gap}")


def fill_text(letter, count):
    """e.g. 'Needs 23 Harvest Boost for 100% Harvest Boost'."""
    buff = FERT_BUFF[letter]
    goal = f"100% {BUFF_NAMES[buff]}" if buff else "every crop"
    if not count:
        return f"No {FERTILISERS[letter]} needed: the crops already give {goal}"
    return f"Needs {count} {FERTILISERS[letter]} for {goal}"


def ranking_label(goal, value, crop_choice):
    """A results line in the player's terms rather than the solver's."""
    if goal in BUFF_NAMES:
        return f"{BUFF_NAMES[goal]} tiles: {value}"
    if goal == "crops present":
        return f"Different crops in the garden: {value}"
    if goal == "cooking balance":
        return f"Fewest of any main cooking crop: {value}"
    return f"Crop choice: {CROP_CHOICES[crop_choice].split(':')[0]}"


def print_solution(r):
    print(f"\nSolved in {r.seconds:.0f}s" + (" (stopped early)" if r.status == "STOPPED" else "")
          + "\n")
    show_uses = r.crop_choice in ("preserves", "seeds", "best")
    print_grid(r.layout); print(); print_legend(r.layout, r.uses if show_uses else None)
    print(f"\nSingle-tile crops: about {r.value:,.0f} gold per day")
    print_coverage(r)
    print("\nRanking results:")
    for name, value, proven in r.ranking:
        print(f"  {ranking_label(name, value, r.crop_choice):<42} "
              f"{'best possible' if proven else 'best found (not proven)'}")
    if r.missing:
        print(f"\nNo room for: {', '.join(r.missing)} (the garden is too small "
              "for every crop alongside the buffs).")
    if r.fill:
        print(f"\n{fill_text(r.fill, r.fill_count)} (shown in the planner code).")
    print("\nPlanner code:" if r.code else "\nPlanner code: not available")
    print(r.code or r.note)
    if r.code:
        print("\nOpen it in the Garden Planner (click, or paste into a browser):")
        print(planner_link(r.code))
    if r.code and r.note:
        print(f"Note: {r.note}")
    print("\nTip: in the planner, swapping a crop for another with the same buff keeps every")
    print("buff, as long as the new crop doesn't end up touching another of its own kind.")


def run(o):
    """Do the job the options describe and print the result."""
    if o.check:
        print_check(check(o))
        return
    print(f"\nSearching (up to {o.time:.0f} seconds)... "
          "press Ctrl+C to stop early and keep the best so far.")
    print_solution(solve_stoppable(o))


def solve_stoppable(o):
    """Solve in a worker thread so Ctrl+C can stop the search politely."""
    stop, box = threading.Event(), {}

    def work():
        try:
            box["result"] = solve(o, stop=stop)
        except InputError as e:
            box["error"] = e

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    try:
        while worker.is_alive():
            worker.join(0.2)
    except KeyboardInterrupt:
        print("\nStopping...")
        stop.set()
        worker.join()
    if "error" in box:
        raise box["error"]
    return box["result"]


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
        try:
            n = int(text)
        except ValueError:
            raise InputError("Enter a whole number.") from None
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
    o.plots = ask("How many 3x3 soil plots do you have", whole_number(1, MAX_PLOTS))
    print("\nDraw the layout with one character per plot: '#' = plot, '.' = empty,")
    print("'/' = start the next row. Examples:")
    print("  ###/###/###   a 3x3 square of 9 plots")
    print("  ##/##/##/###  9 plots: three rows of 2, then a row of 3")
    print("  #.#/###       5 plots: a U shape")
    print(f"Press Enter for the most compact shape ({compact_shape(o.plots)}), usually the best.")

    def convert(text):
        if not text:
            return compact_shape(o.plots)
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
    print("\nWhen several crops give the same buff, which should the solver favor?")
    for key, text in CROP_CHOICES.items():
        print(f"  {key:<10} {text.split(': ', 1)[1]}")
    names = ", ".join(CROPS[k].name.lower() for k in COOKING_MAIN)
    print(f"  (The main cooking crops are {names}.)")
    o.crop_choice = ask("Crop choice", crop_choice_text, default="gold")


def ask_output(o, start):
    print_heading("Output")
    for letter, name in FERTILISERS.items():
        print(f"  {letter} = {name}")
    print("The planner code can show fertiliser on every crop that needs it for 100%")
    print("coverage of one buff (Speedy Gro goes on every crop). Enter for none.")
    o.fill = ask("Fertiliser letter",
                 lambda t: crop_key(t, list(FERTILISERS)) if t else "", default="")
    print("\nYour Gardening skill level and whether you plant star seeds set how many")
    print("crops come up star quality, which changes what each crop is worth.")
    default = level_in(start.suffix) if start else None
    o.level = ask("Gardening skill level (Enter to skip)",
                  lambda t: whole_number(1, 100)(t) if t else None,
                  default="" if default is None else default)
    o.star_seeds = ask("Do you plant star seeds", yes_no,
                       default="y" if star_seeds_in(start.suffix if start else "") else "n")
    print("\nMore time can find a better layout; small gardens finish sooner.")
    print("Most gardens finish well before the limit; the extra time helps the")
    print("hardest ones, such as large gardens with several trees and bushes.")
    o.time = ask("Maximum solver time in seconds", whole_number(10, 3600), default=int(o.time))


def print_summary(o):
    print_heading("Summary")
    if o.code:
        print("  Start from:     planner code"
              + (" (check only)" if o.check else
                 " (trees/bushes stay put)" if o.keep_big else " (trees/bushes move)"))
    else:
        print(f"  Plots:          {o.plots}, layout {o.shape}")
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
    print(f"  Crop choice:    {o.crop_choice}")
    print(f"  Fertiliser:     {FERTILISERS[o.fill] + ' where needed' if o.fill else 'none'}")
    print(f"  Gardening lvl:  {o.level if o.level else 'not set'}")
    print(f"  Star seeds:     {'no' if o.star_seeds is False else 'yes'}")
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
        prog="main.py",
        description="Generate a Palia garden starting layout. Run main.py with no "
                    "arguments for the browser page, or with --ask for questions.")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--code", help="planner v0.5 code to start from")
    src.add_argument("--shape", help="plot map, e.g. ###/#.#/### ('#' plot, '.' empty)")
    src.add_argument("--plots", type=int,
                     help="number of plots, in the most compact shape (9 = ###/###/###)")
    p.add_argument("--big", help="trees/bushes, e.g. A=2,B=1,Bt=1 (default: from --code)")
    p.add_argument("--keep-big", action="store_true", help="keep the code's trees/bushes in place")
    p.add_argument("--no-cross-joins", action="store_true",
                   help="keep each tree/bush inside one plot")
    p.add_argument("--require", default="", help="up to 2 buffs, e.g. water,weed")
    p.add_argument("--rank", default="", help="buffs to maximise in order, e.g. harvest,quality")
    p.add_argument("--exclude", default="", help="crops never to use, e.g. O,W")
    p.add_argument("--include", default="", help="crops to use at least once, e.g. Cr,Co")
    p.add_argument("--crops", default="gold", choices=list(CROP_CHOICES),
                   help="how to choose between crops with the same buff (default gold)")
    p.add_argument("--fill", default="",
                   help="fertiliser letter to place wherever needed for 100%% coverage, e.g. H")
    p.add_argument("--level", type=int, help="gardening skill level (sets star chance)")
    p.add_argument("--no-star-seeds", action="store_true",
                   help="you plant normal seeds, not star seeds")
    p.add_argument("--time", type=float, default=DEFAULT_TIME,
                   help=f"solver seconds (default {DEFAULT_TIME})")
    p.add_argument("--check", action="store_true", help="only report on the --code layout")
    a = p.parse_args(argv)
    required = buff_list(a.require, 2)
    shape_garden = garden_from_shape(a.shape) if a.shape else None
    include, exclude = crop_list(a.include, SINGLE_KEYS), crop_list(a.exclude, SINGLE_KEYS)
    clash = set(include) & set(exclude)
    if clash:
        raise InputError(f"{', '.join(sorted(clash))} can't be both excluded and included.")
    return Options(
        code=a.code or "", shape=a.shape or "",
        plots=a.plots or (shape_garden.n_plots if shape_garden else 0),
        big=big_counts_text(a.big) if a.big else None, keep_big=a.keep_big,
        cross_joins=not a.no_cross_joins, required=required,
        ranked=buff_list(a.rank, exclude=required),
        exclude=exclude, include=include,
        fill=crop_key(a.fill, list(FERTILISERS)) if a.fill else "",
        level=a.level, star_seeds=False if a.no_star_seeds else None,
        time=a.time, check=a.check, crop_choice=a.crops)




def main_cli(argv, ask_mode):
    """Entry point for the text front ends; returns a process exit code."""
    try:
        if ask_mode:
            interactive()
            input("\nPress Enter to close.")
        else:
            run(options_from_flags(argv))
    except InputError as e:
        print(f"\n{e}")
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.")
    return 0

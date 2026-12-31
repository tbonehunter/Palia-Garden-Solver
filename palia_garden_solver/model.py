# model.py - The CP-SAT model that designs a garden
"""
Builds one constraint model per job: where plots, trees and bushes go, which
single-tile crop fills each remaining tile, the buff rules, and a score per
buff (tiles that actually receive it). solve_ranked() then maximises the
ranked buffs in strict order.
"""
from __future__ import annotations

import threading
import time

from ortools.sat.python import cp_model

from crops import BUFFS, COOKING_MAIN, CROPS, NEED
from errors import InputError
from geometry import border, neighbours
from planner_code import Layout

TIDY_SECONDS = 5.0      # most time a tie-break step may take
MIN_STEP_SECONDS = 2.0  # least time any step gets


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
        # per tile, the tree/bush placements that would cover it: (key, var)
        self.cover_by = {t: [] for t in self.g.tiles}
        for key, cells, v in self.place:
            for t in cells:
                self.cover_by[t].append((key, v))
        self.cover = {t: [v for _, v in self.cover_by[t]] for t in self.g.tiles}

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

    def _big_givers_at(self, tile, buff, exclude=None):
        return [v for key, v in self.cover_by[tile] if CROPS[key].buff == buff and key != exclude]

    def _big_count(self, cells, buff, own):
        """Givers of `buff` along a tree or bush's edge, as the Garden Planner
        counts them: each edge tile holding a crop with that buff, single or
        part of another tree or bush, but not one of the same kind (`own`)."""
        return sum(v for n in border(cells, *self.dims)
                   for v in self._single_givers(n, buff) + self._big_givers_at(n, buff, own))

    def _big_crop_rules(self, required):
        for key, cells, v in self.place:
            need = NEED[CROPS[key].size]
            for b in required:
                self.m.Add(self._big_count(cells, b, key) >= need).OnlyEnforceIf(v)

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
            self.m.Add(self._big_count(cells, buff, key) >= NEED[CROPS[key].size]).OnlyEnforceIf(rb)
            terms.append(len(cells) * rb)
        return sum(terms)

    def require_crop(self, key):
        self.m.Add(sum(self.x[t, key] for t in self.g.tiles) >= 1)

    def spread(self):
        """How far the placed plots reach down and across (free layouts only).
        The symmetry rules already make the garden touch the top row and the
        left column, so this is the size of the garden's bounding box."""
        last_row = self.m.NewIntVar(0, self.g.rows - 1, "last_row")
        last_col = self.m.NewIntVar(0, self.g.cols - 1, "last_col")
        for (pr, pc), v in self.plot.items():
            self.m.Add(last_row >= pr).OnlyEnforceIf(v)
            self.m.Add(last_col >= pc).OnlyEnforceIf(v)
        return last_row + last_col

    def crop_count(self, key):
        return sum(self.x[t, key] for t in self.g.tiles)

    def crop_value(self, choice):
        """Total value of the single-tile crops for a crop choice, in tenths
        of gold per day ('cooking' uses gold to break its last ties)."""
        field = "preserves" if choice == "preserves" else "gold"
        return sum(int(round(10 * getattr(CROPS[k], field))) * self.x[t, k]
                   for t in self.g.tiles for k in self.singles)

    def crops_present(self):
        """Number of allowed single-tile crops with at least one tile."""
        present = []
        for k in self.singles:
            here = self.m.NewBoolVar(f"present_{k}")
            self.m.Add(self.crop_count(k) >= 1).OnlyEnforceIf(here)
            present.append(here)
        return sum(present)

    def cooking_balance(self):
        """The smallest count among the main cooking crops that are allowed."""
        main = [k for k in COOKING_MAIN if k in self.singles]
        fewest = self.m.NewIntVar(0, len(self.g.tiles), "fewest_cooking_crop")
        for k in main:
            self.m.Add(fewest <= self.crop_count(k))
        return fewest

    def goals(self, ranked, crop_choice):
        """The steps of a solve, in priority order: (name, expression, kind).
        kind is "main" for the player's priorities and "tidy" for tie-breaks."""
        steps = []
        if crop_choice == "cooking":
            steps.append(("crops present", self.crops_present(), "main"))
        steps += [(b, self.score[b], "main") for b in ranked]
        if crop_choice == "cooking":
            steps.append(("cooking balance", self.cooking_balance(), "tidy"))
        steps.append(("crop value", self.crop_value(crop_choice), "tidy"))
        return steps

    # --- solving ---------------------------------------------------------
    def solve_ranked(self, ranked, seconds, on_progress=None, stop=None,
                     crop_choice="gold"):
        """Lexicographic: each step is maximised in turn, then held while the
        later ones are worked on.

        Time goes mostly to the player's priorities: earlier steps get a
        larger share, tie-breaks a few seconds each, and time a step doesn't
        use rolls forward to the rest.

        on_progress(dict) is called whenever a better layout is found;
        setting the threading.Event `stop` ends the search early and keeps
        the best layout found so far. Returns (layout, results, status),
        status "OK", "STOPPED" or the solver's status when nothing was found.
        """
        goals = self.goals(ranked, crop_choice)
        mains = [g for g in goals if g[2] == "main"]
        weights = [2 * (len(mains) - mains.index(g)) if g[2] == "main" else 1
                   for g in goals]
        # In a free layout, every step also prefers a compact garden: the
        # spread is weighted below one point of the goal, so it only decides
        # between layouts that score the same and never costs a buffed tile.
        if self.g.fixed:
            spread, weight, max_spread = 0, 1, 0
        else:
            max_spread = self.g.rows + self.g.cols - 2
            spread, weight = self.spread(), max_spread + 1
        deadline = time.monotonic() + seconds
        results, best, stopped = [], None, False
        for step, (name, expr, kind) in enumerate(goals, 1):
            if stop is not None and stop.is_set():
                stopped = True
                break
            share = max(0.0, deadline - time.monotonic()) * weights[step - 1] / sum(weights[step - 1:])
            if kind == "tidy":
                share = min(share, TIDY_SECONDS)
            self.m.Maximize(expr * weight - spread)
            solver = cp_model.CpSolver()
            solver.parameters.max_time_in_seconds = max(MIN_STEP_SECONDS, share)
            solver.parameters.num_workers = 2
            cap = (9 * self.g.n_plots if name in BUFFS
                   else len(self.singles) if name == "crops present" else None)
            report = _ProgressReporter(name, step, len(goals), on_progress, expr,
                                       weight, max_spread, cap)
            with _StopWatcher(solver, stop) as watcher:
                status = solver.StatusName(solver.Solve(self.m, report))
            stopped = watcher.fired
            if status not in ("OPTIMAL", "FEASIBLE"):
                if best is None:
                    return None, results, "STOPPED" if stopped else status
                break
            value = int(solver.Value(expr))
            results.append((name, value, status == "OPTIMAL" and not stopped))
            best = self._read(solver)
            if stopped:
                break
            self.m.Add(expr >= value)
            self._hint(solver)
        if best is None:
            return None, results, "STOPPED"
        return best, results, "STOPPED" if stopped else "OK"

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


class _ProgressReporter(cp_model.CpSolverSolutionCallback):
    """Passes each better layout's score to an optional callback."""

    def __init__(self, goal, step, steps, callback, expr, weight, max_spread, cap):
        super().__init__()
        self.goal, self.step, self.steps, self.callback = goal, step, steps, callback
        self.expr = expr  # the goal itself, without the compactness tie-break
        self.weight, self.max_spread, self.cap = weight, max_spread, cap

    def on_solution_callback(self):
        if self.callback:
            self.callback({"goal": self.goal, "step": self.step, "steps": self.steps,
                           "best": int(self.Value(self.expr)),
                           "bound": self._bound(),
                           "elapsed": round(self.WallTime(), 1)})


    def _bound(self):
        """Highest the goal could still reach, as far as the solver knows.
        Its own bound is on goal*weight - spread, and is often loose early on,
        so it is capped at the garden's tile count for buffs."""
        bound = int((self.BestObjectiveBound() + self.max_spread) // self.weight)
        return bound if self.cap is None else min(bound, self.cap)


class _StopWatcher:
    """While a solve runs, stops it as soon as the stop event is set."""

    def __init__(self, solver, stop):
        self.solver, self.stop, self.fired = solver, stop, False
        self._done = threading.Event()
        self._thread = None

    def __enter__(self):
        if self.stop is not None:
            self._thread = threading.Thread(target=self._watch, daemon=True)
            self._thread.start()
        return self

    def _watch(self):
        while not self._done.is_set():
            if self.stop.wait(0.2):
                self.fired = True
                self.solver.StopSearch()
                return

    def __exit__(self, *exc):
        self._done.set()
        if self._thread:
            self._thread.join()
        return False

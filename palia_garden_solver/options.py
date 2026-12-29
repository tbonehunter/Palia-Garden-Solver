# options.py - The settings for one job, and the parsers that check them
"""
One Options record describes a job, whether it was filled in by the
question mode, command-line flags or the browser page. The parsers raise
InputError with a message fit to show the player.
"""
from __future__ import annotations

from dataclasses import dataclass

from crops import BIG_KEYS, BUFFS, CROP_CHOICES, CROPS, FERTILISERS, SINGLE_KEYS
from errors import InputError
from geometry import MAX_PLOTS, garden_from_shape

# Solver seconds by default. Most gardens finish well before this; the extra
# time helps the hardest requests (free layouts with trees) and slower PCs.
# The web version caps it with MAX_TIME in web_php/api.php.
DEFAULT_TIME = 120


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
    fill: str = ""            # fertiliser letter to place wherever it's needed for
                              # every crop to have its buff ("" = none)
    level: int | None = None  # gardening skill level for the planner (None = from code)
    time: float = DEFAULT_TIME  # solver seconds in total
    crop_choice: str = "gold"   # gold, preserves or cooking (see crops.CROP_CHOICES)
    check: bool = False       # only report on the code's layout

    def __post_init__(self):
        for name in ("required", "ranked", "exclude", "include"):
            if getattr(self, name) is None:
                setattr(self, name, [])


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


def crop_choice_text(text):
    choice = text.strip().lower()
    if choice not in CROP_CHOICES:
        raise InputError(f"Crop choice must be one of: {', '.join(CROP_CHOICES)}.")
    return choice


def big_counts_text(text):
    counts = {}
    for item in text.replace(" ", ",").split(","):
        if item.strip():
            k, _, n = item.partition("=")
            key = crop_key(k, BIG_KEYS)
            counts[key] = _number(n or 1, CROPS[key].name, 0, 25)
    return counts


def _number(value, label, low, high, allow_blank=False):
    if value in (None, ""):
        if allow_blank:
            return None
        raise InputError(f"Enter a number for {label}.")
    try:
        n = int(float(value))
    except (TypeError, ValueError, OverflowError):
        raise InputError(f"{label} must be a number.") from None
    if not low <= n <= high:
        raise InputError(f"{label} must be from {low} to {high}.")
    return n


def options_from_dict(d):
    """Options from the browser page's JSON. Every field is checked here, not
    trusted from the page, so a bad value gets a plain message back."""
    mode = d.get("mode", "new")  # new, check, keep, move
    o = Options()
    if mode in ("check", "keep", "move"):
        o.code = (d.get("code") or "").strip()
        if not o.code:
            raise InputError("Paste a planner code first.")
        o.check, o.keep_big = mode == "check", mode == "keep"
    else:
        o.plots = _number(d.get("plots"), "the number of plots", 1, MAX_PLOTS)
        o.shape = "" if d.get("auto_shape") else (d.get("shape") or "").strip()
        if not d.get("auto_shape") and not o.shape:
            raise InputError("Click the plot grid to draw your garden, or let the "
                             "solver choose the arrangement.")
        if o.shape:
            drawn = garden_from_shape(o.shape).n_plots
            if drawn != o.plots:
                raise InputError(f"The grid shows {drawn} plots, not {o.plots}.")
    o.required = buff_list(",".join(d.get("required") or []), 2)
    o.ranked = buff_list(",".join(d.get("ranked") or []), exclude=o.required)
    if o.check:
        return o
    if mode != "keep":
        o.big = {crop_key(k, BIG_KEYS): _number(n, CROPS[crop_key(k, BIG_KEYS)].name, 0, 25)
                 for k, n in (d.get("big") or {}).items() if str(n) not in ("", "0")}
    o.cross_joins = bool(d.get("cross_joins", True))
    o.exclude = crop_list(",".join(d.get("exclude") or []), SINGLE_KEYS)
    o.include = crop_list(",".join(d.get("include") or []), SINGLE_KEYS)
    clash = set(o.exclude) & set(o.include)
    if clash:
        raise InputError(f"{', '.join(sorted(clash))} can't be both excluded and included.")
    fill = (d.get("fill") or "").strip()
    o.fill = crop_key(fill, list(FERTILISERS)) if fill else ""
    o.level = _number(d.get("level"), "Gardening level", 1, 100, allow_blank=True)
    o.time = _number(d.get("time", DEFAULT_TIME), "the time limit", 10, 3600)
    o.crop_choice = crop_choice_text(d.get("crop_choice") or "gold")
    return o

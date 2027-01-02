# crops.py - Crop and fertiliser data for the Palia Garden Solver
"""
The game data the solver works from. Update this file after a game patch or
if the Palia Garden Planner changes its codes; nothing else should need to.

  code           the planner's letter code (None = unknown; such a crop is
                 left out unless included, and no planner code can be made)
  code_verified  seen in a real planner v0.5 code
  produce        growth and prices for single-tile crops (see Produce);
                 values.py turns these into gold per tile per day

The numbers match the Palia Garden Planner's crop data. Trees and bushes have
no produce here: the player chooses how many of those to plant, so their
value never decides between layouts.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Price:
    base: float           # normal quality
    star: float           # star quality


@dataclass(frozen=True)
class Produce:
    yield_base: int       # crops per harvest without Harvest Boost
    harvests: int         # harvests over the plant's life
    days: int             # days the plant occupies its tile
    raw: Price            # selling price of one crop
    preserve: Price | None  # one Preserve Jar of it (None = can't be preserved)
    seed: Price           # one seed (what the Seed Collector makes)
    crops_in: int         # crops per Seed Collector run
    seeds_out: int        # seeds per run


@dataclass(frozen=True)
class Crop:
    name: str
    buff: str             # water, weed, harvest, quality
    size: int             # 1, 2 or 3 tiles wide
    code: str | None
    code_verified: bool
    produce: Produce | None = None


def _p(yield_base, harvests, days, raw, preserve, seed, crops_in, seeds_out):
    return Produce(yield_base, harvests, days, Price(*raw),
                   Price(*preserve) if preserve else None, Price(*seed), crops_in, seeds_out)


CROPS = {
    "T":  Crop("Tomato",             "water",   1, "T",  True, _p(2, 4, 10, (23, 34), (34, 51), (40, 60), 3, 2)),
    "P":  Crop("Potato",             "water",   1, "P",  True, _p(2, 1, 5, (45, 67), (68, 102), (20, 30), 1, 4)),
    "Cb": Crop("Napa Cabbage",       "water",   1, "Cb", True, _p(2, 1, 6, (40, 60), (60, 90), (10, 15), 1, 6)),
    "Bk": Crop("Bok Choy",           "weed",    1, "Bk", True, _p(2, 1, 3, (30, 45), (45, 67), (15, 22), 1, 4)),
    "C":  Crop("Carrot",             "weed",    1, "C",  True, _p(2, 1, 3, (23, 34), (34, 51), (7, 10), 1, 4)),
    "O":  Crop("Onion",              "weed",    1, "O",  True, _p(2, 1, 4, (30, 45), (45, 67), (10, 15), 1, 4)),
    "R":  Crop("Rice",               "harvest", 1, "R",  True, _p(2, 1, 3, (27, 40), None, (11, 16), 1, 4)),
    "W":  Crop("Wheat",              "harvest", 1, "W",  True, _p(2, 1, 4, (33, 49), None, (12, 18), 1, 4)),
    "Cr": Crop("Corn",               "harvest", 1, "Cr", True, _p(2, 1, 5, (40, 60), (60, 90), (15, 22), 1, 4)),
    "Co": Crop("Cotton",             "quality", 1, "Co", True, _p(2, 1, 5, (45, 67), None, (20, 30), 1, 3)),
    "A":  Crop("Apple Tree",         "harvest", 3, "A",  True),
    "B":  Crop("Blueberry Bush",     "harvest", 2, "B",  True),
    "Bt": Crop("Batterfly Beans",    "harvest", 2, "Bt", True),
    "Pm": Crop("Rockhopper Pumpkin", "quality", 2, "Pm", True),
    "S":  Crop("Spicy Pepper",       "quality", 2, "S",  True),
}
BUFFS = ("water", "weed", "harvest", "quality")  # crop buffs in the game
BUFF_NAMES = {"water": "Water Retain", "weed": "Weed Block",
              "harvest": "Harvest Boost", "quality": "Quality Boost"}
# Planner fertiliser letters, confirmed against planner test codes.
FERTILISERS = {"H": "Harvest Boost", "Q": "Quality Up", "S": "Speedy Gro",
               "Y": "Hydrate Pro", "W": "Weed Block"}
# The buff each fertiliser gives; Speedy Gro matches no crop buff.
FERT_BUFF = {"H": "harvest", "Q": "quality", "S": None, "Y": "water", "W": "weed"}
NEED = {2: 2, 3: 3}  # givers a big crop needs, by size
PLANNER_PART = "N"   # planner marker for the other tiles of a big crop
CODE_TO_KEY = {c.code: k for k, c in CROPS.items() if c.code}

SINGLE_KEYS = [k for k, c in CROPS.items() if c.size == 1]
BIG_KEYS = [k for k, c in CROPS.items() if c.size > 1]

# Crop choice: how the solver picks between crops that give the same buffs.
CROP_CHOICES = {
    "gold": "Gold: favor crops that sell best raw",
    "preserves": "Preserves: favor crops worth most as preserves",
    "seeds": "Seeds: favor crops worth most turned into seeds",
    "best": "Best use: value each crop at its best of raw, preserves or seeds",
    "cooking": "Cooking: at least one of every crop, with the main cooking "
               "crops balanced",
}
# The crops most recipes call for; balanced evenly under the Cooking choice.
COOKING_MAIN = ("O", "P", "R", "W", "T", "C")

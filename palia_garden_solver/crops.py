# crops.py - Crop and fertiliser data for the Palia Garden Solver
"""
The game data the solver works from. Update this file after a game patch or
if the Palia Garden Planner changes its codes; nothing else should need to.

  code           the planner's letter code (None = unknown; such a crop is
                 left out unless included, and no planner code can be made)
  code_verified  seen in a real planner v0.5 code
  gold           gold per tile per day, sold raw, net of seed cost
  preserves      gold per tile per day, sold as preserves, net of seed cost
                 (crops that can't be preserved use their raw value)

The two values are base quality with no Harvest Boost, from the Palia wiki's
crop prices and growth times (the same data as the Crop profit sheet). They
only break ties between layouts with the same buffs; players fine-tune
crops in the planner. Trees and bushes have no values: the player chooses
how many of those to plant.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Crop:
    name: str
    buff: str             # water, weed, harvest, quality
    size: int             # 1, 2 or 3 tiles wide
    code: str | None
    code_verified: bool
    gold: float = 0.0
    preserves: float = 0.0


CROPS = {
    "T":  Crop("Tomato",             "water",   1, "T",  True, 10.4, 19.2),
    "P":  Crop("Potato",             "water",   1, "P",  True, 10.0, 19.2),
    "Cb": Crop("Napa Cabbage",       "water",   1, "Cb", True, 10.0, 16.7),
    "Bk": Crop("Bok Choy",           "weed",    1, "Bk", True, 10.0, 20.0),
    "C":  Crop("Carrot",             "weed",    1, "C",  True, 10.3, 17.7),
    "O":  Crop("Onion",              "weed",    1, "O",  True, 10.0, 17.5),
    "R":  Crop("Rice",               "harvest", 1, "R",  True, 10.3, 10.3),
    "W":  Crop("Wheat",              "harvest", 1, "W",  True, 10.2, 10.2),
    "Cr": Crop("Corn",               "harvest", 1, "Cr", True, 10.0, 18.0),
    "Co": Crop("Cotton",             "quality", 1, "Co", True, 10.0, 11.2),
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
    "cooking": "Cooking: at least one of every crop, with the main cooking "
               "crops balanced",
}
# The crops most recipes call for; balanced evenly under the Cooking choice.
COOKING_MAIN = ("O", "P", "R", "W", "T", "C")

# crops.py - Crop and fertiliser data for the Palia Garden Solver
"""
The game data the solver works from. Update this file after a game patch or
if the Palia Garden Planner changes its codes; nothing else should need to.

  code           the planner's letter code (None = unknown; such a crop is
                 left out unless included, and no planner code can be made)
  code_verified  seen in a real planner v0.5 code
  pref           tie-break preference among crops of the same buff (higher is
                 chosen first); roughly gold per tile per day. Not a profit
                 optimisation: players tune crops in the planner.
"""
from __future__ import annotations

from dataclasses import dataclass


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
BUFF_NAMES = {"water": "Water Retain", "weed": "Weed Block",
              "harvest": "Harvest Boost", "quality": "Quality Boost"}
# Planner fertiliser letters, confirmed against planner test codes.
FERTILISERS = {"H": "Harvest Boost", "Q": "Quality Up", "S": "Speedy Gro",
               "Y": "Hydrate Pro", "W": "Weed Block"}
NEED = {2: 2, 3: 3}  # givers a big crop needs, by size
PLANNER_PART = "N"   # planner marker for the other tiles of a big crop
CODE_TO_KEY = {c.code: k for k, c in CROPS.items() if c.code}


class InputError(ValueError):
    """Bad input from the user: shown as a message, never a traceback."""



SINGLE_KEYS = [k for k, c in CROPS.items() if c.size == 1]
BIG_KEYS = [k for k, c in CROPS.items() if c.size > 1]

# values.py - What a single-tile crop is worth, per tile per day
"""
Turns the game numbers in crops.py into gold per tile per day, the way the
Palia Garden Planner's harvest calculator works them out:

  - Harvest Boost adds half the base yield (rounded down) to every harvest.
  - Star chance is 25%, +25% with star seeds, +2% per gardening level, and
    +50% on a tile with Quality Boost, at most 100%.
  - One seed per plant is held back for replanting: a star seed with star
    seeds, a normal one without.

How each crop is used depends on the crop choice: sold raw ("gold" and
"cooking"), as preserves ("preserves"; crops that can't be preserved are sold
raw), through the Seed Collector ("seeds"), or at the best of the three
("best"), decided separately for star and normal quality.
"""
from __future__ import annotations

from crops import CROPS

USES = ("raw", "preserve", "seed")


def star_chance(level, star_seeds, quality_boost):
    """Chance that a crop comes up star quality (0 to 1)."""
    chance = 0.25 + (0.25 if star_seeds else 0) + 0.02 * (level or 0)
    return min(1.0, chance + (0.5 if quality_boost else 0))


def use_value(produce, use, star):
    """Gold from one crop used this way ("raw", "preserve" or "seed")."""
    if use == "preserve" and produce.preserve is not None:
        price = produce.preserve
    elif use == "seed":
        # crops_in crops make seeds_out seeds
        return produce.seeds_out * (produce.seed.star if star else produce.seed.base) / produce.crops_in
    else:
        price = produce.raw
    return price.star if star else price.base


def best_use(produce, star):
    """The most valuable use of one crop of this quality."""
    return max(USES, key=lambda u: (use_value(produce, u, star), u == "raw"))


def crop_use(produce, choice, star):
    """How a crop of this quality is used under a crop choice."""
    if choice == "best":
        return best_use(produce, star)
    if choice == "seeds":
        return "seed"
    if choice == "preserves" and produce.preserve is not None:
        return "preserve"
    return "raw"


def tile_value(key, choice, harvest_boost=False, quality_boost=False,
               level=0, star_seeds=True):
    """Gold per day from one tile of single-tile crop `key`."""
    p = CROPS[key].produce
    chance = star_chance(level, star_seeds, quality_boost)
    star = use_value(p, crop_use(p, choice, True), True)
    normal = use_value(p, crop_use(p, choice, False), False)
    per_crop = chance * star + (1 - chance) * normal
    crops = (p.yield_base + (p.yield_base // 2 if harvest_boost else 0)) * p.harvests
    # replanting: crops_in / seeds_out crops make the one seed needed
    replant = p.crops_in / p.seeds_out * (star if star_seeds else normal)
    return (crops * per_crop - replant) / p.days


def value_terms(key, choice, level=0, star_seeds=True):
    """A tile's value split for the solver, in tenths of gold per day:
    (plain, extra with Harvest Boost, extra with Quality Boost, extra with
    both). Both extras are never negative, and neither is the last: the gain
    from Harvest Boost is larger on crops more likely to be star quality."""
    def v(h, q):
        return tile_value(key, choice, h, q, level, star_seeds)
    plain = v(False, False)
    harvest = v(True, False) - plain
    quality = v(False, True) - plain
    both = v(True, True) - plain - harvest - quality
    return tuple(int(round(10 * x)) for x in (plain, max(0, harvest), max(0, quality), max(0, both)))

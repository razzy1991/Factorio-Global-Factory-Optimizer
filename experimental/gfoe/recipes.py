"""Nauvis solids from Factorio 2.1.23 base/prototypes/{recipe,entity/entities}.lua."""
from dataclasses import dataclass
from fractions import Fraction

from .rates import MachineConfig, belt_items_per_min

RAW = {"copper-ore", "iron-ore"}
SPEEDS = {
    "crafting": {"assembling-machine-1": Fraction(1, 2), "assembling-machine-2": Fraction(3, 4),
                 "assembling-machine-3": Fraction(5, 4)},
    "smelting": {"stone-furnace": 1, "steel-furnace": 2, "electric-furnace": 2},
}

# Ordinary transport belt, 0.03125 tiles per tick.
BELT = int(belt_items_per_min(Fraction(1, 32)))


@dataclass(frozen=True)
class Recipe:
    ingredients: dict[str, int]
    amount: int = 1
    seconds: Fraction = Fraction(1, 2)
    category: str = "crafting"


RECIPES = {
    "iron-plate": Recipe({"iron-ore": 1}, seconds=Fraction(16, 5), category="smelting"),
    "copper-plate": Recipe({"copper-ore": 1}, seconds=Fraction(16, 5), category="smelting"),
    "steel-plate": Recipe({"iron-plate": 5}, seconds=Fraction(16), category="smelting"),
    "iron-gear-wheel": Recipe({"iron-plate": 2}),
    "copper-cable": Recipe({"copper-plate": 1}, amount=2),
    "electronic-circuit": Recipe({"iron-plate": 1, "copper-cable": 3}),
    "transport-belt": Recipe({"iron-plate": 1, "iron-gear-wheel": 1}, amount=2),
    "inserter": Recipe({"electronic-circuit": 1, "iron-gear-wheel": 1, "iron-plate": 1}),
    "assembling-machine-1": Recipe({"electronic-circuit": 3, "iron-gear-wheel": 5, "iron-plate": 9}),
    "assembling-machine-2": Recipe({"steel-plate": 2, "electronic-circuit": 3,
                                    "iron-gear-wheel": 5, "assembling-machine-1": 1}),
    "automation-science-pack": Recipe({"copper-plate": 1, "iron-gear-wheel": 1}, seconds=Fraction(5)),
    "logistic-science-pack": Recipe({"inserter": 1, "transport-belt": 1}, seconds=Fraction(6)),
}


@dataclass(frozen=True)
class Source:
    kind: str                   # "built-in" or "snapshot"
    game_version: str
    sha256: str | None = None


@dataclass(frozen=True)
class Catalog:
    """Game values for one plan. Pass it on, so no plan mixes two sources."""
    recipes: dict               # product -> Recipe
    speeds: dict                # category -> machine -> crafting speed
    belts: dict                 # belt -> items/min
    source: Source
    advanced: Recipe | None = None  # Optional snapshot recipe for the opt-in module only.
    effects: dict | None = None  # Snapshot subset for rating installed machines.

    @property
    def raw(self):
        return RAW | {"plastic-bar"} if "advanced-circuit" in self.recipes else RAW

    @property
    def belt(self):
        return self.belts["transport-belt"]


BUILT_IN = Catalog(RECIPES, SPEEDS, {"transport-belt": BELT}, Source("built-in", "2.1.23"))


def machine_config(category, name, speeds=SPEEDS):
    if name not in speeds.get(category, {}):
        raise ValueError(f"No {category} machine named {name}")
    return MachineConfig(name, speeds[category][name])


def production_order(targets, recipes=RECIPES, raw=RAW):
    """Visit each product before *all* its ingredients, including shared ones."""
    path, finished = [], {}

    def visit(item):
        if item in finished:
            return
        if item in path:
            raise ValueError("Recipe cycle: " + " -> ".join(path[path.index(item):] + [item]))
        if item not in raw:
            if item not in recipes:
                raise ValueError(f"Unsupported recipe: {item}. Only listed solids are supported "
                                 "(no fluid or multi-output recipes).")
            path.append(item)
            for ingredient in recipes[item].ingredients:
                visit(ingredient)
            path.pop()
        finished[item] = None

    for item in sorted(targets):
        visit(item)
    return list(reversed(finished))

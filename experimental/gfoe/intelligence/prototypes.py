"""Game values for the analysis: a validated snapshot, or the planner's built-in tables."""
import json
from dataclasses import dataclass, field
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

from ..game_catalog import convert, read_snapshot, whole
from ..production_layouts import recipes_for
from ..rates import belt_items_per_min
from ..recipes import BUILT_IN


@lru_cache(maxsize=1)
def stock():
    """Entity types, sizes and beacon values the snapshot format does not carry."""
    return json.loads(Path(__file__).with_name("prototypes.json").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Product:
    name: str
    amount: Fraction | int          # expected per craft
    protected: Fraction | int = 0   # share that productivity never raises
    fluid: bool = False


@dataclass(frozen=True)
class RecipeSpec:
    """`seconds` lets rates.crafts_per_min read this like a planner recipe."""
    name: str
    seconds: Fraction | int
    ingredients: dict           # name -> amount per craft
    fluids: frozenset           # ingredient names that are fluids
    products: tuple
    categories: frozenset
    productivity: bool
    cap: Fraction | int


@dataclass(frozen=True)
class MachineSpec:
    speed: Fraction | int
    categories: frozenset
    slots: int | None = None
    productivity: Fraction | int = 0        # built in, such as a foundry's


def expected(row):
    """Expected amount per craft. Method: docs/RATE_CALCULATOR_EXTRACTION.md, fluid and multi-output recipes."""
    def number(key, default=0):
        return convert(row.get(key, default), f"{row['name']} {key}", False)

    n = number("amount") if "amount" in row else Fraction(number("amount_min") + number("amount_max")) / 2
    n += number("extra_count_fraction")
    n *= number("independent_probability", row.get("probability", 1))
    if "shared_probability" in row:
        share = row["shared_probability"]
        n *= convert(share["max"], "shared", False) - convert(share["min"], "shared", False)
    return Product(row["name"], n, min(n, number("ignored_by_productivity")), row["type"] == "fluid")


@dataclass(frozen=True)
class Prototypes:
    recipes: dict
    machines: dict
    modules: dict               # name -> effect -> value
    belts: dict                 # belt -> items/min
    source: dict
    placeable: frozenset = frozenset()
    unlocks: dict = field(default_factory=dict)     # recipe -> technologies

    @classmethod
    def from_catalog(cls, catalog=BUILT_IN):
        recipes = {name: RecipeSpec(name, r.seconds, dict(r.ingredients), frozenset({"sulfuric-acid"} & r.ingredients.keys()),
                                    (Product(name, r.amount),), frozenset({r.category}), False, 0)
                   for name, r in recipes_for(catalog).items()}
        machines = {name: MachineSpec(speed, frozenset({category, "crafting-with-fluid"} if category == "crafting"
                                                       and name != "assembling-machine-1" else {category}))
                    for category, names in catalog.speeds.items() for name, speed in names.items()}
        return cls(recipes, machines, {}, dict(catalog.belts),
                   dict(kind=catalog.source.kind, game_version=catalog.source.game_version, sha256=catalog.source.sha256))

    @classmethod
    def from_snapshot(cls, data, digest=None):
        recipes = {name: RecipeSpec(
            name, convert(r["energy"], f"{name} energy"),
            {i["name"]: convert(i["amount"], f"{name} {i['name']}") for i in r["ingredients"]},
            frozenset(i["name"] for i in r["ingredients"] if i["type"] == "fluid"),
            tuple(expected(p) for p in r["products"] if p["type"] in ("item", "fluid")), frozenset(r["categories"]),
            bool(r.get("allowed_effects", {}).get("productivity")),
            convert(r.get("maximum_productivity", 3), f"{name} maximum productivity", False))
            for name, r in data["recipes"].items()}
        machines, belts, unlocks = {}, {}, {}
        for name, e in data["entities"].items():
            if "crafting_speed" in e:
                base = e.get("effect_receiver", {}).get("base_effect", {}).get("productivity", 0)
                machines[name] = MachineSpec(convert(e["crafting_speed"], f"{name} speed"),
                                             frozenset(e["crafting_categories"]), e.get("module_slots"),
                                             convert(base, f"{name} base productivity", False))
            elif e["type"] == "transport-belt":
                belts[name] = whole(belt_items_per_min(convert(e["belt_speed"], f"{name} speed")))
        modules = {name: {k: signed(v) for k, v in row["module_effects"].items()}
                   for name, row in data["items"].items() if "module_effects" in row}
        for tech, row in sorted(data["technologies"].items()):
            for recipe in row["unlocks"]:
                unlocks.setdefault(recipe, []).append(tech)
        return cls(recipes, machines, modules, belts,
                   dict(kind="snapshot", game_version=data["game_version"], sha256=digest),
                   frozenset(n for n, row in data["items"].items() if row.get("place_result")), unlocks)

    @classmethod
    def load(cls, path):
        return cls.from_snapshot(*read_snapshot(path))

    def shape(self, name):
        """Prototype type, width and height facing north."""
        row = stock()["entities"].get(name)
        return (row[0], row[1] or 1, row[2] or 1) if row else (None, 1, 1)

    def reach(self, name):
        row = stock()["entities"].get(name, ())
        return row[3] if len(row) > 3 else 0

    def belt_rate(self, name):
        """Items/min of a belt, underground or splitter of the same tier."""
        tier = next((t for t in ("fast-", "express-", "turbo-") if name.startswith(t)), "")
        return self.belts.get(tier + "transport-belt")

    def places(self, item):
        return item in self.placeable or item in stock()["entities"]


def signed(value):
    return convert(value, "effect", False) if value >= 0 else -convert(-value, "effect", False)

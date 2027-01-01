"""Read an exported prototype snapshot into planner types and compare it with the built-in tables.

Loaded only when the player selects a snapshot. To compare: python -B -m experimental.gfoe.game_catalog SNAPSHOT
"""
import argparse
import hashlib
import math
import sys
from fractions import Fraction
from pathlib import Path

from .rates import belt_items_per_min
from .production_layouts import PREVIEW_RECIPES
from .recipes import BUILT_IN, RAW, RECIPES, SPEEDS, Catalog, Recipe, Source, production_order

ORDINARY = "transport-belt"


class CatalogError(ValueError):
    """The snapshot cannot be used. Nothing falls back to another source."""


def whole(number):
    return int(number) if number == int(number) else number


def convert(value, field, positive=True):
    """Exact number for a JSON one, by its shortest decimal. 3.2 is 16/5, without binary noise."""
    if type(value) not in (int, float) or not math.isfinite(value):
        raise CatalogError(f"{field} must be a finite number, not {value!r}")
    number = Fraction(repr(value))
    if number < 0 or positive and not number:
        raise CatalogError(f"{field} must be {'positive' if positive else 'nonnegative'}, not {value!r}")
    return whole(number)


def amount(row):
    number = convert(row["amount"], f"amount of {row['name']}")
    if type(number) is not int:
        raise CatalogError(f"needs a whole amount of {row['name']}, not {number}")
    return number


def read_recipe(name, row, machines):
    """One recipe the planner can represent exactly. Anything else is refused, never approximated."""
    template = PREVIEW_RECIPES[name] if name == "advanced-circuit" else RECIPES[name]
    category = template.category
    if len(row["products"]) != 1:
        raise CatalogError("does not have exactly one product")
    if any(r["type"] == "fluid" for r in row["ingredients"] + row["products"]):
        raise CatalogError("uses a fluid")
    product, = row["products"]
    if product["name"] != name:
        raise CatalogError(f"makes {product['name']}")
    if "amount" not in product:
        raise CatalogError("has no fixed amount")
    if product.get("extra_count_fraction"):
        raise CatalogError("can give extra products")
    shared = product.get("shared_probability", dict(min=0, max=1))
    if (product.get("probability", 1), product.get("independent_probability", 1), shared["min"], shared["max"]) != (1, 1, 0, 1):
        raise CatalogError("has a probability below 1")
    if row.get("surface_conditions"):
        raise CatalogError("has surface conditions")
    made = amount(product)
    used = {r["name"]: amount(r) for r in row["ingredients"]}
    if len(used) != len(row["ingredients"]):
        raise CatalogError("lists an ingredient twice")
    unknown = used.keys() - RAW - RECIPES.keys()
    if name == "advanced-circuit":
        unknown -= {"plastic-bar"}
    if unknown:
        raise CatalogError(f"needs {', '.join(sorted(unknown))}, which GFOE does not plan")
    unable = [m for m, able in machines[category].items() if not able & set(row["categories"])]
    if unable:
        raise CatalogError(f"cannot be made in {', '.join(unable)}")
    # Mixed belts and response text follow ingredient order. Keep the built-in order.
    order = [k for k in template.ingredients if k in used]
    return Recipe({k: used[k] for k in order + sorted(used.keys() - set(order))}, made,
                  convert(row["energy"], "energy"), category)


def read_snapshot(path):
    try:
        from experimental.game_data.reader import read
    except ModuleNotFoundError as error:
        if error.name != "jsonschema":
            raise
        raise CatalogError("Reading a snapshot needs the jsonschema package. Run: "
                           "python -m pip install -r experimental/game_data/requirements.txt") from None
    try:
        return read(path), hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except (OSError, ValueError) as error:
        raise CatalogError(f"Cannot use snapshot {path}: {error}") from error


def load(path):
    """The planner's products and machines from one snapshot, or every reason it does not qualify."""
    return from_snapshot(path, *read_snapshot(path))


def from_snapshot(path, data, digest):
    problems, recipes, speeds, machines, belts = [], {}, {}, {}, {}
    for category, names in SPEEDS.items():
        speeds[category], machines[category] = {}, {}
        for name in names:
            row = data["entities"].get(name, {})
            if "crafting_speed" not in row:
                problems.append(f"{name} is missing or is not a crafting machine")
                continue
            speeds[category][name] = convert(row["crafting_speed"], f"{name} speed")
            machines[category][name] = set(row["crafting_categories"])
    for name in RECIPES:
        if name not in data["recipes"]:
            problems.append(f"recipe {name} is missing")
            continue
        try:
            recipes[name] = read_recipe(name, data["recipes"][name], machines)
        except CatalogError as error:
            problems.append(f"recipe {name} {error}")
    for name, row in data["entities"].items():
        if row["type"] == "transport-belt":
            belts[name] = whole(belt_items_per_min(convert(row["belt_speed"], f"{name} speed")))
    if ORDINARY not in belts:
        problems.append(f"{ORDINARY} is missing")
    elif type(belts[ORDINARY]) is not int:
        problems.append(f"{ORDINARY} does not carry a whole number of items/min")
    if not problems:
        try:
            production_order(recipes, recipes)
        except ValueError as error:
            problems.append(str(error))
    if problems:
        raise CatalogError(f"Cannot use snapshot {path}: " + "; ".join(problems))
    advanced = None
    if "advanced-circuit" in data["recipes"]:
        try:
            advanced = read_recipe("advanced-circuit", data["recipes"]["advanced-circuit"], machines)
        except CatalogError:
            pass  # An unsupported optional recipe must not prevent ordinary planning.
    effects = dict(game_version=data["game_version"], technologies={},
                   recipes={k: data["recipes"][k] for k in recipes},
                   entities={m: data["entities"][m] for group in speeds.values() for m in group},
                   items={k: v for k, v in data["items"].items() if "module_effects" in v})
    if advanced:
        effects["recipes"]["advanced-circuit"] = data["recipes"]["advanced-circuit"]
    return Catalog(recipes, speeds, belts, Source("snapshot", data["game_version"], digest), advanced, effects)


def compare(catalog, base=BUILT_IN):
    """Differences in what the planner uses. Extra belts and the game version are not differences."""
    def show(value):
        return ", ".join(f"{n} {k}" for k, n in sorted(value.items())) if isinstance(value, dict) else value

    pairs = [(f"{name} {field}", getattr(recipe, field), getattr(catalog.recipes[name], field))
             for name, recipe in base.recipes.items() for field in ("ingredients", "amount", "seconds", "category")]
    pairs += [(f"{name} speed", speed, catalog.speeds[category][name])
              for category, names in base.speeds.items() for name, speed in names.items()]
    pairs.append((f"{ORDINARY} items/min", base.belts[ORDINARY], catalog.belts[ORDINARY]))
    return [f"{label}: {show(old)} built in, {show(new)} in the snapshot" for label, old, new in pairs if old != new]


def main(args=None):
    parser = argparse.ArgumentParser(description="Compare a snapshot with the built-in tables. Changes nothing.")
    parser.add_argument("snapshot", type=Path)
    path = parser.parse_args(args).snapshot
    try:
        catalog = load(path)
    except CatalogError as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Factorio {catalog.source.game_version}, SHA-256 {catalog.source.sha256}")
    differences = compare(catalog)
    print(f"Built-in tables are from {BUILT_IN.source.game_version}. " + (
        f"{len(differences)} differences:" if differences else
        f"All {len(RECIPES)} recipes, {sum(map(len, SPEEDS.values()))} machine speeds and the ordinary belt match."))
    for line in differences:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())

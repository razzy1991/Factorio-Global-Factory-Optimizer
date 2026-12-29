"""Read and validate GFOE runtime prototype snapshots. No planner dependencies."""
import json
import math
from pathlib import Path

from jsonschema import Draft202012Validator

FORMAT = "gfoe-game-data/1"
SCHEMA = json.loads(Path(__file__).with_name("schema.json").read_bytes())
VALIDATOR = Draft202012Validator(SCHEMA)


def validate(data):
    """Check the schema, numeric bounds and references within exported families."""
    error = next(VALIDATOR.iter_errors(data), None)
    if error:
        raise ValueError(f"{error.json_path}: {error.message}")
    if data["active_mods"]["base"] != data["game_version"]:
        raise ValueError("Game and base versions disagree")

    def reference(owner, table, name):
        if name not in data[table]:
            raise ValueError(f"{owner}: unknown {table} entry {name!r}")

    def materials(owner, rows):
        for row in rows:
            reference(owner, row["type"] + "s", row["name"])
            if "amount_min" in row and row["amount_min"] > row["amount_max"]:
                raise ValueError(f"{owner}: inverted amount range")
            interval = row.get("shared_probability")
            if interval and interval["min"] > interval["max"]:
                raise ValueError(f"{owner}: inverted shared probability")

    for group in ("recipes", "entities"):
        for name, row in data[group].items():
            for condition in row.get("surface_conditions", []):
                reference(name, "surface_properties", condition["property"])
                if condition["min"] > condition["max"]:
                    raise ValueError(f"{name}: inverted surface condition")
    for name, recipe in data["recipes"].items():
        materials(name, recipe["ingredients"])
        materials(name, recipe["products"])
    for name, entity in data["entities"].items():
        box = entity["collision_box"]
        if any(box["left_top"][axis] > box["right_bottom"][axis] for axis in ("x", "y")):
            raise ValueError(f"{name}: inverted collision box")
        if "fixed_recipe" in entity:
            reference(name, "recipes", entity["fixed_recipe"])
        mining = entity.get("mining", {})
        materials(name, mining.get("products", []))
        if "required_fluid" in mining:
            reference(name, "fluids", mining["required_fluid"])
    for name, tech in data["technologies"].items():
        for prereq in tech["prerequisites"]:
            reference(name, "technologies", prereq)
        for recipe in tech["unlocks"]:
            reference(name, "recipes", recipe)
    for name, location in data["locations"].items():
        for prop in location.get("surface_properties", {}):
            reference(name, "surface_properties", prop)


def serialize(data):
    """Stable UTF-8 JSON. Retain order within ingredient and product arrays."""
    validate(data)
    return (json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False,
                       separators=(",", ":")) + "\n").encode("utf-8")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate key: {key}")
        result[key] = value
    return result


def _finite(token):
    value = float(token)
    if not math.isfinite(value):
        raise ValueError(f"Non-finite number: {token}")
    return value


def read(path):
    data = json.loads(Path(path).read_bytes(), object_pairs_hook=_unique,
                      parse_constant=_finite, parse_float=_finite)
    validate(data)
    return data


def unstacked_items_per_second(belt):
    """Derived ceiling for one straight, fully compressed two-lane belt."""
    if belt["type"] != "transport-belt":
        raise ValueError("Expected a transport-belt prototype")
    return belt["belt_speed"] * 60 * 8

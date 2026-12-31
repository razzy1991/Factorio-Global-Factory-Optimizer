"""Tile envelopes, without placement or collision claims."""
from collections import Counter

# Keep the pinned bank check restricted to its original dimensions.
BANK_SIZES = {"stone-furnace": (2, 2), "splitter": (2, 1)}


def oriented(size, direction):
    return size[::-1] if direction in (4, 12) else size


# Common rectangular footprints from base 2.1.25 prototypes/entity.
# The same names in older games are estimates. Curved rails and vehicles
# need more than a cardinal tile envelope.
BASE = {
    **BANK_SIZES,
    **{prefix + name: size for prefix in ("", "fast-", "express-")
       for name, size in (("transport-belt", (1, 1)), ("underground-belt", (1, 1)),
                          ("splitter", BANK_SIZES["splitter"]))},
    **{name: size for size, names in (
        ((1, 1), "small-electric-pole medium-electric-pole small-lamp pipe pipe-to-ground heat-pipe "
                 "wooden-chest iron-chest steel-chest active-provider-chest passive-provider-chest "
                 "storage-chest buffer-chest requester-chest constant-combinator inserter fast-inserter "
                 "burner-inserter long-handed-inserter bulk-inserter stone-wall"),
        ((1, 2), "pump arithmetic-combinator decider-combinator selector-combinator"),
        ((2, 2), "steel-furnace big-electric-pole accumulator substation burner-mining-drill gun-turret "
                 "laser-turret train-stop"),
        ((3, 2), "boiler heat-exchanger"),
        ((3, 3), "assembling-machine-1 assembling-machine-2 assembling-machine-3 electric-furnace solar-panel "
                 "storage-tank pumpjack beacon chemical-plant centrifuge radar lab electric-mining-drill"),
        ((3, 5), "steam-engine steam-turbine"),
        ((4, 4), "roboport"),
        ((5, 5), "nuclear-reactor oil-refinery"),
        ((9, 9), "rocket-silo"),
    ) for name in names.split()},
}

# Nominal straight rail envelope only. Rails use custom collision geometry.
ESTIMATES = {
    **{name: (2, 2) for name in ("straight-rail", "legacy-straight-rail", "elevated-straight-rail")},
    **{name: (1, 1) for name in ("stack-inserter", "stack-filter-inserter", "filter-inserter",
                                 "rail-signal", "rail-chain-signal", "turbo-transport-belt", "turbo-underground-belt")},
    **{"logistic-chest-" + name: (1, 1) for name in
       ("active-provider", "passive-provider", "requester", "buffer", "storage")},
    "turbo-splitter": BANK_SIZES["splitter"],
}


def geometry(bp, major, prototypes):
    """Return a summary and separate renderer rows. Inputs have validated positions."""
    entities, tiles, warnings = [], [], []
    unknown, estimated = set(), set()
    if major not in (1, 2):
        warnings.append("Missing or unsupported version. Assuming 2.x directions.")
    for e in bp.get("entities", []):
        name, point = e["name"], e["position"]
        direction = e.get("direction", 0)
        if type(direction) is not int or not 0 <= direction < (8 if major == 1 else 16):
            raise ValueError(f"Invalid direction for {name}")
        if major == 1:
            direction *= 2
        size = BASE.get(name, ESTIMATES.get(name))
        prototype = prototypes.get(name)
        if prototype:
            size = prototype["tile_width"], prototype["tile_height"]
        if not size or not all(size):
            unknown.add(name)
            size, confidence = (1, 1), "unknown"
        elif (major != 2 or direction % 4 or "orientation" in e or name.endswith("rail")
              or (name in ESTIMATES and not prototype)):
            estimated.add(name)
            confidence = "estimated"
        else:
            confidence = "verified"
        w, h = oriented(size, direction)
        row = dict(name=name, id=e["entity_number"], x=point["x"], y=point["y"],
                   width=w, height=h, direction=direction, confidence=confidence)
        if "recipe" in e:
            if isinstance(e["recipe"], str):
                row["recipe"] = e["recipe"]
            else:
                warnings.append(f"Unrecognized recipe on entity {row['id']}. Kept in original.")
        entities.append(row)
    for tile in bp.get("tiles", []):
        point = tile["position"]
        tiles.append(dict(name=tile["name"], x=point["x"] + .5, y=point["y"] + .5, width=1, height=1))
    rows = entities + tiles
    if not rows:
        warnings.append("No entities or tiles to preview.")
    if unknown:
        warnings.append("Unknown footprint, shown as 1×1: " + ", ".join(sorted(unknown)))
    if estimated:
        warnings.append("Estimated footprint: " + ", ".join(sorted(estimated)))
    left = min((e["x"] - e["width"]/2 for e in rows), default=0)
    top = min((e["y"] - e["height"]/2 for e in rows), default=0)
    right = max((e["x"] + e["width"]/2 for e in rows), default=0)
    bottom = max((e["y"] + e["height"]/2 for e in rows), default=0)
    for e in rows:
        e["x"] -= left
        e["y"] -= top
    summary = dict(box=[left, top, right, bottom], width=right-left, height=bottom-top,
                   confidence="estimated" if unknown or estimated or not rows else "verified",
                   entity_count=len(entities), tile_count=len(tiles), warnings=warnings,
                   entity_types=Counter(e["name"] for e in entities),
                   recipes=Counter(e["recipe"] for e in entities if "recipe" in e))
    return summary, dict(entities=entities, tiles=tiles)

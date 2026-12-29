"""Reduce the two local railway replays to read-only economic and occupancy inputs."""
import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

MAPS = {
    "user": "bridge/factory-bridge-v0.15.1/exports/nauvis-2538765433-t17738166-2/map.json",
    "imported": "map.json",
}
LAYERS = ("structures", "entity_ghosts", "rails", "rail_signals", "rail_supports",
          "rolling_stock", "train_stops", "rocks", "cliffs")
RADIUS = 256


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


class Mask:
    """One bit per free tile. Unknown, unscanned and out-of-window start closed."""

    def __init__(self, bounds=(-RADIUS, -RADIUS, RADIUS, RADIUS)):
        self.bounds = bounds
        self.rows = [0] * (bounds[3] - bounds[1])

    def paint(self, box, free=False):
        x, y, r, b = box
        x0, y0, x1, y1 = self.bounds
        left = max(x0, math.floor(x))
        right = min(x1, math.ceil(r))
        if left >= right:
            return
        mask = ((1 << (right - left)) - 1) << (left - x0)
        for j in range(max(y0, math.floor(y)), min(y1, math.ceil(b))):
            i = j - y0
            self.rows[i] = self.rows[i] | mask if free else self.rows[i] & ~mask

    def count(self):
        return sum(row.bit_count() for row in self.rows)


def pad(box, margin):
    x, y, r, b = box
    return [x - margin, y - margin, r + margin, b + margin]


def occupancy(m, preview, plan):
    mask = Mask()
    lo, hi = m["bounds"]["left_top"], m["bounds"]["right_bottom"]
    for chunk in m["generated_chunks"]:
        x, y = chunk["x"] * 32, chunk["y"] * 32
        mask.paint([max(x, lo["x"]), max(y, lo["y"]),
                    min(x + 32, hi["x"]), min(y + 32, hi["y"])], True)
    counts = {"generated": mask.count()}
    for t in m["water_runs"]:
        mask.paint([t["x"], t["y"], t["x"] + t["n"], t["y"] + 1])
    for cell in m["tree_cells"]:
        x, y = cell["x"], cell["y"]
        mask.paint([x, y, x + m["cell_size"], y + m["cell_size"]])
    for key, margin in [("resources", .5), ("enemy_spawners", 8)]:
        for e in m[key]:
            mask.paint(pad([e["x"], e["y"]] * 2, margin))
    for key in ("cliffs", "rocks"):
        for e in m[key]:
            mask.paint(e["box"])
    counts["after_terrain"] = mask.count()
    for key in LAYERS[:-2]:
        for e in m[key]:
            mask.paint(pad(e["box"], 1))
            if e.get("secondary_box"):
                mask.paint(pad(e["secondary_box"], 1))
            if key == "rails" or "rail" in e.get("ghost_name", ""):
                mask.paint(pad([e["x"], e["y"]] * 2, 6))
    for key in ("zones", "protected_zones"):
        for z in m.get(key, []):
            mask.paint(z["box"] if isinstance(z, dict) else z)
    counts["after_factory"] = mask.count()
    # A hypothetical fixed overlay. Never turn preview tracks into existing assets.
    for site in preview["sites"]:
        for box in site["boxes"]:
            mask.paint(pad(box, 1))
    for e in plan["entities"]:
        p = e["position"]
        mask.paint(pad([p["x"], p["y"]] * 2, 6 if "rail" in e["name"] else 2))
    counts["after_proposal"] = mask.count()
    return {"radius": RADIUS, "tile_counts": counts, "free_hex": [hex(r)[2:] for r in mask.rows]}


def ports(plan):
    entities = {e["id"]: e for e in plan["entities"]}
    require(len(entities) == len(plan["entities"]), "Duplicate entity ID")
    groups = {}
    for port in plan["stationPorts"]:
        e = entities[port["entityId"]]
        p = e["position"]
        station = port["station"]
        require(port["position"] == [p["x"], p["y"]] and e["name"] == "transport-belt"
                and port["kind"] == ("input" if station.startswith("load:") else "output"),
                "Invalid station port")
        group = groups.setdefault(station, {})
        require(port["wagon"] not in group, "Duplicate wagon port")
        group[port["wagon"]] = port["position"]
    require(all(set(w) == {1, 2, 3, 4} for w in groups.values()), "Expected four wagon ports")
    return {s: [w[i] for i in range(1, 5)] for s, w in groups.items()}


def center(points):
    return [sum(axis) / len(points) for axis in zip(*points)]


def terrain_layers(m, preview, plan):
    """Recover natural obstacles separately, leaving every other exclusion intact."""
    clean = dict(m, tree_cells=[], rocks=[], cliffs=[])
    rows = occupancy(clean, preview, plan)["free_hex"]
    size = m["cell_size"]
    trees = [[c["x"], c["y"], c["x"] + size, c["y"] + size] for c in m["tree_cells"]]
    layers = {"tree_cells": trees, **{k: [e["box"] for e in m[k]] for k in ("rocks", "cliffs")}}
    return {"free_hex": rows, "obstacles": {
        k: [b for b in boxes if max(b[:2]) < RADIUS and min(b[2:]) > -RADIUS]
        for k, boxes in layers.items()}}


def supply(m, plan, preview, points):
    endpoints = ports(plan)
    tiles = {(e["name"], e["x"], e["y"]): e["amount"] for e in m["resources"]}
    result = {}
    used = set()
    for route in preview["routes"]:
        ore = route["resource"]
        if ore not in ("iron-ore", "copper-ore"):
            continue
        key, station = route["id"], route["destinationId"]
        require(station == "district:" + ore and route["result"]["status"] == "found"
                and route["result"]["stationConnections"] == "connected", "Incomplete service")
        patch = [(ore, x, y) for x, y in points[key]]
        require(patch and len(set(patch)) == len(patch) and used.isdisjoint(patch),
                "Duplicate or empty source")
        used.update(patch)
        load = center(endpoints["load:" + key])
        unload = center(endpoints[station])
        centroid = center(points[key])
        item = result.setdefault(ore, {"outputs": endpoints[station], "patches": []})
        item["patches"].append({
            "id": key, "tiles": len(patch), "stock": sum(tiles[t] for t in patch),
            "centroid": [round(v, 3) for v in centroid], "loader": load,
            "haul": math.ceil(math.dist(centroid, load) + math.dist(load, unload)),
        })
    require(len(result) == 2, "Both materials required")
    return result


def extract(root, name, *, expected=None, inputs=None):
    hashes = {}

    def read(filename):
        raw = (root / filename).read_bytes()
        hashes[filename] = hashlib.sha256(raw).hexdigest()
        if expected is not None:
            require(hashes[filename] == expected.get(filename), f"Input hash mismatch: {root / filename}")
        data = json.loads(raw)
        if inputs is not None:
            inputs[filename] = data
        return data

    m = read(MAPS[name])
    plan = read(f"runs/{name}152.json")
    preview = read(f"runs/preview152-{name}.json")
    points = dict(read(f"runs/patches152-{name}.json"))
    bp = read("smelter-blueprint-catalog.json")["blueprints"][0]
    require(m["format_version"] == 2 and m["surface"] == "nauvis" and m["water_runs"],
            "Expected a Nauvis Format 2 replay with exact water runs")
    dataset = m["dataset_id"] + "-" + hashes[MAPS[name]]
    require(plan["format"] == "railway-construction-plan" and plan["version"] == 1
            and plan["release"] == "0.15.2" and plan["scope"] == "all"
            and plan["seed"] == m["seed"] and plan["surface"] == m["surface"]
            and preview["dataset"] == plan["dataset"] == dataset, "Mismatched replay")
    require(bp["index"] == 0 and bp["bounds"] == {"width": 11, "height": 55}
            and bp["entity_counts"]["stone-furnace"] == 48 and bp["entity_count"] == 348
            and {p["direction"]: p["at"] for p in bp["port_candidates"]}
            == {"in": [6.5, 55], "out": [5.5, 55]}, "Changed catalog profile")
    layers = terrain_layers(m, preview, plan)
    return {
        "format": "gfoe-replay-1", "dataset": dataset, "sources_sha256": hashes,
        "seed": m["seed"], "tick": m["tick"], "surface": m["surface"],
        "reference": [m["center"][k] for k in ("x", "y")],
        "observations": {k: len(m[k]) for k in (*LAYERS, "generated_chunks", "resources")},
        "furnaces": dict(Counter(e["name"] for e in m["structures"] if e["type"] == "furnace")),
        "proposal": {"entities": len(plan["entities"]), "warnings": plan["validation"]["warnings"],
                     "services_by_component": preview["junctionReport"]["components"]},
        "supply": supply(m, plan, preview, points),
        "window": occupancy(m, preview, plan),
    }, layers


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("railway_root", type=Path)
    parser.add_argument("output", type=Path, help="Directory for new derived fixtures")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for name in MAPS:
        fixture, layers = extract(args.railway_root, name)
        path = args.output / f"{name}.json"
        if path.exists():
            require(json.loads(path.read_bytes()) == fixture, "Base fixture differs")
        else:
            with path.open("xb") as out:
                out.write((json.dumps(fixture, indent=2) + "\n").encode())
        layers["dataset"] = fixture["dataset"]
        with (args.output / f"{name}.terrain.json").open("xb") as out:
            out.write((json.dumps(layers, separators=(",", ":")) + "\n").encode())
        print(name, {k: len(v) for k, v in layers["obstacles"].items()})

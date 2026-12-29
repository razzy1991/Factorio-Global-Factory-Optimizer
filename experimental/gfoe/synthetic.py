"""Hand-written stand-in captures for tests. Invented data, not derived from any real map.

build() writes a tiny railway replay for "user" and "imported", then runs the real
extract() over it to produce the data files that World and load_inputs read.

Layout in tiles, x right and y down, reference point at (0, 0):
  wagon outputs  iron x -7.5..-4.5, copper x 4.5..7.5, both at y -90.5
  ore patches    far west (iron) and far east (copper, coal)
  trees, rocks   scattered every 16 tiles around the middle, free to remove
  cliffs         two small boxes east of the middle
"""
import hashlib
import json

from .extract import MAPS, extract
from .integrate import SEEDS

# service id -> resource, patch top left tile, loader position, ore in each of its 4 tiles
PATCHES = {
    "user": {
        "iron-near": ("iron-ore", (-100, -100), (-92.5, -99.5), 60000),
        "iron-far": ("iron-ore", (-150, 20), (-142.5, 20.5), 15000),
        "copper": ("copper-ore", (100, -100), (92.5, -99.5), 60000),
        "coal": ("coal", (120, 80), (112.5, 80.5), 25000),
    },
    "imported": {
        "iron-near": ("iron-ore", (-100, -100), (-92.5, -99.5), 1200000),
        "copper": ("copper-ore", (100, -100), (92.5, -99.5), 600000),
        "coal": ("coal", (120, 80), (112.5, 80.5), 25000),
    },
}
# Each inner list is one disconnected rail component.
COMPONENTS = {
    "user": [["iron-near", "iron-far"], ["copper", "coal"]],
    "imported": [["iron-near"], ["copper"], ["coal"]],
}
UNLOAD_X = {"iron-ore": -7.5, "copper-ore": 4.5, "coal": -1.5}
UNLOAD_Y = {"iron-ore": -90.5, "copper-ore": -90.5, "coal": -150.5}
CATALOG = {"blueprints": [{
    "index": 0, "label": "synthetic 48 furnace column", "bounds": {"width": 11, "height": 55},
    "entity_counts": {"stone-furnace": 48, "inserter": 96, "small-lamp": 4},
    "entity_count": 348,
    "port_candidates": [{"direction": "in", "at": [6.5, 55]}, {"direction": "out", "at": [5.5, 55]}],
}]}


def box(x, y, w=1, h=1):
    return [x, y, x + w, y + h]


def capture(name):
    """The raw map: everything open inside generated chunks except what is listed."""
    resources = []
    for resource, (x, y), _, amount in PATCHES[name].values():
        resources += [{"name": resource, "x": x + i + .5, "y": y + .5, "amount": amount}
                      for i in range(4)]
    scatter = [(x, y) for x in range(-60, 61, 16) for y in range(-84, 61, 16)]
    return {
        "format_version": 2, "surface": "nauvis", "seed": SEEDS[name], "tick": 1000,
        "dataset_id": "synthetic-" + name, "center": {"x": 0, "y": 0},
        "bounds": {"left_top": {"x": -192, "y": -192}, "right_bottom": {"x": 192, "y": 192}},
        "generated_chunks": [{"x": x, "y": y} for x in range(-6, 6) for y in range(-6, 6)],
        "water_runs": [{"x": -100, "y": 150, "n": 40}],
        "cell_size": 4, "tree_cells": [{"x": x, "y": y} for x, y in scatter],
        "rocks": [{"box": box(x + 8, y + 11)} for x, y in scatter],
        "cliffs": [{"box": box(100, 20, 4, 4)}, {"box": box(100, 40, 4, 4)}],
        "resources": resources, "enemy_spawners": [],
        "structures": [{"type": "furnace", "name": "stone-furnace", "box": box(170, 170, 2, 2)}],
        "entity_ghosts": [], "rails": [], "rail_signals": [], "rail_supports": [],
        "rolling_stock": [], "train_stops": [], "zones": [], "protected_zones": [],
    }


def stations(name):
    """Plan entities, station ports and preview sites for every loader and unloader."""
    entities, ports, sites = [], [], {}
    component = {s: i for i, members in enumerate(COMPONENTS[name], 1) for s in members}

    def add(station, resource, service, x, y):
        kind = "input" if station.startswith("load:") else "output"
        cid = component[service]
        rows = []
        for wagon in range(1, 5):
            position = [x + wagon - 1, y]
            entity = len(entities) + 1
            # An input belt points into the station, opposite its port's facing.
            entities.append({"id": entity, "name": "transport-belt", "group": station,
                             "component": cid, "direction": 0 if kind == "input" else 8,
                             "position": {"x": position[0], "y": position[1]}})
            port = {"entityId": entity, "position": position, "kind": kind,
                    "facing": 8, "wagon": wagon}
            ports.append(dict(port, station=station))
            rows.append(dict(port))
        stop = {"position": [x - 2, y - 4], "direction": 4}
        entities.append({"id": len(entities) + 1, "name": "train-stop", "station": station,
                         "component": cid, "direction": 4,
                         "position": {"x": stop["position"][0], "y": stop["position"][1]}})
        sites[station] = {"id": station, "stop": stop, "topology": "terminal",
                          "boxes": [box(x - 4, y - 8, 10, 6)], "ports": rows}

    for service, (resource, _, loader, _) in PATCHES[name].items():
        add("load:" + service, resource, service, *loader)
        destination = "district:" + resource
        if destination not in sites:
            add(destination, resource, service, UNLOAD_X[resource], UNLOAD_Y[resource])
    return entities, ports, sites


def railway(name, dataset):
    """Construction plan, preview and patch tiles for one map."""
    entities, ports, sites = stations(name)
    for x in (-180.5, 180.5):
        entities.append({"id": len(entities) + 1, "name": "straight-rail", "direction": 0,
                         "position": {"x": x, "y": 150.5}})
        entities.append({"id": len(entities) + 1, "name": "rail-signal", "direction": 0,
                         "position": {"x": x, "y": 154.5}})
    routes = [{"id": s, "resource": p[0], "destinationId": "district:" + p[0],
               "result": {"status": "found", "stationConnections": "connected"}}
              for s, p in PATCHES[name].items()]
    components = []
    for cid, members in enumerate(COMPONENTS[name], 1):
        owned = [{"id": s, "source": "load:" + s, "destination": "district:" + PATCHES[name][s][0]}
                 for s in members]
        components.append({"id": cid, "services": members, "routes": owned, "stations": sorted(
            {r[k] for r in owned for k in ("source", "destination")})})
    plan = {"format": "railway-construction-plan", "version": 1, "release": "0.15.2",
            "scope": "all", "seed": SEEDS[name], "surface": "nauvis", "dataset": dataset,
            "entities": entities, "stationPorts": ports, "components": components,
            "validation": {"warnings": ["synthetic fixture"]}}
    preview = {"dataset": dataset, "sites": list(sites.values()), "routes": routes,
               "junctionReport": {"components": COMPONENTS[name]}}
    points = [[s, [[x + i + .5, y + .5] for i in range(4)]]
              for s, (_, (x, y), _, _) in PATCHES[name].items()]
    return plan, preview, points


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(value, indent=1).encode()
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def build(folder):
    """Return (root, data): a synthetic railway directory and its derived fixtures."""
    root, data = folder / "railway", folder / "data"
    write(root / "smelter-blueprint-catalog.json", CATALOG)
    for name in MAPS:
        raw = capture(name)
        dataset = raw["dataset_id"] + "-" + write(root / MAPS[name], raw)
        plan, preview, points = railway(name, dataset)
        plan_hash = write(root / f"runs/{name}152.json", plan)
        write(root / f"runs/preview152-{name}.json", preview)
        write(root / f"runs/patches152-{name}.json", points)
        write(root / "results" / f"traversal152-{name}.json", {
            "planSha256": plan_hash, "entities": len(plan["entities"]), "game": "synthetic",
            "signals": sum(e["name"] == "rail-signal" for e in plan["entities"]),
            "journeys": [{"from": "load:" + r["id"], "to": r["destinationId"],
                          "arrival": 100, "returned": 200} for r in preview["routes"]]})
        fixture, layers = extract(root, name)
        write(data / f"{name}.json", fixture)
        write(data / f"{name}.terrain.json", dict(layers, dataset=fixture["dataset"]))
    return root, data

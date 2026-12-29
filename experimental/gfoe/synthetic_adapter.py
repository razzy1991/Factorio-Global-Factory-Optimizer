"""Scripted stand-in for physical.cjs, for tests without the pinned releases.

It speaks the same line protocol but checks no real rail geometry or smelter
layout. Tests that use it cover GFOE's side of the exchange only. Its one argument
is JSON: "envelopes" (boxes the fitter rejects) and "cliff_rails" (service ->
rail key that is blocked unless cliff removal is on).
"""
import json
import math
import sys

# Per turn: inlet, outlet and coal offsets inside a module, then the face normal.
FACES = (((6.5, 55), (5.5, 55), (8.5, 55), (0, 1)),
         ((0, 6.5), (0, 5.5), (0, 8.5), (-1, 0)),
         ((4.5, 0), (5.5, 0), (2.5, 0), (0, -1)),
         ((55, 4.5), (55, 5.5), (55, 2.5), (1, 0)))
DIRECTION = {(0, -1): 0, (1, 0): 4, (0, 1): 8, (-1, 0): 12}


def overlaps(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def fit(bank, config):
    x, y, turn = bank["x"], bank["y"], bank["turn"]
    slots = bank["built"] + bank["spare"]
    w, h = (55, 13*slots - 2) if turn % 2 else (13*slots - 2, 55)
    outline = [x, y, x + w, y + h]
    for envelope in config.get("envelopes", []):
        if overlaps(outline, envelope):
            return {"conflict": "railway envelope", "box": outline, "envelope": envelope}
    modules = []
    for i in range(slots):
        left, top = (x, y + 13*i) if turn % 2 else (x + 13*i, y)
        mw, mh = (55, 11) if turn % 2 else (11, 55)
        *offsets, normal = FACES[turn]
        ports = [{"kind": kind, "position": [left + dx, top + dy], "normal": list(normal)}
                 for kind, (dx, dy) in zip(("in", "out", "coal"), offsets)]
        modules.append({"box": [left, top, left + mw, top + mh], "ports": ports,
                        "reserved": i >= bank["built"]})
    return {"box": outline, "modules": modules}


def export(banks):
    """348 one-tile entities per module, with real belts behind the inlet and outlet."""
    entities = []
    for i, bank in enumerate(banks, 1):
        for j, module in enumerate(fit(bank, {})["modules"][:bank["built"]], 1):
            belts = {}
            for port in module["ports"][:2]:
                (px, py), (dx, dy) = port["position"], port["normal"]
                direction = DIRECTION[dx, dy]
                if port["kind"] == "in":
                    direction = (direction + 8) % 16
                belts[math.floor(px - dx/2), math.floor(py - dy/2)] = direction
            left, top, right, bottom = module["box"]
            free = ((x, y) for y in range(top, bottom) for x in range(left, right)
                    if (x, y) not in belts)
            tiles = list(belts.items()) + [(next(free), 0) for _ in range(348 - len(belts))]
            for (x, y), direction in tiles:
                entities.append({"id": len(entities) + 1, "group": f"D{i}-M{j}",
                                 "name": "transport-belt" if (x, y) in belts else "synthetic-filler",
                                 "direction": direction, "position": {"x": x + .5, "y": y + .5}})
    return {"construction": {"entities": entities, "wires": []},
            "blueprint": {"blueprint": {"entities": list(entities), "wires": []}},
            "rates": [{"rate": 15}, {"rate": 15}]}


def rail_audit(plan, preview, config, cliffs):
    access = {}
    for port in plan["stationPorts"]:
        x, y = port["position"]
        dx, dy = [(0, -1), (1, 0), (0, 1), (-1, 0)][port["facing"] // 4]
        access[str(port["entityId"])] = {
            "box": [x + dx - .5, y + dy - .5, x + dx + .5, y + dy + .5], "conflicts": []}
    on_cliff = {s: rail for s, rail in config.get("cliff_rails", {}).items()
                if any(r["id"] == s for r in preview["routes"])}
    blocked = {} if cliffs else on_cliff
    return {"audit_errors": [], "geometry_errors": [], "rail_count": 2,
            "signal_count": sum(e["name"] == "rail-signal" for e in plan["entities"]),
            "blocked_rails": {rail: ["cliffs"] for rail in blocked.values()},
            "station_conflicts": {}, "signal_conflicts": [], "port_access": access,
            "clearance": {"trees": [], "rocks": [],
                          "cliffs": list(on_cliff.values()) if cliffs else []},
            "services": {r["id"]: {"forward": 1, "return": 1, "blocked_rails":
                         [blocked[r["id"]]] if r["id"] in blocked else []}
                         for r in preview["routes"]}}


def main():
    config = json.loads(sys.argv[1])
    for number, line in enumerate(sys.stdin):
        request = json.loads(line)
        if not number:
            answer = rail_audit(request["plan"], request["preview"], config, request["cliffs"])
        elif "banks" in request:
            answer = export(request["banks"])
        else:
            answer = fit(request, config)
        print(json.dumps(answer), flush=True)


if __name__ == "__main__":
    main()

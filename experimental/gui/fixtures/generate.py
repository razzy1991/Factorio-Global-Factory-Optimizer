"""Regenerate the synthetic demo fixtures. Not part of the running GUI.

    python -B -m experimental.gui.fixtures.generate      (from the repository root)

The map is invented. Rates and districts come from the real v0.1 production planner and district
planner, joined by the small adapter below. Placements come from a simple first-fit scan, NOT from
the GFOE backend. Every file carries "_demo": true.
"""
import json
import math
from fractions import Fraction
from pathlib import Path

from experimental.districts.planner import plan_districts
from experimental.gfoe.production import plan as plan_production

HERE = Path(__file__).parent
SCIENCE = {"automation-science-pack", "logistic-science-pack"}
MALL = {"transport-belt", "inserter", "assembling-machine-1", "assembling-machine-2"}
SIZES = {"stone-furnace": [2, 2], "steel-furnace": [2, 2]}
W, H = 384, 256                                     # demo map, centred on the origin


def box(x, y, w, h):
    return [x + 0.1, y + 0.1, x + w - 0.1, y + h - 0.1]


def entity(name, x, y, w, h):
    return {"name": name, "x": x + w / 2, "y": y + h / 2, "box": box(x, y, w, h)}


def patch(name, cx, cy, rx, ry, rich):
    for y in range(cy - ry, cy + ry):
        for x in range(cx - rx, cx + rx):
            d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 + 0.12 * math.sin(x * 0.7) * math.cos(y * 0.9)
            if d < 1:
                yield {"name": name, "x": x + 0.5, "y": y + 0.5, "amount": int(rich * (1.1 - d)) + 50}


def demo_map():
    left, top = -W // 2, -H // 2
    # Two corner chunks are left out, so unknown land is visible.
    chunks = [{"x": x, "y": y} for y in range(top // 32, -top // 32) for x in range(left // 32, -left // 32)
              if (x, y) not in ((5, -4), (5, -3))]
    water = []
    for y in range(40, 112):
        half = int(34 * math.sqrt(max(0, 1 - ((y - 76) / 36) ** 2)) + 4 * math.sin(y / 5))
        if half > 0:
            water.append({"x": -150 - half, "y": y, "n": 2 * half, "name": "water"})
    resources = [*patch("iron-ore", -140, -80, 26, 20, 9000), *patch("copper-ore", -78, -92, 20, 15, 7000),
                 *patch("coal", 40, 96, 18, 13, 5000), *patch("stone", 96, 100, 12, 9, 3000)]
    trees = [{"x": x * 8, "y": y * 8, "n": 1 + (x * y) % 5} for x in range(-24, 24) for y in range(-16, 16)
             if math.sin(x * 0.55) + math.cos(y * 0.8 + x * 0.2) > 1.25 and not (-13 < x < 8 and -4 < y < 5)]
    cliffs = [entity("cliff", 60 + 4 * i, -112 + 3 * i, 4, 3) for i in range(16) if i not in (6, 7)]
    rocks = [entity("big-rock", x, y, 3, 2) for x, y in ((-30, -70), (12, 70), (130, 40), (-100, 30), (150, 80))]
    built = [entity("stone-furnace", -86 + 3 * i, -30 + 5 * j, 2, 2) for i in range(12) for j in range(2)]
    built += [entity("transport-belt", x, y, 1, 1) for x in range(-90, -48) for y in (-27, -23)]
    built += [entity("assembling-machine-2", -84 + 5 * i, -12, 3, 3) for i in range(5)]
    built += [entity("inserter", -83 + 5 * i, -13, 1, 1) for i in range(5)]
    built += [entity("medium-electric-pole", x, -17, 1, 1) for x in range(-86, -48, 9)]
    rails = [entity("straight-rail", x, 22, 2, 2) for x in range(-190, 190, 2)]
    return {
        "_demo": True, "dataset_id": "synthetic-demo", "format_version": 2, "surface": "nauvis", "cell_size": 8,
        "bounds": {"left_top": {"x": left, "y": top}, "right_bottom": {"x": -left, "y": -top}},
        "generated_chunks": chunks, "water_runs": water, "resources": resources, "tree_cells": trees,
        "cliffs": cliffs, "rocks": rocks, "structures": built, "rails": rails,
        "rail_signals": [entity("rail-signal", x, 25, 1, 1) for x in range(-160, 190, 64)],
        "rail_supports": {}, "rolling_stock": {}, "enemy_spawners": {},
        "train_stops": [entity("train-stop", -60, 20, 2, 2)],
        "entity_ghosts": [entity("entity-ghost", -58 + 5 * i, -12, 3, 3) for i in range(1, 3)],
        "zones": [[-96, -36, -40, -4]],
    }


STRUCTURES = ("structures", "rails", "rail_signals", "rail_supports", "rolling_stock", "train_stops",
              "entity_ghosts", "enemy_spawners")


def normalize(raw):
    """The MapResult described in the shared API contract."""
    lo, hi = raw["bounds"]["left_top"], raw["bounds"]["right_bottom"]

    def rect(b, **extra):
        x, y = max(lo["x"], math.floor(b[0])), max(lo["y"], math.floor(b[1]))
        r, d = min(hi["x"], math.ceil(b[2])), min(hi["y"], math.ceil(b[3]))
        return [dict(x=x, y=y, width=r - x, height=d - y, **extra)] if r > x and d > y else []

    def rows(key):
        return raw.get(key) or []

    def boxed(e):
        yield e.get("box") or [math.floor(e["x"]), math.floor(e["y"]), math.floor(e["x"]) + 1, math.floor(e["y"]) + 1]
        if e.get("secondary_box"):
            yield e["secondary_box"][:4]

    cell = raw.get("cell_size", 8)
    terrain = [r for c in rows("generated_chunks") for r in
               rect([c["x"] * 32, c["y"] * 32, c["x"] * 32 + 32, c["y"] * 32 + 32], kind="generated")]
    terrain += [r for w in rows("water_runs") for r in rect([w["x"], w["y"], w["x"] + w["n"], w["y"] + 1], kind="water")]
    terrain += [r for t in rows("tree_cells") for r in rect([t["x"], t["y"], t["x"] + cell, t["y"] + cell], kind="tree")]
    for key, kind in (("cliffs", "cliff"), ("rocks", "rock")):
        terrain += [r for e in rows(key) for b in boxed(e) for r in rect(b, kind=kind)]
    structures = [r for key in STRUCTURES for e in rows(key) for b in boxed(e)
                  for r in rect(b, kind=key, name=e.get("name", key))]
    structures += [r for z in rows("zones") for r in rect(z, kind="reserved", name="zones")]
    return {
        "bounds": {"min_x": lo["x"], "min_y": lo["y"], "max_x": hi["x"], "max_y": hi["y"]}, "terrain": terrain,
        "resources": [{"x": math.floor(r["x"]), "y": math.floor(r["y"]), "name": r["name"], "amount": r.get("amount")}
                      for r in rows("resources")],
        "structures": structures,
    }


def district_input(production):
    """New machines only. Reused idle output becomes an outside supply."""
    steps, supplies = [], {}
    for item, row in production["required"]["products"].items():
        used, new, need = (Fraction(row[k]) for k in ("surplus_used", "operating", "required"))
        if used:
            supplies[item] = float(used)
        if new:
            category = ("processing" if "furnace" in row["machine"] else "science" if item in SCIENCE
                        else "mall" if item in MALL and item in production["targets"] else "manufacturing")
            steps.append({
                "id": item, "recipe": item, "category": category, "machine": row["machine"],
                "machine_size": SIZES.get(row["machine"], [3, 3]), "machines": float(new / Fraction(row["per_machine"])),
                "inputs": {k: float(Fraction(v) * new / need) for k, v in row["inputs"].items()},
                "outputs": {item: float(new)}})
    for item, row in production["required"]["raw"].items():
        supplies[item] = float(min(Fraction(row["required"]), Fraction(row["limit"])))
    # Inputs of reused production are drawn from new production too.
    for item, row in production["required"]["products"].items():
        used, need = Fraction(row["surplus_used"]), Fraction(row["required"])
        for k, v in row["inputs"].items():
            if used:
                supplies.setdefault("_reused", {})
                supplies["_reused"][k] = supplies["_reused"].get(k, 0) + float(Fraction(v) * used / need)
    extra = supplies.pop("_reused", {})
    targets = {k: float(Fraction(v["requested"])) for k, v in production["targets"].items()}
    for item, value in extra.items():
        targets[item] = targets.get(item, 0) + value
    return {"format": "gfoe-production-plan-provisional-1", "name": "demo", "steps": steps,
            "targets": targets, "supplies": supplies}


def blocked_tiles(norm):
    taken = set()
    for r in [*norm["structures"], *(t for t in norm["terrain"] if t["kind"] in ("water", "cliff"))]:
        taken.update((x, y) for x in range(r["x"] - 1, r["x"] + r["width"] + 1)
                     for y in range(r["y"] - 1, r["y"] + r["height"] + 1))
    taken.update((r["x"], r["y"]) for r in norm["resources"])
    return taken


def first_fit(norm, sizes, skip=()):
    taken = blocked_tiles(norm)
    known = {(t["x"] // 32, t["y"] // 32) for t in norm["terrain"] if t["kind"] == "generated"}
    b, rows = norm["bounds"], []
    for id, (w, h) in sizes:
        spot = None
        if id not in skip:
            spots = ((x, y) for y in range(b["min_y"] + 4, b["max_y"] - h - 3, 4)
                     for x in range(-40, b["max_x"] - w - 3, 4))
            spot = next((s for s in spots if all(
                (x, y) not in taken and (x // 32, y // 32) in known
                for x in range(s[0], s[0] + w) for y in range(s[1], s[1] + h))), None)
        if spot:
            taken.update((x, y) for x in range(spot[0] - 4, spot[0] + w + 4) for y in range(spot[1] - 4, spot[1] + h + 4))
        rows.append(dict(id=id, status="placed" if spot else skip[id] if id in skip else "unplaced",
                         footprint_source="estimate", x=spot and spot[0], y=spot and spot[1],
                         width=w if spot else None, height=h if spot else None))
    return rows


def rename(districts):
    """Kind plus a 1-based ordinal in sorted order, as in the contract."""
    names, seen = {}, {}
    for d in sorted(districts["districts"], key=lambda d: (d["kind"], d["id"])):
        seen[d["kind"]] = seen.get(d["kind"], 0) + 1
        names[d["id"]] = f"{d['kind']}-{seen[d['kind']]}"
    for d in districts["districts"]:
        d["id"] = names[d["id"]]
        for m in d["modules"]:
            head, _, tail = m["id"].partition("/")
            m["id"] = f"{names.get(head, head)}/{tail}"
    for link in districts["links"]:
        link["from"], link["to"] = names.get(link["from"], link["from"]), names.get(link["to"], link["to"])
    for c in districts["decisions"]:
        c["districts"] = [names[n] for n in c["districts"]]
    districts["districts"].sort(key=lambda d: d["id"])


def demo_plan(norm, request, skip=()):
    production = json.loads(json.dumps(plan_production(request), default=str))
    districts = plan_districts(district_input(production))
    rename(districts)
    districts["shortages"] = {k: v["deficit"] for k, v in production["targets"].items() if v["deficit"] != "0"}
    districts["reused"] = {
        item: {"output": row["surplus_used"], "inputs": {
            k: str(Fraction(v) * Fraction(row["surplus_used"]) / Fraction(row["required"]))
            for k, v in row["inputs"].items()}}
        for item, row in production["required"]["products"].items() if row["surplus_used"] != "0"}
    rows = first_fit(norm, [(d["id"], d["size"]) for d in districts["districts"]], skip)
    missing = [r for r in rows if r["status"] != "placed"]
    warnings = ["Demo data. This synthetic plan did not come from the GFOE backend.",
                "Footprints are estimates. No route or construction-ready layout is included."]
    warnings += [f"{r['id']}: no site was selected in the bounded search. This does not prove that none exists."
                 if r["status"] == "unplaced" else
                 f"{r['id']}: no eligible land for the estimated footprint." for r in missing]
    status = "infeasible" if not production["feasible"] else "partial" if missing else "complete"
    result = {"_demo": True, "version": "0.1", "status": status, "production": production,
              "districts": districts, "placements": rows, "warnings": warnings}
    if status == "infeasible":
        result["error"] = {"code": "infeasible", "message": "Requested production exceeds the declared limits."}
    return result


def request(targets, raw, **extra):
    return dict({"targets": targets, "machines": {"crafting": "assembling-machine-2", "smelting": "steel-furnace"},
                 "headroom": "1/4", "installed": {"electronic-circuit": 30}, "committed": {"electronic-circuit": 10},
                 "raw_limits": raw}, **extra)


def main():
    raw = demo_map()
    norm = normalize(raw)
    science = {"automation-science-pack": 60, "logistic-science-pack": 60}
    everything = dict(science, inserter=30, **{"assembling-machine-2": 4, "electronic-circuit": 120})
    plans = {
        "complete": demo_plan(norm, request(science, {"iron-ore": 900, "copper-ore": 400})),
        "partial": demo_plan(norm, request(everything, {"iron-ore": 2400, "copper-ore": 1200}),
                             skip={"mall-1": "unplaced", "processing-1": "blocked"}),
        "infeasible": demo_plan(norm, request(science, {"iron-ore": 280, "copper-ore": 70},
                                              machine_caps={"copper-plate": 2})),
    }
    for name, value in plans.items():
        assert value["status"] == name, (name, value["status"], value["placements"])
    broken = json.loads(json.dumps(plans["complete"]))
    broken["placements"][0]["width"] = "wide"
    files = {
        "map-export": raw, "map-result": dict({"_demo": True}, **norm),
        **{f"plan-{k}": v for k, v in plans.items()}, "plan-malformed": broken,
        "error-400": {"_demo": True, "error": {"code": "invalid_input", "message":
                                               "Demo error: committed exceeds installed for electronic-circuit"}},
        "error-500": {"_demo": True, "error": {"code": "internal_error", "message": "Demo error: unexpected failure"}},
    }
    for name, value in files.items():
        text = json.dumps(value, separators=(",", ":"), allow_nan=False)
        (HERE / f"{name}.json").write_text(text + "\n", encoding="utf-8", newline="\n")
        print(f"{name}.json {len(text) // 1024} KiB", value.get("status", ""),
              [(p["id"], p["status"], p["x"], p["y"], p["width"], p["height"]) for p in value.get("placements", [])])


if __name__ == "__main__":
    main()

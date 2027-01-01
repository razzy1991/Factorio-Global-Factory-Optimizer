"""Replay belt routing without the private blueprint catalog. Synthetic maps only.

The planner sizes a checked plate bank from public dimensions but draws and connects it only with the
pinned blueprint. This stand-in keeps the site and the bank's two port positions, which are all that
routing reads, over an invented drawing labelled schematic. It never yields a validated bank.

    python -B -m experimental.gui.fixtures.standin --port 8865      serve the API with stand-in banks
    python -B -m experimental.gui.fixtures.standin --plans FOLDER   write plans for tests/bench-belts.mjs
    python -B -m experimental.gui.fixtures.standin --reference      rewrite tests/belt-reference.json
"""
import argparse
import json
from pathlib import Path
from unittest.mock import patch

from experimental.districts.planner import ACCESS
from experimental.gfoe import api, entities
from experimental.gfoe.bench_engine import REFERENCE, ask
from experimental.gfoe.blueprints import DEFAULT_PATH, BlueprintCatalog

FIXTURES = Path(__file__).parent


def tile(x, y, direction):
    return dict(name="transport-belt", x=ACCESS + x + .5, y=ACCESS + y + .5, direction=direction)


def standin(district, site, game, real=entities.preview):
    layout = real(district, site, game)
    if site.get("catalog", {}).get("index") != 0 or "ports" in layout:
        return layout
    # Output along the middle lane to the west. The inlet beside it turns down into the lower lane.
    for e in layout["entities"]:
        if e["name"] == "transport-belt":
            e["direction"] = 12 if e["y"] == ACCESS + 5.5 else 4
    layout["entities"] = [e for e in layout["entities"] if (e["x"], e["y"]) != (ACCESS + .5, ACCESS + 10.5)]
    layout["entities"] += [tile(0, 6, 4), *(tile(1, y, 8) for y in range(6, 10))]
    layout["ports"] = [dict(kind=kind, medium="belt", items=[row["item"] for row in flows],
                            position=[ACCESS, ACCESS + offset], normal=[-1, 0])
                       for kind, flows, offset in (("in", district["inputs"], 6.5), ("out", district["outputs"], 5.5))]
    return layout


def requests():
    sample = json.loads((FIXTURES / "map-export.json").read_text(encoding="utf-8"))
    sample.pop("_demo")
    asked = dict(machines=dict(crafting="assembling-machine-2", smelting="stone-furnace"))
    yield "6-reference", dict(map=sample, production_request=dict(asked, targets=REFERENCE))
    for count, scale in ((28, 5), (55, 10)):
        targets = {item: rate * scale for item, rate in REFERENCE.items()}
        yield f"{count}-open", dict(map=ask(REFERENCE, 2048, 300)["map"],
                                    production_request=dict(asked, targets=targets))


def reference():
    """What routing reads of the six-district plan on the sample map, nothing else."""
    data = dict(requests())["6-reference"]
    plan, world = api.engine_plan(data), api.normalize(data["map"])
    keys = ("id", "status", "x", "y", "width", "height", "orientation", "schematic", "catalog")
    sites = [dict({k: p[k] for k in keys if k in p},
                  layout={k: p["layout"][k] for k in ("ports", "separate") if k in p["layout"]})
             for p in plan["placements"]]
    districts = {k: plan["districts"][k] for k in ("links", "policy")}
    districts["districts"] = [{k: d[k] for k in ("id", "inputs", "outputs")} for d in plan["districts"]["districts"]]
    return dict(plan=dict(placements=sites, districts=districts, production=plan["production"]),
                map=dict(terrain=world["terrain"], structures=world["structures"],
                         resources=[dict(x=r["x"], y=r["y"]) for r in world["resources"]]))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=8865)
    parser.add_argument("--blueprint-catalog", type=Path, default=DEFAULT_PATH, help="Library file, new and temporary for tests")
    parser.add_argument("--plans", type=Path)
    parser.add_argument("--reference", action="store_true")
    args = parser.parse_args()
    with patch("experimental.gfoe.planning.preview", standin), \
            patch("experimental.gfoe.entities.blueprint", return_value=None):
        if args.reference:
            text = json.dumps(reference(), separators=(",", ":"))
            return (FIXTURES.parent / "tests/belt-reference.json").write_text(text + "\n", encoding="utf-8", newline="\n")
        if not args.plans:
            api.Handler.library = BlueprintCatalog(args.blueprint_catalog)
            print(f"Stand-in banks on http://127.0.0.1:{args.port}", flush=True)
            return api.ThreadingHTTPServer(("127.0.0.1", args.port), api.Handler).serve_forever()
        args.plans.mkdir(parents=True, exist_ok=True)
        for name, data in requests():
            plan = api.engine_plan(data)
            text = json.dumps(dict(plan=plan, map=api.normalize(data["map"])), default=str)
            (args.plans / f"{name}.json").write_text(text, encoding="utf-8")
            print(name, plan["status"], len(plan["placements"]), "districts")


if __name__ == "__main__":
    main()

"""Run the physical review matrix and save local, reproducible evidence."""
import argparse
import json
from pathlib import Path

from .integrate import ROOT, integrate
from .model import Request


def summary(proposal):
    model = proposal["model"]
    rail = proposal["railway"]
    audit = rail["audit"]
    build = proposal["construction"]
    return {
        "map": proposal["map"], "seed": proposal["seed"], "request": model["request"],
        "cliff_explosives": model["cliff_explosives"], "modeled_spm": model["spm"],
        "capacity": proposal["capacity"], "validation": proposal["validation"],
        "districts": {r["owner"]: r["transform"] for r in proposal["districts"]},
        "new_entities": build["new_smelter_entities"], "reserved": model["reserved_modules"],
        "build_units": build["estimated_units"], "item_tiles_min": build["estimated_item_tiles_min"],
        "smelter_prep": {k: len(v) for k,v in build["smelter_preparation"].items()},
        "rail_prep_hits": {k: len(v) for k,v in audit["clearance"].items()},
        "rail_entities": rail["proposed_entities"], "rails": audit["rail_count"],
        "signals": audit["signal_count"], "components": len(rail["components"]),
        "selected": {k: s["ore_per_min"] for k,s in rail["selected_services"].items()},
        "blocked_rails_by_service": {k: len(s["blocked_rails"]) for k,s in rail["all_services"].items()},
        "reuse": proposal["reuse"], "model_search": model["search"], "physical_search": proposal["search"],
        "runtime_ms": proposal["runtime_ms"]}


def run(output, root=ROOT):
    output.mkdir(parents=True, exist_ok=False)
    results = {}
    for name in ("user", "imported"):
        for spm in (720, 900):
            proposal = integrate(name, Request(spm), root)
            key = f"{name}-{spm}"
            results[key] = summary(proposal)
            (output / f"{key}.json").write_text(json.dumps(proposal, separators=(",", ":")) + "\n",
                                                encoding="utf-8")
        results[name + "-cliffs"] = summary(integrate(name, Request(720), root, cliffs=True))
    restricted = Request(900, area=(0,50,90,138))
    results["user-restricted"] = summary(integrate("user", restricted, root))
    results["user-limited"] = summary(integrate("user", restricted, root, budget=1))
    (output / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New local directory")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    run(args.out, args.root)

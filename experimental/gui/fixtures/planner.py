"""Synthetic map for interactive testing against the real backend. Print to stdout."""
import json

from .generate import demo_map, patch


def planner_map():
    world = demo_map()
    del world["_demo"]  # Real /api/plan, no precomputed demo answers.
    world["dataset_id"] = "synthetic-planner"
    world["resources"].extend(patch("iron-ore", 64, 61, 17, 13, 4000))
    return world


if __name__ == "__main__":
    print(json.dumps(planner_map()))

"""Pass 1 diagnostics only. Emit aggregate results, never paths or construction."""
import argparse
import json
from collections import deque
from time import perf_counter

from .extract import occupancy
from .integrate import ROOT, integrate, load_inputs
from .model import ORES, Request, World, check

STEPS = ((0, -1), (1, 0), (0, 1), (-1, 0))


def tile(x, y):
    return x, y, x + 1, y + 1


def distances(world, start, goals, protected):
    """Optimistic independent walks from outside each inlet to outer station tiles."""
    queue = deque([(start, 0)])
    seen = {start}
    found = {}
    while queue and len(found) < len(goals):
        (x, y), n = queue.popleft()
        if (x, y) in goals:
            found[x, y] = n
        for dx, dy in STEPS:
            p = x + dx, y + dy
            if p not in seen and p not in protected and world.clear(tile(*p)):
                seen.add(p)
                queue.append((p, n + 1))
    return [found.get(p) for p in goals]


def replay(name, area=None):
    world = World(name)
    review = integrate(name, Request(900, area=area))
    check(review["model"]["spm"] == 900 and review["validation"]["physically_placeable"],
          "Expected the default 900 SPM pair")
    _, _, data = load_inputs(ROOT, world)
    m, preview, plan = data["map"], data["preview"], data["plan"]
    protected = set()
    inlets = {ore: [] for ore in ORES}
    for bank in review["districts"]:
        x, y, r, b = bank["box"]
        protected.update((i, j) for i in range(x, r) for j in range(y, b))
        for module in bank["modules"]:
            for port in module["ports"]:
                point = tuple(port["access_tile"][:2])
                protected.add(point)
                if port["kind"] == "in" and not module["reserved"]:
                    inlets[bank["ore"]].append(point)

    result = {}
    for service in review["railway"]["selected_services"].values():
        ore = service["resource"]
        owner = "district:" + ore
        check(ore not in result, "Expected one selected service per ore")
        # Counterfactual attribution only. Never route on this reduced mask.
        mask = occupancy(dict(m, tree_cells=[], rocks=[]),
                         dict(preview, sites=[s for s in preview["sites"] if s["id"] != owner]),
                         dict(plan, entities=[e for e in plan["entities"] if e.get("group") != owner]))
        rows = [int(row, 16) for row in mask["free_hex"]]
        ports = service["stations"][owner]["ports"]
        goals = []
        blocked = recovered = 0
        for p in ports:
            x, y = p["access_tile"][:2]
            dx, dy = STEPS[p["facing"] // 4]
            for i in (0, 1):
                a, b = x + i * dx, y + i * dy
                if not world.clear(tile(a, b)):
                    blocked += 1
                    recovered += (rows[b + world.radius] >> (a + world.radius)) & 1
            goal = x + 2 * dx, y + 2 * dy
            check(world.clear(tile(*goal)) and goal not in protected, "Outer tile unavailable")
            goals.append(goal)
        check(all(world.clear(tile(*p)) for p in inlets[ore]), "Blocked inlet")
        result[ore] = {
            "service_conflict": service["site_conflict"],
            "access_clear_in_audit": sum(not p["access_conflicts"] for p in ports),
            "first_two_tiles_blocked": blocked, "released_without_owner": recovered,
            "steps_by_inlet_then_wagon": [distances(world, p, goals, protected - {p})
                                          for p in inlets[ore]]}
    check(set(result) == set(ORES), "Missing service")
    return result


def controlled():
    """Two iron sites x two copper modes. All prices and capacities are hypothetical."""
    cases = {}
    # Change one variable relative to open, or to narrow for reserved_far.
    for label, narrow, locked, direct_cap, hybrid_cost in [
            ("open", False, False, 900, 6),
            ("narrow", True, False, 900, 6),
            ("reserved_far", True, True, 900, 6),
            ("limited_direct", False, False, 600, 6),
            ("reusable_trunk", False, False, 900, 1)]:
        trials = []
        for site, iron_cost in [("near", 2), ("far", 5)]:
            for mode, cost, cap in [("direct", 2, direct_cap), ("hybrid", hybrid_cost, 900)]:
                if locked and site == "far":
                    continue
                conflict = narrow and site == "near" and mode == "direct"
                trials.append((iron_cost + cost, site, mode, 0 if conflict else min(1800 // 2, cap)))
        trials.sort()
        row = {}
        for strategy, budget in [("sequential", 1), ("retry", 2), ("feedback", 2),
                                 ("joint", len(trials))]:
            tried = []
            limited = set()
            for trial in trials:
                # Only a positive shortfall here identifies a shared copper cap.
                # A corridor clash is specific to this combination.
                if strategy == "feedback" and trial[2] in limited:
                    continue
                tried.append(trial)
                if 0 < trial[3] < 900:
                    limited.add(trial[2])
                if len(tried) == budget or (strategy != "joint" and trial[3] == 900):
                    break
            cost, site, mode, q = min(tried, key=lambda t: (-t[3], t[0]))
            row[strategy] = [q, cost if q else None, site + "/" + mode if q else None, len(tried)]
        cases[label] = row
    return cases


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic-only", action="store_true")
    args = parser.parse_args()
    start = perf_counter()
    results = {"controlled": controlled()}
    if not args.synthetic_only:
        results["replays"] = {name: replay(name) for name in ("user", "imported")}
        results["replays"]["user-restricted"] = replay("user", (0, 50, 90, 138))
    results["elapsed_ms"] = round(1000 * (perf_counter() - start), 1)
    print(json.dumps(results, indent=2))

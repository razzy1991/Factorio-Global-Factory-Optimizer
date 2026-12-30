"""Offline, assisted physical review of the two pinned Nauvis replays."""
import argparse
import hashlib
import json
import math
import subprocess
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from .extract import MAPS, extract, ports
from .model import (ENTITIES, LINE, ORES, PROFILES, RATIO, SCALE, Request, World,
                    check, locks, overlaps, validate_locks)
from .solve import solve
from .transfer import Coordinator, Limits, overlay, split_sites

HERE = Path(__file__).parent
ROOT = HERE.parents[2] / "Factorio Railway Optimizer" / "Factorio Railway Optimizer"
SEEDS = {"user": 2538765433, "imported": 2079941852}


def load_inputs(root, world):
    name = world.name
    base = json.loads((world.fixtures / f"{name}.json").read_bytes())
    terrain = json.loads((world.fixtures / f"{name}.terrain.json").read_bytes())
    inputs = {}
    fixture, layers = extract(root, name, expected=base["sources_sha256"], inputs=inputs)
    check(fixture == base and fixture["seed"] == SEEDS[name] and
          terrain == dict(layers, dataset=world.dataset), "Fixture or terrain identity mismatch")
    plan = inputs[f"runs/{name}152.json"]
    preview = inputs[f"runs/preview152-{name}.json"]
    traversal = root / "results" / f"traversal152-{name}.json"
    raw = traversal.read_bytes()
    evidence = json.loads(raw)
    check(evidence["planSha256"] == base["sources_sha256"][f"runs/{name}152.json"]
          and evidence["entities"] == len(plan["entities"]), "Traversal plan mismatch")
    evidence["record_sha256"] = hashlib.sha256(raw).hexdigest()
    return base, evidence, dict(root=str(root), map=inputs[MAPS[name]], plan=plan,
                                preview=preview, catalog=inputs["smelter-blueprint-catalog.json"],
                                cliffs=world.cliff_explosives)


def service_review(plan, preview, evidence, rail):
    """Bind each directed circuit to its own component, stop, wagon ports and test journey."""
    ports(plan)
    entities = {e["id"]: e for e in plan["entities"]}
    sites = {s["id"]: s for s in preview["sites"]}
    stops = {e["station"]: e for e in plan["entities"] if e["name"] == "train-stop"}
    components = {s: c for c in plan["components"] for s in c["services"]}
    check([c["services"] for c in plan["components"]] == preview["junctionReport"]["components"]
          and len(components) == len(preview["routes"]), "Component membership mismatch")
    check(evidence["signals"] == rail["signal_count"], "Traversal signal mismatch")
    journeys = {(j["from"], j["to"]): j for j in evidence["journeys"]}
    services = {}
    check(not rail["geometry_errors"], "Railway geometry audit failed")
    for route in preview["routes"]:
        key = route["id"]
        src, dst = "load:" + key, route["destinationId"]
        component = components[key]
        check({"id": key, "source": src, "destination": dst} in component["routes"]
              and route["result"]["status"] == "found"
              and route["result"]["stationConnections"] == "connected", "Unresolved route")
        journey = journeys[src, dst]
        check(0 < journey["arrival"] < journey["returned"], "Unverified return")
        interfaces = {}
        for station in (src, dst):
            site, stop = sites[station], stops[station]
            check(station in component["stations"] and stop["component"] == component["id"]
                  and [stop["position"]["x"], stop["position"]["y"]] == site["stop"]["position"]
                  and stop["direction"] == site["stop"]["direction"], "Station identity mismatch")
            rows = sorted((p for p in plan["stationPorts"] if p["station"] == station),
                          key=lambda p: p["wagon"])
            check(len(rows) == len(site["ports"]) == 4, "Expected four wagon ports")
            for row, port in zip(rows, site["ports"]):
                belt = entities[row["entityId"]]
                facing = (row["facing"] + (8 if row["kind"] == "input" else 0)) % 16
                check(belt["group"] == station and belt["component"] == component["id"]
                      and belt["direction"] == facing and all(row[k] == v for k, v in port.items()),
                      "Station belt or orientation mismatch")
                access = rail["port_access"][str(row["entityId"])]
                row["access_tile"] = access["box"]
                row["access_conflicts"] = access["conflicts"]
            interfaces[station] = {"stop": site["stop"], "topology": site["topology"],
                                   "reservation": site["boxes"], "ports": rows}
        circuit = rail["services"][key]
        blocked = bool(circuit["blocked_rails"] or any(s in rail["station_conflicts"]
                       for s in (src, dst)) or rail["signal_conflicts"])
        blocked |= any(p["access_conflicts"] for s in interfaces.values() for p in s["ports"])
        services[key] = dict(circuit, resource=route["resource"], component=component["id"],
                             stations=interfaces, directed_round_trip=True,
                             cleared_surface_journey=journey, site_conflict=blocked)
    return services


def access_tile(port):
    """The first external belt tile at a catalog face."""
    x, y = port["position"]
    dx, dy = port["normal"]
    left, top = math.floor(x + dx/2), math.floor(y + dy/2)
    return left, top, left + 1, top + 1


class Feedback:
    """Cache only within this validated map, policy and optimizer process."""
    def __init__(self, world, query, budget):
        self.world = world
        self.query = query
        self.budget = budget
        self.cache = {}
        self.attempts = []
        self.selected = []
        self.partial = []
        self.hits = 0

    def __call__(self, key, pair):
        return self.fit(key, tuple(choice.banks for choice in pair))

    def fit(self, key, groups):
        if len(self.attempts) >= self.budget:
            return False
        rows = []
        reasons = []
        for ore, banks in zip(ORES, groups):
            for index, bank in enumerate(banks):
                owner = f"{ore}/{index}"
                if bank in self.cache:
                    self.hits += 1
                else:
                    self.cache[bank] = self.query(asdict(bank))
                fit = self.cache[bank]
                if "conflict" in fit:
                    reasons.append([owner, fit["conflict"], fit.get("envelope")])
                    continue
                check(tuple(fit["box"]) == bank.box and len(fit["modules"]) == bank.built + bank.spare,
                      "Fitter changed the ranked placement")
                for i, module in enumerate(fit["modules"]):
                    ports = {p["kind"]: p["position"] for p in module["ports"]}
                    check((tuple(ports["in"]), tuple(ports["out"])) == bank.ports(i)
                          and module["reserved"] == (i >= bank.built), "Catalog interface mismatch")
                rows.append(dict(fit, owner=owner, ore=ore, transform=asdict(bank)))
        for row in rows:
            for module in row["modules"]:
                for port in module["ports"]:
                    tile = access_tile(port)
                    # The two-tile gap within this owner's bank is available for coal.
                    if not self.world.clear(tile) or any(overlaps(tile, r["box"]) for r in rows
                                                         if r is not row):
                        reasons.append([row["owner"], "blocked " + port["kind"] + " access", tile])
                    port["access_tile"] = tile
        self.attempts.append({"spm": -key[0], "ranks": key[-2:], "boxes": [
            b.box for banks in groups for b in banks], "conflicts": reasons})
        if reasons:
            if len(self.attempts) == 1:
                rejected = {reason[0] for reason in reasons}
                self.partial = [row for row in rows if row["owner"] not in rejected]
            return False
        self.selected = rows
        return True


def check_export(rows, export):
    occupied = check_geometry(rows, export["construction"], export["blueprint"]["blueprint"])
    check(all(rate["rate"] * 60 == LINE for rate in export["rates"]), "Catalog throughput mismatch")
    return occupied


def check_geometry(rows, plan, bp):
    """Check actual Construction v1 tiles independently of the fitter's envelope."""
    groups = {f"D{i}-M{j}": module for i, row in enumerate(rows, 1)
              for j, module in enumerate(row["modules"], 1) if not module["reserved"]}
    occupied = set()
    counts = Counter()
    belts = {}
    ids = set()
    for e in plan["entities"]:
        check(e["id"] not in ids, "Duplicate entity ID")
        ids.add(e["id"])
        w, h = {"stone-furnace": (2, 2), "splitter": (2, 1)}.get(e["name"], (1, 1))
        if e["direction"] in (4, 12):
            w, h = h, w
        x, y = e["position"]["x"] - w/2, e["position"]["y"] - h/2
        a, b, r, bottom = groups[e["group"]]["box"]
        check(x.is_integer() and y.is_integer() and a <= x <= r-w and b <= y <= bottom-h,
              "Entity outside its module")
        for u in range(int(x), int(x)+w):
            for v in range(int(y), int(y)+h):
                check((u,v) not in occupied, "Overlapping smelter entities")
                occupied.add((u,v))
        counts[e["group"]] += 1
        if e["name"] == "transport-belt":
            belts[x, y] = e["direction"]
    check(counts == {k: ENTITIES for k in groups}, "Incomplete module")
    for module in groups.values():
        for port in module["ports"]:
            if port["kind"] == "coal":
                continue
            x, y = port["position"]
            dx, dy = port["normal"]
            direction = {(0,-1):0, (1,0):4, (0,1):8, (-1,0):12}[dx,dy]
            if port["kind"] == "in":
                direction = (direction + 8) % 16
            tile = (math.floor(x-dx/2), math.floor(y-dy/2))
            check(belts.get(tile) == direction, "Smelter inlet/outlet belt mismatch")
    check(all(a in ids and b in ids and u == v == 5 for a,u,b,v in plan["wires"]),
          "Invalid pole wiring")
    check(len(bp["entities"]) == len(ids) and bp["wires"] == plan["wires"], "Blueprint mismatch")
    return len(occupied)


def preparation(world, rows):
    boxes = []
    for row in rows:
        for module in row["modules"][row["installed_modules"]:]:
            if not module["reserved"]:
                boxes.append(module["box"])
                boxes.extend(p["access_tile"] for p in module["ports"])
    return {kind: [b for b in obstacles if any(overlaps(b, box) for box in boxes)]
            for kind, obstacles in world.obstacles.items()}


def split_candidate(best, banks, coordinator):
    key, (iron, copper) = best
    world, request = coordinator.world, coordinator.request
    validate_locks(world, dict(zip(ORES, (banks, copper.banks))))
    # Same module count and spare. Replace just the iron distance estimates.
    q = -key[0]
    old = world.distances(ORES[0], iron.banks[0])
    first, second = (next(world.distances(ORES[0], bank)) - length
                     for bank, length in zip(banks, old, strict=True))
    build = first + second
    haul = LINE*first + (q*RATIO[ORES[0]]-LINE)*second
    if key[2]+build > request.budget:
        return None
    score = key[1] + SCALE*build + PROFILES[request.preference][0]*haul
    return (-q, score, key[2]+build, key[3]+haul, "split", key[5]), (banks, copper.banks)


def integrate(name, request, root=ROOT, prior=None, cliffs=False, budget=64, transfer=None,
              fixtures=None, adapter=None):
    """fixtures and adapter replace the data/ directory and physical.cjs command, for tests."""
    check(budget > 0 and request.spm > 0, "Positive physical budget and target required")
    start = perf_counter()
    world = World(name, cliffs, fixtures)
    fixed = locks(world, prior)
    base, evidence, data = load_inputs(root.resolve(), world)
    prepared = perf_counter()
    with subprocess.Popen(adapter or ["node", str(HERE / "physical.cjs")], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True, encoding="utf-8") as process:
        def query(message):
            process.stdin.write(json.dumps(message, separators=(",", ":")) + "\n")
            process.stdin.flush()
            answer = process.stdout.readline()
            check(answer, "Physical adapter failed, see Node diagnostics")
            return json.loads(answer)

        rail = query(data)
        services = service_review(data["plan"], data["preview"], evidence, rail)
        rail_done = perf_counter()
        feedback = Feedback(world, query, budget)
        coordinator = None

        def alternatives(best, candidates):
            nonlocal coordinator
            coordinator = Coordinator(world, data, services, request, transfer)
            baseline = feedback.selected
            export = export_banks(baseline, fixed, query)[0]
            iron = best[1][0].banks
            if (not fixed[ORES[0]] and len(iron) == 1 and iron[0].built == 2
                    and len(feedback.attempts) < budget and not coordinator.exhausted()):
                snapshot = coordinator.snapshot(-best[0][0], baseline, export)
                for banks in split_sites(world, request, snapshot, iron[0].spare, transfer):
                    if len(feedback.attempts) >= budget or coordinator.exhausted():
                        break
                    split = split_candidate(best, banks, coordinator)
                    if not split or not feedback.fit(*split):
                        continue
                    rows = feedback.selected
                    coordinator.evaluate(split[0], rows, export_banks(rows, fixed, query)[0])
                    feedback.selected = baseline
                    if coordinator.rank and coordinator.rank[:2] == (best[0][0], 0):
                        return
            coordinator.evaluate(best[0], baseline, export)
            for key, pair in candidates:
                if (key[0] != best[0][0] or coordinator.exhausted() or
                        len(feedback.attempts) >= budget or
                        coordinator.rank and coordinator.rank[:2] == (best[0][0], 0)):
                    break
                if any("conflict" in feedback.cache.get(bank, {})
                       for choice in pair for bank in choice.banks):
                    coordinator.skipped_fits += 1
                    continue
                if feedback(key, pair):
                    rows = feedback.selected
                    coordinator.evaluate(key, rows, export_banks(rows, fixed, query)[0])
            feedback.selected = baseline

        model = solve(world, request, "exact", prior, physical=feedback,
                      alternatives=alternatives if transfer else None)
        rows = feedback.selected or feedback.partial
        export, occupied = export_banks(rows, fixed, query)
        process.stdin.close()
    check(process.returncode == 0, "Physical adapter failed")
    elapsed = perf_counter()
    selected = {}
    for ore in ORES:
        for patch in world.supply[ore]["patches"]:
            key = patch["id"]
            rate = model["per_min"]["ore_by_patch"][ore][key]
            if rate:
                selected[key] = dict(services[key], ore_per_min=rate, source=patch)
    blocked = [k for k, s in selected.items() if s["site_conflict"]]
    capacities = {ore: LINE * sum(row["transform"]["built"] for row in rows if row["ore"] == ore)
                  for ore in ORES}
    dependencies = ["Mining and loader feeds", "Station output belts to smelter inlets",
                    "Coal distribution to furnace banks", "Electric supply and pole connections",
                    "Plate and gear transfer", "Gear and science assembler placement",
                    "Train schedules, concurrent traffic and sustained throughput"]
    if blocked:
        dependencies.append("Resolve protected terrain on services " + ", ".join(blocked))
    if not feedback.selected:
        dependencies.append("No fitted pair within the physical search budget and shortlist")
    bp = data["catalog"]["blueprints"][0]
    modules = sum(row["transform"]["built"] for row in rows)
    power = {"inserter_idle_kw": round(modules * bp["entity_counts"]["inserter"] * .4, 1),
             "lamps_if_lit_kw": modules * bp["entity_counts"]["small-lamp"] * 5,
             "unbudgeted": ["inserter motion", "mining", "stations", "assembly"]}
    # These are interface limits. No train service rate is inferred from the isolated journeys.
    interfaces = {ore: {"unloading_ports": len(world.supply[ore]["outputs"]),
                        "assumed_port_ceiling_per_min": LINE * len(world.supply[ore]["outputs"]),
                        "required_per_min": model["spm"] * RATIO[ore],
                        "smelter_inlets": capacities[ore] // LINE,
                        "transfer": "unrouted"} for ore in ORES}
    clearance = preparation(world, rows)
    result = {
        "format": "gfoe-physical-review-0.2", "map": name, "dataset": world.dataset,
        "seed": base["seed"], "tick": base["tick"], "surface": base["surface"],
        "sources_sha256": base["sources_sha256"], "objective": "automation-science-pack",
        "policy": {"cliff_explosives": cliffs, "landfill": False, "protect_resources": True,
                   "trees_and_rocks": "free removal", "unknown": "blocked"},
        "model": model, "districts": rows, "catalog": {k: bp[k] for k in
            ("index", "label", "bounds", "entity_counts", "port_candidates")},
        "existing": base["observations"], "reuse": {"existing_rails": 0,
            "prior_modules": model["reused_modules"]},
        "interfaces": interfaces, "power": power,
        "fuel": {"assumed_coal_per_min": request.coal, "required_per_min": model["per_min"]["coal"],
                 "candidate_services": [k for k,s in services.items() if s["resource"] == "coal"],
                 "distribution": "unrouted"},
        "railway": {"release": data["plan"]["release"], "train": "forward 1-4",
            "components": data["plan"]["components"], "proposed_entities": len(data["plan"]["entities"]),
            "selected_services": selected, "all_services": services, "audit": rail,
            "traversal_game": evidence["game"], "traversal_plan_sha256": evidence["planSha256"],
            "traversal_record_sha256": evidence["record_sha256"],
            "estimated_capacity_per_min": None, "measured_capacity_per_min": None},
        "capacity": {"plate_per_min": capacities, "smelting_ceiling_spm":
            min(capacities[o] // RATIO[o] for o in ORES), "verified_delivery_spm": None,
            "sustained_spm": None},
        "construction": {"occupied_tiles": occupied, "new_smelter_entities": len(
            export["construction"]["entities"]) if export else 0, "estimated_units": model["build_units"],
            "estimated_item_tiles_min": model["estimated_item_tiles_min"],
            "smelter_preparation": clearance, "removal_penalty": 0},
        "validation": {"mathematically_feasible": model["spm"] > 0, "physically_placeable": bool(feedback.selected),
            "directed_geometry": bool(selected) and not rail["geometry_errors"],
            "selected_circuits_clear": bool(selected) and not blocked and not rail["geometry_errors"],
            "network_clear": not any(s["site_conflict"] for s in services.values())
                and not rail["audit_errors"] and not rail["blocked_rails"],
            "operationally_validated": False, "ready_for_player_approval": False,
            "partial_review_export": bool(export), "deployment_authorized": False},
        "unresolved": dependencies, "partial_export": export,
        "search": {"physical_budget": budget, "attempts": feedback.attempts, "cache_hits": feedback.hits,
                   "termination": "fitted" if feedback.selected else "budget exhausted" if len(feedback.attempts) == budget
                   else "shortlist exhausted"},
        "runtime_ms": {"input_check": round((prepared-start)*1000, 1),
                       "railway": round((rail_done-prepared)*1000, 1),
                       "coordination_and_fit": round((elapsed-rail_done)*1000, 1)}}
    if transfer:
        review = coordinator.review() if coordinator else dict(
            format="gfoe-transfer-0.3.1", connector_groups=[], termination="no fitted pair", routes=[], conditional_spm=0)
        review.update(requested_spm=request.spm, modeled_spm=model["spm"],
                      selected_circuits_clear=result["validation"]["selected_circuits_clear"],
                      network_clear=result["validation"]["network_clear"],
                      blocked_services=blocked, verified_delivery_spm=None, sustained_spm=None)
        if coordinator and len(feedback.attempts) >= budget and review["termination"] == "shortlist exhausted":
            review["termination"] = "physical budget exhausted"
        for route in review["routes"]:
            route["upstream_blocked"] = route["service"] in blocked
        for group in review["connector_groups"]:
            group["upstream_blocked"] = group["service"] in blocked
        result["transfer"] = review
    return result


def export_banks(rows, fixed, query):
    export = None
    occupied = 0
    banks, additions = [], []
    for row in rows:
        ore = row["ore"]
        index = int(row["owner"].split("/")[1])
        installed = fixed[ore][index].built if index < len(fixed[ore]) else 0
        row["installed_modules"] = installed
        new = row["transform"]["built"] - installed
        if new:
            x, y = row["modules"][installed]["box"][:2]
            banks.append(dict(row["transform"], x=x, y=y, product=ore.split("-")[0],
                              built=new, spare=0))
            additions.append(dict(row, modules=row["modules"][installed:]))
    if banks:
        export = query({"banks": banks})
        occupied = check_export(additions, export)
        export["owners"] = [row["owner"] for row in additions]
        export["status"] = "partial review only"
    return export, occupied


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("map", choices=SEEDS)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--prior", type=Path, help="Explicitly treat the prior model as installed")
    parser.add_argument("--cliff-explosives", action="store_true")
    parser.add_argument("--physical-budget", type=int, default=64)
    parser.add_argument("--underground", action="store_true", help="Review mixed ordinary belts")
    parser.add_argument("--transfer", action="store_true", help="Review dedicated surface belts")
    parser.add_argument("--trials", type=int, default=64)
    parser.add_argument("--walk-states", type=int, default=Limits.walk_states)
    parser.add_argument("--states", type=int, default=250000)
    parser.add_argument("--overlay", type=Path, help="New local SVG for the transfer review")
    parser.add_argument("--preference", choices=PROFILES, default="balanced")
    for field in ("spm", "minutes", "budget", "feed", "coal", "sites"):
        parser.add_argument("--" + field, type=int, default=getattr(Request(), field))
    parser.add_argument("--area", type=int, nargs=4)
    args = vars(parser.parse_args())
    output = args.pop("out")
    prior = args.pop("prior")
    if prior:
        prior = json.loads(prior.read_bytes())
        if "validation" in prior:
            check(prior["validation"]["physically_placeable"], "Cannot lock an incomplete physical fit")
        prior = prior.get("model", prior)
    request = Request(**{k: args[k] for k in Request.__dataclass_fields__})
    limits = None
    if args["transfer"] or args["overlay"] or args["underground"]:
        limits = Limits(args["trials"], args["states"], underground=args["underground"],
                        walk_states=args["walk_states"])
    result = integrate(args["map"], request, args["root"], prior,
                       args["cliff_explosives"], args["physical_budget"], limits)
    with output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
        handle.write("\n")
    if args["overlay"]:
        with args["overlay"].open("x", encoding="utf-8") as handle:
            handle.write(overlay(result))


if __name__ == "__main__":
    main()

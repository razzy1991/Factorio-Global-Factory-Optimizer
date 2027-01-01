"""Production targets to district instances, layouts, sites and explicit gaps. See API.md."""
import json
from collections import defaultdict
from fractions import Fraction

from experimental.districts.adapter import adapt
from experimental.districts.audit import audit
from experimental.districts.management import Management
from experimental.districts.planner import Policy, plan_districts

from . import production
from .entities import bank_mismatch, preview
from .extract import require
from .layouts import LAYOUTS, READINESS, apply_layouts, companions
from .planning import (MAX_MACHINES, check_machines, check_marks, internal_checks, preferences,
                       production_request, resite, site_warnings, sited)
from .preview_map import normalize
from .recipes import BUILT_IN, RAW, production_order

ENGINE = "gfoe-engine/0.1"
MAX_DISTRICTS = 200
DEFAULTS = dict(target_basis="net", machines=dict(crafting="assembling-machine-2", smelting="stone-furnace"),
                headroom="0")
FIELDS = {"targets", "target_basis", "machines", "headroom", "installed", "committed", "existing_supply",
          "raw_limits", "machine_caps"}
# Factorio 2.1.23 base/prototypes/entity/entities.lua. Coal is 4 MJ, electric drain is 1/30 of use.
BURNER_KW = {"stone-furnace": 90, "steel-furnace": 90}
ELECTRIC_KW = {"electric-furnace": 180, "assembling-machine-1": 75, "assembling-machine-2": 150,
               "assembling-machine-3": 375}
COAL_KJ = 4000


def read_request(data, game):
    """Fill defaults and separate targets the recipe catalog cannot make."""
    require(isinstance(data, dict) and "targets" in data and data.keys() <= FIELDS,
            f"Expected targets and optional {sorted(FIELDS - {'targets'})}")
    data = production_request(data)
    basis = data.pop("target_basis", DEFAULTS["target_basis"])
    require(basis in ("net", "gross"), "Expected target_basis net or gross")
    for field in FIELDS - {"target_basis", "headroom"}:
        require(isinstance(data.get(field, {}), dict), f"{field} must be an object")
    require(data["targets"], "Provide at least one production target")
    targets = {item: production.rate(value, f"targets.{item}") for item, value in data["targets"].items()}
    unsupported = {}
    for item in sorted(targets):
        try:
            require(item not in game.raw, "Raw material. Mining is not planned, so it cannot be a target.")
            production_order([item], game.recipes, game.raw)
        except ValueError as exc:
            unsupported[item] = str(exc)
    request = {"headroom": DEFAULTS["headroom"], "installed": {}, "committed": {}, "raw_limits": {}, **data}
    request.update(targets={k: v for k, v in targets.items() if k not in unsupported},
                   machines={**DEFAULTS["machines"], **data.get("machines", {})})
    return request, basis, targets, unsupported


def net_targets(request, game, directed, reuse):
    """Net rates whose total requirement matches each gross target. Consumers come first."""
    gross, net, demand = request["targets"], {}, defaultdict(Fraction)
    request = dict(request, reuse=reuse)
    supply = {k: production.rate(v, f"existing_supply.{k}") for k, v in request.get("existing_supply", {}).items()}
    for item in production_order(gross.keys() | directed.keys(), game.recipes, game.raw):
        if item in game.raw:
            continue
        if item in gross:
            net[item] = max(Fraction(0), gross[item] - demand[item])
            demand[item] += net[item]
        floor = directed.get(item, Fraction(0))
        remaining = max(0, demand[item] - floor - supply.get(item, 0))
        inputs, _, _, _ = production.consumption(request, item, game.recipes[item], floor, remaining)
        for ingredient, amount in inputs.items():
            demand[ingredient] += amount
    return net


def solve(request, game, directed, reuse):
    """Run the production planner. An undeclared ore limit is set to the requirement, so it never binds."""
    needed = game.raw.intersection(production_order(request["targets"].keys() | directed.keys(), game.recipes, game.raw))
    require("plastic-bar" not in needed or "plastic-bar" in request["raw_limits"],
            "Declare external plastic-bar supply in raw_limits for advanced circuits")
    undeclared = needed - request["raw_limits"].keys()
    if undeclared:
        trial = production.plan(dict(request, raw_limits={**request["raw_limits"], **dict.fromkeys(undeclared, 0)}),
                                game, directed=directed, reuse=reuse)
        limits = {item: trial["required"]["raw"][item]["required"] for item in undeclared}
        request = dict(request, raw_limits={**request["raw_limits"], **limits})
    return production.plan(request, game, directed=directed, reuse=reuse), undeclared


def district_inputs(raw, rows):
    """The district adapter normally splits inputs pro rata. Keep the exact
    split when installed machines use different ratios from new construction."""
    for step in raw["steps"]:
        row = rows[step["id"]]
        if "reused_inputs" in row:
            step["inputs"] = {k: v - row["reused_inputs"][k] for k, v in row["inputs"].items()}
    for item, reused in raw["reused"].items():
        if "reused_inputs" in rows[item]:
            reused["inputs"] = {k: str(v) for k, v in rows[item]["reused_inputs"].items()}


def describe_instances(districts, placements, rows, game, choices=None):
    sites = {p["id"]: p for p in placements}
    instances = []
    for d in districts["districts"]:
        products = {}
        for m in d["modules"]:
            for item, use in m["steps"].items():
                products[item] = dict(
                    machines=use["machines"], output=round(use["share"] * float(rows[item]["operating"]), 6),
                    capacity=str(use["machines"] * rows[item]["per_machine"]),
                    utilization=round(use["required"] / use["machines"], 4))
        site = sites[d["id"]]
        if choices and any(d.get("layout_id") == proposal["id"] for _, proposal in choices.values()):
            status = "blueprint-backed"
        else:
            status = (site.get("layout") or preview(d, site, game))["status"]
        instances.append(dict(id=d["id"], kind=d["kind"], products=products, placement=site["status"],
                              layout=dict(id=d.get("layout_id"), readiness=READINESS[status], size=d["size"])))
    return instances


def describe_requirements(result, undeclared, instances):
    required, products = result["required"], {}
    for item, row in required["products"].items():
        target = result["targets"].get(item, {}).get("requested", Fraction(0))
        own = [i for i in instances if item in i["products"]]
        machines = sum(i["products"][item]["machines"] for i in own)
        capacity = machines * row["per_machine"]
        products[item] = dict(
            net_target=target, internal_consumption=row["required"] - target - row.get("excess_output", 0),
            gross_required=row["required"],
            existing_supply_used=row.get("existing_supply_used", Fraction(0)), idle_capacity_used=row["surplus_used"],
            new_production=row["operating"], machine=row["machine"], required_machines=row["required_machines"],
            installed_machines=machines, installed_capacity=capacity, spare_capacity=capacity - row["operating"],
            placed_capacity=sum((Fraction(i["products"][item]["capacity"]) for i in own
                                 if i["placement"] == "placed"), Fraction(0)),
            districts=[i["id"] for i in own])
        if "directed" in row:
            products[item].update(directed=row["directed"], excess_output=row["excess_output"],
                                  automatic=row["operating"] - row["directed"])
    raw = {item: dict(required=str(row["required"]), limit=None if item in undeclared else str(row["limit"]),
                      deficit=str(row["deficit"])) for item, row in required["raw"].items()}
    return json.loads(json.dumps(dict(products=products, raw=raw), default=str))


def shortfalls(result):
    def row(item, kind, unit, required, available):
        return dict(item=item, kind=kind, unit=unit, required=str(required), available=str(available),
                    deficit=str(required - available))

    rows = [row(item, "target", "items/min", t["requested"], t["achieved"])
            for item, t in sorted(result["targets"].items()) if t["deficit"]]
    rows += [row(item, "raw_limit", "items/min", r["required"], r["limit"])
             for item, r in result["required"]["raw"].items() if r["deficit"]]
    rows += [row(item, "machine_cap", "machines", r["required_machines"], r["machine_cap"])
             for item, r in result["required"]["products"].items() if r["machine_deficit"]]
    return rows


def missing_layouts(districts, reasons):
    groups = {}
    for d in districts["districts"]:
        if d["id"] in reasons:
            items = tuple(sorted({step for m in d["modules"] for step in m["steps"]}))
            groups.setdefault((items, reasons[d["id"]]), []).append(d["id"])
    return [dict(products=list(items), districts=ids, reason=reason, fallback="schematic")
            for (items, reason), ids in groups.items()]


def unmodeled(result, instances, districts):
    """Needs of the new production that no part of the plan supplies. Estimates at nominal rates."""
    fuel, power = Fraction(0), Fraction(0)
    for item, row in result["required"]["products"].items():
        working, machine = row["operating"] / row["per_machine"], row["machine"]
        built = sum(i["products"][item]["machines"] for i in instances if item in i["products"])
        if machine in BURNER_KW:
            fuel += working * BURNER_KW[machine] * 60 / COAL_KJ
        else:
            power += ELECTRIC_KW[machine] * (working + Fraction(built, 30))
    ore = sum((r["required"] for k, r in result["required"]["raw"].items() if k in RAW), Fraction(0))
    belts = sum(link["belts"] for link in districts["links"])
    rows = [
        ("fuel", "coal", fuel, "items/min", "Furnace fuel as coal. Its mining, belts and inserters are not planned."),
        ("power", None, power, "kW", "New assemblers and electric furnaces. Inserters, generation and poles are not included."),
        ("mining", None, ore, "items/min", "Ore for all production. Drills, patch throughput and depletion are not planned."),
        ("logistics", None, Fraction(belts), "belts", "Full belts needed between districts, ore, existing sites and targets. "
         "Routes, trains, stations and delivery are not planned."),
    ]
    return [dict(kind=kind, item=item, estimate=str(value), unit=unit, detail=detail)
            for kind, item, value, unit, detail in rows if value]


def engine_plan(data, game=BUILT_IN, *, library=None, annotations=()):
    require(isinstance(data, dict) and {"map", "production_request"} <= data.keys()
            <= {"map", "production_request", "options", "management", "blueprints"},
            "Expected map, production_request and optional options, management or blueprints")
    choices = {}
    if annotations:
        from .annotations import select
        require(library is not None and isinstance(annotations, (list, tuple))
                and all(isinstance(k, str) for k in annotations), "Expected a library and saved annotation keys")
        require("management" not in data, "Blueprint selections require a new automatic plan")
        game, choices = select(library, annotations, game)
    options = preferences(data.get("options", {}))
    world = normalize(data["map"])
    reuse = {}
    if "blueprints" in data:
        from . import placed
        placement_options = options
        if "management" in data:
            edit = data["management"]
            require(isinstance(edit, dict) and isinstance(edit.get("state", {}), dict), "Invalid management state")
            saved = preferences(edit.get("state", {}).get("options", {}))
            placement_options = {**saved, **options, "reserved": [
                *saved.get("reserved", []), *options.get("reserved", [])]}
        game, reports, reuse = placed.resolve(data["blueprints"], world, placement_options, game, library)
    request, basis, asked, unsupported = read_request(data["production_request"], game)
    options = dict(options, destinations={k: v for k, v in options.get("destinations", {}).items()
                                          if k not in unsupported})
    plan = dict(version="0.1", engine=ENGINE, status="infeasible", targets={}, requirements=dict(products={}, raw={}),
                instances=[], gaps=dict(shortfalls=[], missing_layouts=[], unplaced=[], unsupported=[
                    dict(item=k, requested=str(asked[k]), reason=v) for k, v in unsupported.items()]),
                unmodeled=[], production=None, districts=None, placements=[], destinations=[],
                warnings=[f"{k} is not planned. {v}" for k, v in unsupported.items()])
    for item in unsupported:
        plan["targets"][item] = dict(basis=basis, requested=str(asked[item]), net=None, gross=None, achieved="0",
                                     deficit=str(asked[item]), status="unsupported")
    management = None
    if "management" in data:
        require(request["targets"], "District management needs a supported target")
        management = Management(data["management"], options, game, MAX_DISTRICTS)
        options = management.options
    directed = management.directed() if management else {}
    if "blueprints" in data:
        plan["blueprints"] = reports
    if not request["targets"]:
        return plan
    if basis == "gross":
        request["targets"] = net_targets(request, game, directed, reuse)
    result, undeclared = solve(request, game, directed, reuse)
    check_machines(result)
    check_marks(options, result["targets"], world["bounds"])
    rows = result["required"]["products"]
    if reuse:
        placed.allocate(reports, rows)
    with internal_checks():
        raw = adapt(result, game)
        if reuse:
            district_inputs(raw, rows)
        policy = Policy(belt=game.belt, growth=raw["growth"],
                        placement={k: "central" for k in game.recipes["advanced-circuit"].ingredients
                                   if k in game.recipes} if "advanced-circuit" in choices else {})
        districts = plan_districts(raw, policy, instances=True, beside=companions(
            {s["id"]: s["machine"] for s in raw["steps"]}), management=management)
    count = len(districts["districts"])
    require(count <= MAX_DISTRICTS, f"Plan needs {count} districts, above the limit of {MAX_DISTRICTS}")
    if management:
        management.capture(districts, rows)
    with internal_checks():
        reasons = apply_layouts(districts, result, MAX_MACHINES, game, choices)
    if management:
        for item, row in rows.items():
            count = sum(m["steps"][item]["machines"] for d in districts["districts"]
                        for m in d["modules"] if item in m["steps"])
            cap = row["machine_cap"]
            require(not result["feasible"] or cap is None or count <= cap,
                    f"{item}: separate districts exceed the machine cap")
        require(districts["machines"]["construct"] <= MAX_MACHINES, "Districts exceed machine preview limit")
    with internal_checks():
        audit(raw, districts)
    if management:
        placements, destinations = resite(world, districts, options, rows, game, management.prior_sites)
    else:
        with internal_checks():
            placements, destinations = sited(world, districts, options, rows, game, choices)
    instances = describe_instances(districts, placements, rows, game, choices)
    lost = {item for i in instances if i["placement"] != "placed" for item in i["products"]}
    for item, row in result["targets"].items():
        state = "short" if row["deficit"] else "incomplete" if lost & set(
            production_order([item], game.recipes, game.raw)) else "planned"
        plan["targets"][item] = dict(
            basis=basis, requested=str(asked[item]), net=str(row["requested"]), gross=str(rows[item]["required"]),
            achieved=str(row["achieved"]), deficit=str(row["deficit"]), status=state)
    sites = {p["id"]: p for p in placements}
    plan["gaps"].update(
        shortfalls=shortfalls(result), missing_layouts=missing_layouts(districts, reasons),
        unplaced=[dict(district=d["id"], status=sites[d["id"]]["status"], reason=sites[d["id"]]["reason"],
                       outputs={f["item"]: f["rate"] for f in d["outputs"]})
                  for d in districts["districts"] if sites[d["id"]]["status"] != "placed"])
    plan["warnings"] += site_warnings(options, districts, placements, destinations)
    if "plastic-bar" in result["required"]["raw"]:
        plan["warnings"].append("Plastic bars require an external supply. Delivery is unverified.")
    if not result["feasible"]:
        plan["warnings"].append("Footprints show requested rates. See production.achievable for reduced output.")
    elif unsupported or plan["gaps"]["unplaced"] or not districts["complete"]:
        plan["status"] = "partial"
    else:
        plan["status"] = "complete"
    plan.update(requirements=describe_requirements(result, undeclared, instances), instances=instances,
                unmodeled=unmodeled(result, instances, districts), production=json.loads(json.dumps(result, default=str)),
                districts=districts, placements=placements, destinations=destinations)
    if management:
        plan["management"] = management.finish(plan)
    return plan


def catalog(game=BUILT_IN):
    """Everything a target picker needs, from the same tables the engine uses."""
    return dict(
        engine=ENGINE, raw=sorted(RAW), defaults=DEFAULTS, machines={k: list(v) for k, v in game.speeds.items()},
        limits=dict(machines=MAX_MACHINES, districts=MAX_DISTRICTS),
        belts={name: rate if type(rate) is int else float(rate) for name, rate in game.belts.items()},
        products={item: dict(category=r.category, ingredients=r.ingredients, amount=r.amount, seconds=str(r.seconds))
                  for item, r in game.recipes.items()},
        layouts=[dict(id=l.id, product=l.product, rate=l.rate, machine=l.machine, machines=l.machines,
                      core=list(l.core)) for l in LAYOUTS if not bank_mismatch(l.machines, game)])

"""How close a blueprint is to a GFOE production layout. Software readiness, not buildability."""
from collections import Counter

from .logistics import RAILS, switched

# Parts the analysis or the production catalog cannot represent yet.
FEATURES = {
    "circuit-network": {"arithmetic-combinator", "decider-combinator", "selector-combinator", "power-switch"},
    "robots": {"logistic-container"},
    "trains": {"train-stop", "locomotive", "cargo-wagon", "fluid-wagon", "artillery-wagon"},
    "loaders": {"loader", "loader-1x1", "linked-belt", "lane-splitter"},
    "fluids": {"pump", "storage-tank", "offshore-pump", "valve"},
    "space": {"asteroid-collector", "thruster", "space-platform-hub", "cargo-bay", "cargo-landing-pad"},
    "test-entities": {"infinity-container", "infinity-pipe", "electric-energy-interface", "linked-container",
                      "heat-interface", "proxy-container"},
    "other-machines": {"lab", "mining-drill", "agricultural-tower", "rocket-silo", "reactor", "boiler", "generator"},
}


def features(blueprint, units):
    counts = Counter()
    for e in blueprint.entities:
        for name, kinds in FEATURES.items():
            if e.kind in kinds:
                counts[name] += 1
        if e.kind and "rail" in e.kind and "signal" not in e.kind:
            counts["trains"] += 1
        if e.kind != "lamp" and switched(e):
            counts["circuit-network"] += 1
        if e.kind is None:
            counts["unknown-entities"] += 1
    fluid = sum(1 for u in units if u.recipe and (u.recipe.fluids or any(p.fluid for p in u.recipe.products)))
    if fluid:
        counts["fluids"] += fluid
    return dict(sorted(counts.items()))


def assess(blueprint, units, game, ports, unsupported, production):
    rated = [u for u in units if u.made is not None]
    unset = [u for u in units if not u.recipe_name]
    techs = sorted({t for u in units if u.recipe_name for t in game.unlocks.get(u.recipe_name, ())})
    aligned = any(e.kind in RAILS for e in blueprint.entities)
    base = dict(technologies=techs, technologies_known=bool(game.unlocks),
                rotation=dict(quarter_turns=not aligned, note="Rails must stay on the two-tile rail grid." if aligned else
                              "Entities, ports and directions turn together."),
                footprint=[blueprint.box.right - blueprint.box.left, blueprint.box.bottom - blueprint.box.top]
                if blueprint.box else None)

    def result(readiness, blockers, proposal=None):
        return dict(base, readiness=readiness, blockers=blockers, proposal=proposal,
                    meaning="Software integration readiness. Not checked in Factorio.")

    if not units:
        return result("unsupported", ["It has no crafting machines."])
    open_furnaces = [u for u in unset if u.entity.kind == "furnace"]
    if not rated and not open_furnaces:
        return result("unsupported", ["No machine has a known rate."])
    if unsupported.get("unknown-entities"):
        blockers = [f"Unknown entities: {unsupported['unknown-entities']}."]
    else:
        blockers = []
    parts = [f"{name}: {n}" for name, n in unsupported.items() if name != "unknown-entities"]
    if parts:
        blockers.append("Not represented in the catalog: " + ", ".join(parts) + ".")
    failed = len(units) - len(rated) - len(open_furnaces)
    if failed:
        blockers.append(f"{failed} machines have no rate.")
    hard = bool(blockers)

    if open_furnaces:
        blockers.append(f"{len(open_furnaces)} furnaces need a recipe annotation.")
    live = [p for p in ports if p["medium"] in ("belt", "pipe", "chest", "inserter") and
            (p["confidence"] != "low" or p["medium"] == "pipe")]
    belts = [p for p in live if p["medium"] == "belt" and p["connected_to_production"]]
    unnamed = [p for p in belts if not p["items"]]
    if unnamed:
        blockers.append(f"{len(unnamed)} belt ports have no determined material.")
    others = [p for p in live if p["medium"] in ("inserter", "chest") and p["kind"] == "in" or p["medium"] == "inserter"]
    if others:
        blockers.append("Some materials enter or leave by an open inserter or chest and need an interface annotation.")
    solid = lambda side: {i for i in production["net"][side] if any(
        i in u.solids_in or i in u.solids_out for u in rated)}
    if not open_furnaces and not unnamed:
        have = lambda kind: {i for p in live if p["kind"] == kind for i in p["items"] or ()}
        for side, kind in (("consumed", "in"), ("produced", "out")):
            lost = sorted(solid(side) - have(kind))
            if lost:
                blockers.append(f"No {'entry' if kind == 'in' else 'exit'} found for {', '.join(lost)}.")
    products = sorted(production["net"]["produced"])
    if len(products) > 1:
        blockers.append("The catalog holds one product per layout. This one makes several.")
        hard = True
    proposal = None
    if len(products) == 1 and not failed and not open_furnaces:
        proposal = propose(blueprint, units, ports, production, products[0], aligned)
    return result("partial" if hard else "manual_annotation" if blockers else "ready", blockers, proposal)


def propose(blueprint, units, ports, production, product, aligned):
    """The adapter contract in README.md. Origin moves to the top left corner, as production_layouts expects."""
    left, top = blueprint.box.left, blueprint.box.top
    steps = {}
    for u in units:
        row = steps.setdefault(u.recipe_name, dict(machine=u.entity.name, machines=0))
        row["machines"] += 1
        if row["machine"] != u.entity.name:
            row["machine"] = None       # the catalog expects one machine type per step
    limit = production["logistics_limited"]
    return dict(
        id=f"blueprint/{blueprint.id}", registered=False, status="blueprint-backed", product=product,
        rate=limit["rates"].get(product) if limit["established"] else production["net"]["produced"][product],
        rate_basis="logistics-limited" if limit["established"] else "theoretical",
        size=[blueprint.box.right - left, blueprint.box.bottom - top], origin=[left, top],
        orientations=[0] if aligned else [0, 90], steps=dict(sorted(steps.items())),
        inputs={i: r for i, r in production["net"]["consumed"].items()},
        ports=[dict(kind=p["kind"], items=p["items"] or [], position=[p["position"][0] - left, p["position"][1] - top],
                    normal=p["normal"], medium=p["medium"], status=p["status"])
               for p in ports if p["medium"] in ("belt", "pipe") and p["confidence"] != "low"
               and p.get("connected_to_production", True)])

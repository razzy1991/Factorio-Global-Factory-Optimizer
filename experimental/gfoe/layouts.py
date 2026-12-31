"""Match checked banks first, then schematic production modules, before siting."""
from dataclasses import dataclass
from fractions import Fraction
from math import inf

from experimental.districts.planner import ACCESS, up

from . import entities, production_layouts
from .rates import belt_equivalents, input_ratios, module_capacity, units_needed


@dataclass(frozen=True)
class Layout:
    id: str
    index: int          # blueprint in the local smelter catalog, see entities.BANKS
    core: tuple         # tiles, long side horizontal, without access space
    machine: str
    product: str
    rate: int           # nominal items/min
    machines: dict      # recipe -> machines built


BANK = "stone-furnace"
LAYOUTS = (
    Layout("stone-iron-bank", 0, (55, 11), BANK, "iron-plate", 900, {"iron-plate": 48}),
    Layout("stone-copper-bank", 0, (55, 11), BANK, "copper-plate", 900, {"copper-plate": 48}),
    Layout("stone-steel-bank", 4, (55, 18), BANK, "steel-plate", 180, {"iron-plate": 48, "steel-plate": 48}),
)
READINESS = {"validated": "construction-ready", "blueprint-backed": "blueprint-backed", "schematic": "schematic"}


def companions(machines):
    """Products a combined layout makes for itself, given the machine planned for each new product.

    Circuits on belted cable have no layout and so no ports, while the paired module makes its own.
    """
    combined = [(l.product, l.machine, l.machines) for l in LAYOUTS]
    combined.append((production_layouts.CIRCUIT, production_layouts.ASSEMBLER,
                     (production_layouts.CIRCUIT, production_layouts.CABLE)))
    return {item for product, machine, items in combined if all(machines.get(k) == machine for k in items)
            for item in items if item != product}


def select(district, growth, room, game):
    """The layout for one district, or None and why. Banks may be partly used, down to half."""
    steps = {step: use for m in district["modules"] for step, use in m["steps"].items()}
    machines = {m["machine"] for m in district["modules"]}
    items = " and ".join(sorted(steps))
    options = [l for l in LAYOUTS if l.machines.keys() == steps.keys()]
    if not options:
        return None, f"No catalog layout for {items} in one district."
    layout = next((l for l in options if machines == {l.machine}), None)
    if not layout:
        return None, f"No catalog layout for {items} with {', '.join(sorted(machines))}."
    changed = entities.bank_mismatch(layout.machines, game)
    if changed:
        return None, changed
    for step, built in layout.machines.items():
        if up(steps[step]["required"] * (1 + growth)) > built:
            return None, "Reserved growth needs more space than one catalog bank."
        if 2 * steps[step]["required"] < built:
            return None, "Less than half of a catalog bank is needed, so a smaller estimate is used."
        if built - steps[step]["machines"] > room.get(step, inf):
            return None, "A full catalog bank would exceed the machine cap."
    return layout, None


def port_loads(spec, steps, feeds, full, planned, belt):
    """Items/min each port of one module must carry. A requirement, never a limit or proof of delivery.

    full: product/min at the ingredient limit. planned: product/min of the busiest module in the plan.
    Equal ports split an item evenly. Two items on one belt take a lane each.
    """
    product = spec["product"]
    made, loads = {product: 1, **feeds}, {product: 1}
    for item, amount in made.items():
        for used, ratio in input_ratios(steps[item].recipe).items():
            if used not in made:
                loads[used] = loads.get(used, 0) + amount * ratio
    rows, groups = [], {}
    for port in spec["ports"]:
        for item in port["items"]:
            groups.setdefault((port["kind"], item), []).append(Fraction(belt, len(port["items"])))
    for (kind, item), shares in groups.items():
        row = dict(kind=kind, item=item, ports=len(shares), planned=None, full=None, belts=None,
                   capacity=float(min(shares)), enough=None)
        if item in loads:       # furnace fuel is not planned
            now, most = (rate * loads[item] / len(shares) for rate in (planned, full))
            row.update(planned=float(now), full=float(most), belts=float(belt_equivalents(most, belt)),
                       enough=now <= min(shares))
        rows.append(row)
    return rows


def fit_schematic(d, production, room, budget, game):
    """Return a mismatch reason without altering the estimate, or install whole repeats."""
    product = d["outputs"][0]["item"]
    spec = production_layouts.layout(product, game=game)
    steps = spec["steps"]
    modules = d["modules"]
    uses = {s: u for m in modules for s, u in m["steps"].items()}
    if spec["product"] != product or steps.keys() != uses.keys() or len(modules) != len(steps):
        return "The schematic needs a different combination of recipes."
    if (spec["output"] == "chests") != ("/row-" in modules[0]["id"]):
        return "Chest storage and belted output are not interchangeable."
    rows = production["required"]["products"]
    exact = production_layouts.module_steps(product, game)
    for m in modules:
        item, = m["steps"]
        step, recipe = steps[item], game.recipes[item]
        if step["machine"] != m["machine"]:
            return f"The schematic needs {step['machine']}, not the selected {m['machine']}."
        if (step["ingredients"] != recipe.ingredients or step["amount"] != recipe.amount
                or step["category"] != recipe.category or exact[item].recipe.seconds != recipe.seconds
                or exact[item].output != rows[item]["per_machine"] * step["machines"]):
            return f"Recipe or machine rate mismatch for {item}."

    # The only internal feed in the catalog is direct cable insertion.
    recipe = game.recipes[product]
    inputs = {i for step in steps.values() for i in step["ingredients"] if i not in steps}
    ports = {i for p in spec["ports"] if p["kind"] == "in" for i in p["items"]}
    fuel = {"coal"} if recipe.category == "smelting" else set()
    if inputs != {f["item"] for f in d["inputs"]} or ports != inputs | fuel:
        return "Ingredient ports do not match the district inputs."
    if any(len(p["items"]) > 2 for p in spec["ports"]):
        return "The schematic can carry only two items on one belt."
    share = uses[product]["share"]
    requested = rows[product]["operating"] * share
    ratios = input_ratios(recipe)
    feeds = {item: ratios[item] for item in sorted(steps.keys() - {product})}
    for item, ratio in feeds.items():
        if (rows[item]["operating"] * uses[item]["share"] != requested * ratio
                or not all(item in m["direct"] for m in modules)):
            return f"The direct {item} ratio does not match the requested rate."
    capacity = module_capacity(product, {item: step.output for item, step in exact.items()}, feeds)
    nominal, limited = capacity.nominal, capacity.limited
    repeats = units_needed(requested, limited)
    total = units_needed(requested, limited, production["headroom"])
    extra = {s: step["machines"] * repeats - uses[s]["machines"] for s, step in steps.items()}
    if any(n < 0 or n > room.get(s, inf) for s, n in extra.items()):
        return "Whole schematic repeats conflict with the required machines or machine cap."
    if total * sum(step["machines"] for step in steps.values()) > budget:
        return "Whole schematic repeats exceed the machine preview limit."

    w, h = spec["width"], spec["height"]
    core = [length + (total - 1) * offset for length, offset in zip((w, h), spec["repeat_offset"])]
    for m in modules:
        item, = m["steps"]
        slots = steps[item]["machines"]
        uses[item]["machines"] = repeats * slots
        m.update(machines=repeats * slots, slots=slots, built_modules=repeats,
                 reserved_modules=total - repeats, module_size=[w, h])
        if item in room:
            room[item] -= extra[item]
    available = production.get("achievable", production["required"])["products"][product]["operating"] * share
    d["headroom"].update(production=round(float(repeats * limited / requested), 4),
                         spatial=round(float(total * limited / requested), 4))
    d.update(core_size=core, size=[n + 2 * ACCESS for n in core], layout_id="schematic-" + product,
             schematic=dict(product=product, repeats=repeats, reserved=total - repeats,
                            reason="Recipe, machine, rate and inputs match.",
                            requested=float(requested), installed=float(nominal * repeats),
                            surplus=float(nominal * repeats - requested),
                            ingredient_limited=float(limited * repeats),
                            achievable=float(min(requested, limited * repeats, available)),
                            utilization=float(requested / (limited * repeats)),
                            last_utilization=float(requested / limited - (repeats - 1)),
                            ports_required=port_loads(spec, exact, feeds, limited, min(requested, limited), game.belt)))


def apply_layouts(result, production, limit, game, choices=None):
    """Give matching districts the catalog size and machine counts. Return reasons for the others."""
    districts, reasons = result["districts"], {}
    rows = production["required"]["products"]
    room = {k: r["machine_cap"] for k, r in rows.items() if r["machine_cap"] is not None}
    growth = result["policy"]["growth"]
    estimates = {}
    for d in districts:
        estimates[d["id"]] = 0
        for m in d["modules"]:
            for step, use in m["steps"].items():
                estimates[d["id"]] += units_needed(rows[step]["operating"] * use["share"],
                                                   rows[step]["per_machine"], production["headroom"])
                if step in room:
                    room[step] -= use["machines"]
    budget = limit - sum(estimates.values())
    for d in districts:
        layout, reason = select(d, growth, room, game)
        before = estimates[d["id"]]
        if not layout:
            product = d["outputs"][0]["item"] if len(d["outputs"]) == 1 else None
            steps = {s for m in d["modules"] for s in m["steps"]}
            if choices and product in choices:
                from .annotations import fit
                reason = fit(d, choices[product], rows, production["headroom"], room, budget + before)
                if not reason:
                    module = d["modules"][0]
                    budget -= module["slots"] * (1 + module["reserved_modules"]) - before
            elif (product in game.recipes and product in production_layouts.PRODUCTS
                    and not any(bank.machines.keys() == steps for bank in LAYOUTS)):
                reason = fit_schematic(d, production, room, budget + before, game)
                if not reason:
                    budget -= sum(m["slots"] * (m["built_modules"] + m["reserved_modules"])
                                  for m in d["modules"]) - before
            if reason:
                reasons[d["id"]] = reason
            continue
        budget -= sum(layout.machines.values()) - before
        for m in d["modules"]:
            (step, use), = m["steps"].items()
            built = layout.machines[step]
            if step in room:
                room[step] -= built - use["machines"]
            use["machines"] = built
            m.update(machines=built, slots=built, built_modules=1, reserved_modules=0, module_size=[55, 11])
        spare = round(min(layout.machines[s] / u["required"] for m in d["modules"] for s, u in m["steps"].items()), 4)
        d["headroom"].update(production=spare, spatial=spare)
        d.update(core_size=list(layout.core), size=[n + 2 * ACCESS for n in layout.core], layout_id=layout.id,
                 catalog=dict(index=layout.index, core=list(layout.core), access=ACCESS))
        if not entities.blueprint(layout.index):
            reasons[d["id"]] = "The pinned catalog blueprint is not available here. Only its dimensions are used."
    for d in districts:
        for m in d["modules"]:
            for use in m["steps"].values():
                use["share"] = float(use["share"])
    result["machines"]["construct"] = sum(m["machines"] for d in districts for m in d["modules"])
    result["area"] = sum(d["size"][0] * d["size"][1] for d in districts)
    return reasons

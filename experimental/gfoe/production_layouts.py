"""Schematic modules shared by the gallery and spatial planner. Never validated banks."""
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction

from .rates import MachineConfig, output_per_min
from .recipes import BUILT_IN, Recipe, machine_config

# Preview-only additions from Factorio base 2.1.25, prototypes/recipe.lua.
ASSEMBLER = "assembling-machine-2"
CABLE, CIRCUIT = "copper-cable", "electronic-circuit"
MALL = ("transport-belt", "inserter", "assembling-machine-1", ASSEMBLER)
PRODUCTS = ("iron-gear-wheel", CABLE, CIRCUIT, "advanced-circuit", "processing-unit",
            "steel-plate", "automation-science-pack", "logistic-science-pack", *MALL)
PREVIEW_RECIPES = {
    "advanced-circuit": Recipe({CIRCUIT: 2, "plastic-bar": 2, CABLE: 4}, seconds=Fraction(6)),
    "processing-unit": Recipe({CIRCUIT: 20, "advanced-circuit": 2, "sulfuric-acid": 5},
                              seconds=Fraction(10), category="crafting-with-fluid"),
}
ORIENTATIONS = (0, 90)


def tile(name, x, y, direction=0):
    return dict(name=name, x=x + .5, y=y + .5, direction=direction)


def port(kind, items, x, y, dx, dy, medium="belt"):
    return dict(kind=kind, items=list(items), position=[x, y], normal=[dx, dy], medium=medium)


def fluid_cell():
    # North-facing fluid input, mixed solid belt on the west, product on the east.
    entities = [dict(tile(ASSEMBLER, 3, 3), recipe="processing-unit"),
                tile("pipe", 3, 0), tile("pipe", 3, 1),
                tile("inserter", 1, 3, 12), tile("inserter", 5, 3, 12)]
    entities.extend(tile("transport-belt", x, y, 8) for x in (0, 6) for y in range(7))
    ports = [port("in", [CIRCUIT, "advanced-circuit"], .5, 0, 0, -1),
             port("in", ["sulfuric-acid"], 3.5, 0, 0, -1, "pipe"),
             port("out", ["processing-unit"], 6.5, 7, 0, 1)]
    return 7, 7, entities, ports


def recipes_for(game):
    return {**PREVIEW_RECIPES, **game.recipes}


def strip(product, game):
    from .entities import rows
    mall, paired = product in MALL, product == CIRCUIT
    machine = "steel-furnace" if product == "steel-plate" else ASSEMBLER
    size = 2 if machine == "steel-furnace" else 3
    columns = 1 if mall else 3
    inputs = list(recipes_for(game)[product].ingredients)
    if machine == "steel-furnace":
        inputs.append("coal")
    extra = len(inputs) > 2
    mid = size + 3 + mall + extra - paired
    width, height = 6 + columns * size, 2 * mid + 1 + paired
    recipes = ([CABLE, CIRCUIT] if paired else [product, product]) * columns
    entities, ports = [], []

    def lane(y, kind, items):
        incoming = kind == "in"
        ports.append(port(kind, items, width if incoming else 0, y + .5, 1 if incoming else -1, 0))
        entities.extend(tile("transport-belt", x, y, 12) for x in range(width))

    # Reuse machine and arm positions. Direct pairs need a separate output
    # across the iron belt, reached by the lower assembler's long arm.
    for e in rows(0, 0, width, 2 * mid + 1, machine, recipes, mall):
        if e["name"] == "transport-belt":
            continue
        if paired and e["name"] == "inserter" and e["y"] > mid + 1 and not e["direction"]:
            e["name"] = "long-handed-inserter"
        entities.append(e)
    if paired:
        lane(0, "in", ["copper-plate"])
        lane(height - 2, "in", ["iron-plate"])
        lane(height - 1, "out", [product])
    else:
        for side in (-1, 1):
            y = mid + side * (size + 3 + mall)
            lane(y, "in", inputs[:2])
            if extra:
                lane(y + side, "in", inputs[2:])
                for i in range(columns):
                    entities.append(tile("long-handed-inserter", 3 + i * size, y - side,
                                         0 if side < 0 else 8))
        if not mall:
            lane(mid, "out", [product])
    return width, height, entities, ports


@dataclass(frozen=True)
class ModuleStep:
    recipe: Recipe
    machine: MachineConfig
    count: int
    output: Fraction        # items/min, everything supplied


def geometry(product, game):
    return fluid_cell() if product == "processing-unit" else strip(product, game)


def exact_steps(entities, game):
    steps, recipes = {}, recipes_for(game)
    counts = Counter((e["recipe"], e["name"]) for e in entities if "recipe" in e)
    for (item, machine), count in counts.items():
        recipe = recipes[item]
        config = machine_config("smelting" if recipe.category == "smelting" else "crafting", machine, game.speeds)
        steps[item] = ModuleStep(recipe, config, count, output_per_min(recipe, config, count))
    return steps


def module_steps(product, game=BUILT_IN):
    """Exact machines and rates of one module. layout() shows the same values as floats."""
    return exact_steps(geometry(product, game)[2], game)


def layout(product, orientation=0, game=BUILT_IN):
    """Return fresh preview geometry and craft-only upper bounds per recipe."""
    if product not in PRODUCTS or orientation not in ORIENTATIONS:
        raise ValueError("Unsupported schematic product or orientation")
    w, h, entities, ports = geometry(product, game)
    if orientation:
        for e in entities:
            e["x"], e["y"] = h - e["y"], e["x"]
            e["direction"] = (e["direction"] + 4) % 16
        for p in ports:
            x, y = p["position"]
            dx, dy = p["normal"]
            p.update(position=[h - y, x], normal=[-dy, dx])
        w, h = h, w

    steps = {item: dict(machine=s.machine.name, machines=s.count, ingredients=s.recipe.ingredients.copy(),
                        amount=s.recipe.amount, seconds=float(s.recipe.seconds), category=s.recipe.category,
                        craft_ceiling_per_min=float(s.output))
             for item, s in exact_steps(entities, game).items()}
    return dict(status="schematic", product=product, orientation=orientation, width=w, height=h,
                entities=entities, reserves=[], ports=ports, steps=steps,
                output="chests" if product in MALL else "belt",
                repeat_offset=[0, h + 2] if orientation else [w + 2, 0])


FLOW = {(0, -1): 0, (1, 0): 4, (0, 1): 8, (-1, 0): 12}


def covered(entities):
    """Tiles under each entity, by top-left corner. Schematic modules hold square entities only."""
    tiles = {}
    for e in entities:
        size = 2 if e["name"].endswith("furnace") else 3 if e["name"].startswith("assembling") else 1
        left, top = int(e["x"] - size / 2), int(e["y"] - size / 2)
        tiles.update({(left + i, top + j): e for i in range(size) for j in range(size)})
    return tiles


def chains(spec, repeats):
    """Join the lanes of neighbouring modules. Return bridge belts, open ports and lanes left apart.

    Module-local tiles, either orientation. `modules` lists the modules behind a port in flow order.
    A lane is joined only when one straight belt runs through the module on a row of its own, so its
    direction and items match the next copy, and nothing stands in the gap.
    """
    ox, oy = spec["repeat_offset"]
    ax, ay = (1, 0) if ox else (0, 1)
    offset, length = ox + oy, spec["width"] if ox else spec["height"]
    tiles = covered(spec["entities"])

    def row(p):
        x, y = p["position"]
        return int(y if ox else x)

    def at(k, side):    # tile k along the repeat direction
        return (k, side) if ox else (side, k)

    def apart(p):
        """Why this lane cannot continue into the next module, or None."""
        dx, dy = p["normal"]
        if p["medium"] != "belt":
            return "Only belts are bridged."
        if not dx * ax + dy * ay:
            return "The lane does not run along the repeat direction."
        side = row(p)
        if any(q is not p and row(q) == side and q["normal"][0] * ax + q["normal"][1] * ay for q in spec["ports"]):
            return "The row carries different items or directions."
        flow = FLOW[(dx, dy) if p["kind"] == "out" else (-dx, -dy)]
        lane = [tiles.get(at(k, side), {}) for k in range(length)]
        if any(e.get("name") != "transport-belt" or e["direction"] != flow for e in lane):
            return "The lane is not one straight belt through the module."
        if any(at(k, side) in tiles or at(k - offset, side) in tiles for k in range(length, offset)):
            return "The gap between modules is blocked."
        return None

    bridges, ports, separate = [], [], []
    for p in spec["ports"]:
        x, y = p["position"]
        ahead = p["normal"][0] * ax + p["normal"][1] * ay > 0     # the open end is the last module
        reason = apart(p) if repeats > 1 else None
        if reason:
            separate.append(dict(kind=p["kind"], items=p["items"], reason=reason))
        if reason or repeats == 1:
            ports.extend(dict(p, position=[x + i * ox, y + i * oy], modules=[i]) for i in range(repeats))
            continue
        end = repeats - 1 if ahead else 0
        inward = sorted(range(repeats), reverse=ahead)
        ports.append(dict(p, position=[x + end * ox, y + end * oy],
                          modules=inward if p["kind"] == "in" else inward[::-1]))
        flow = tiles[at(0, row(p))]["direction"]
        bridges.extend(dict(tile("transport-belt", *at(i * offset + k, row(p)), flow), bridge=True)
                       for i in range(repeats - 1) for k in range(length, offset))
    return bridges, ports, separate


def repeated(match, access, game):
    """Local tile coordinates. The map rotates this entire envelope once."""
    spec = layout(match["product"], game=game)
    entities, reserves = [], []
    dx, dy = spec["repeat_offset"]
    for i in range(match["repeats"] + match["reserved"]):
        x, y = access + i * dx, access + i * dy
        if i >= match["repeats"]:
            reserves.append(dict(x=x, y=y, width=spec["width"], height=spec["height"]))
            continue
        entities.extend(dict(e, x=x + e["x"], y=y + e["y"]) for e in spec["entities"])
    bridges, ports, separate = chains(spec, match["repeats"])
    entities.extend(dict(e, x=access + e["x"], y=access + e["y"]) for e in bridges)
    ports = [dict(p, position=[access + n for n in p["position"]]) for p in ports]
    return dict(status="schematic", entities=entities, reserves=reserves, ports=ports, separate=separate,
                repeat_offset=spec["repeat_offset"])

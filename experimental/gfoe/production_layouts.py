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
    return {**game.recipes, **PREVIEW_RECIPES}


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


def repeated(match, access, game):
    """Local tile coordinates. The map rotates this entire envelope once."""
    spec = layout(match["product"], game=game)
    entities, ports, reserves = [], [], []
    dx, dy = spec["repeat_offset"]
    for i in range(match["repeats"] + match["reserved"]):
        x, y = access + i * dx, access + i * dy
        if i >= match["repeats"]:
            reserves.append(dict(x=x, y=y, width=spec["width"], height=spec["height"]))
            continue
        entities.extend(dict(e, x=x + e["x"], y=y + e["y"]) for e in spec["entities"])
        for port in spec["ports"]:
            u, v = port["position"]
            ports.append(dict(port, position=[x + u, y + v]))
    return dict(status="schematic", entities=entities, reserves=reserves, ports=ports,
                repeat_offset=spec["repeat_offset"])

"""Synthetic production plans. Hand-chosen rates, not output from Production Planner v0.1."""
from .contract import FORMAT

# recipe: (seconds, inputs per craft, outputs per craft)
RECIPES = {
    "iron-plate": (3.2, {"iron-ore": 1}, {"iron-plate": 1}),
    "copper-plate": (3.2, {"copper-ore": 1}, {"copper-plate": 1}),
    "steel-plate": (16, {"iron-plate": 5}, {"steel-plate": 1}),
    "copper-cable": (0.5, {"copper-plate": 1}, {"copper-cable": 2}),
    "iron-gear-wheel": (0.5, {"iron-plate": 2}, {"iron-gear-wheel": 1}),
    "electronic-circuit": (0.5, {"iron-plate": 1, "copper-cable": 3}, {"electronic-circuit": 1}),
    "inserter": (0.5, {"electronic-circuit": 1, "iron-gear-wheel": 1, "iron-plate": 1}, {"inserter": 1}),
    "transport-belt": (0.5, {"iron-gear-wheel": 1, "iron-plate": 1}, {"transport-belt": 2}),
    "underground-belt": (1, {"iron-plate": 10, "transport-belt": 5}, {"underground-belt": 2}),
    "splitter": (1, {"electronic-circuit": 5, "iron-plate": 5, "transport-belt": 4}, {"splitter": 1}),
    "assembling-machine-1": (0.5, {"electronic-circuit": 3, "iron-gear-wheel": 5, "iron-plate": 9},
                             {"assembling-machine-1": 1}),
    "automation-science-pack": (5, {"copper-plate": 1, "iron-gear-wheel": 1}, {"automation-science-pack": 1}),
    "logistic-science-pack": (6, {"inserter": 1, "transport-belt": 1}, {"logistic-science-pack": 1}),
}
STACKS = {"iron-ore": 50, "copper-ore": 50, "iron-plate": 100, "copper-plate": 100, "steel-plate": 100,
          "copper-cable": 200, "iron-gear-wheel": 100, "electronic-circuit": 200}


def step(recipe, rate, category="manufacturing", id=None, **extra):
    """One plan step making `rate` of the recipe's product per minute."""
    seconds, inputs, outputs = RECIPES[recipe]
    crafts = rate / outputs[recipe]
    smelting = category == "processing"
    machine, size, speed = ("stone-furnace", [2, 2], 1) if smelting else ("assembling-machine-2", [3, 3], 0.75)
    if smelting:
        extra.setdefault("module_machines", 48)     # Smelter Optimizer catalog 0
    return dict({
        "id": id or recipe, "recipe": recipe, "category": category, "machine": machine, "machine_size": size,
        "machines": crafts * seconds / speed / 60,
        "inputs": {item: n * crafts for item, n in inputs.items()},
        "outputs": {item: n * crafts for item, n in outputs.items()}}, **extra)


def plan(name, steps, targets, existing=()):
    """Supply every item that no step makes in full from outside the plan."""
    need = dict(targets)
    for s in steps:
        for item, rate in s["inputs"].items():
            need[item] = need.get(item, 0) + rate
    for s in steps:
        for item, rate in s["outputs"].items():
            need[item] = need.get(item, 0) - rate
    return {"format": FORMAT, "name": name, "steps": steps, "targets": targets,
            "supplies": {item: rate for item, rate in need.items() if rate > 1e-6},
            "stacks": STACKS, "existing": list(existing)}


def circuits(rate=900, existing=()):
    """Electronic circuits with their cable. Plates come from existing smelting."""
    return plan("circuits", [step("electronic-circuit", rate), step("copper-cable", 3 * rate)],
                {"electronic-circuit": rate}, existing)


def science(spm=90):
    """Red and green science from ore."""
    circuit, gear = spm, spm + spm + spm / 2
    iron = 2 * gear + circuit + spm + spm / 2
    copper = spm + 1.5 * circuit
    return plan("science", [
        step("automation-science-pack", spm, "science"), step("logistic-science-pack", spm, "science"),
        step("inserter", spm), step("transport-belt", spm), step("electronic-circuit", circuit),
        step("copper-cable", 3 * circuit), step("iron-gear-wheel", gear),
        step("iron-plate", iron, "processing"), step("copper-plate", copper, "processing"),
    ], {"automation-science-pack": spm, "logistic-science-pack": spm})


def mall():
    """A small construction mall. Each product gets a modest refill rate."""
    makes = {"transport-belt": 60 + 50 + 20, "inserter": 20, "underground-belt": 20, "splitter": 5,
             "assembling-machine-1": 4}
    circuit = 20 + 25 + 12
    gear = 65 + 20 + 20
    return plan("mall", [step(r, n, "mall") for r, n in makes.items()] + [
        step("electronic-circuit", circuit), step("copper-cable", 3 * circuit), step("iron-gear-wheel", gear),
    ], {"transport-belt": 60, "inserter": 20, "underground-belt": 20, "splitter": 5, "assembling-machine-1": 4})


EXAMPLES = {"circuits": circuits, "science": science, "mall": mall}

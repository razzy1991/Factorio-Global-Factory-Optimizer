"""Installed machine rates. All rate arithmetic goes through gfoe.rates."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from math import floor

from ..engine import BURNER_KW
from ..rates import MachineConfig, crafts_per_min
from .prototypes import signed, stock

CRAFTERS = {"assembling-machine", "furnace", "rocket-silo"}
SLOWEST = Fraction(-4, 5)


def ranked(rates):
    """Sorted, exact text without zero rows. Same number format as the engine response."""
    return {k: str(Fraction(v)) for k, v in sorted(rates.items()) if v}


@dataclass(eq=False)
class Unit:
    """One crafting machine as built."""
    entity: object
    recipe: object = None               # RecipeSpec
    recipe_name: str | None = None
    recipe_source: str | None = None
    speed: Fraction | None = None
    productivity: Fraction | int = 0
    modules: tuple = ()
    beacons: int = 0
    made: dict = None                   # items/min, None when no rate is known
    used: dict = None

    @property
    def solids_in(self):
        return {i for i in self.recipe.ingredients if i not in self.recipe.fluids} if self.recipe else set()

    @property
    def solids_out(self):
        return {p.name for p in self.recipe.products if not p.fluid} if self.recipe else set()


def fitted(entity, game, notes):
    """Module names in an entity, or None when an effect is unknown. Reads both blueprint formats."""
    items, found = entity.raw.get("items") or {}, Counter()
    if isinstance(items, dict):
        rows = [(name, count, "normal") for name, count in items.items()]
    else:
        rows = [(r["id"]["name"], len(r.get("items", {}).get("in_inventory", ())), r["id"].get("quality", "normal"))
                for r in items]
    known = True
    for name, count, quality in rows:
        if "module" not in name or not count:
            continue        # requested ingredients or fuel
        found[name] += count
        if quality != "normal":
            notes.add("quality", "Only normal quality is supported. No rate is given.", entity.name)
            known = False
        elif name not in game.modules:
            notes.add("unknown-module", "No effect data for this module. No rate is given.", name)
            known = False
    return tuple(sorted(found.items())), known


def beacon_effect(entity, beacons, notes):
    """Speed from the beacons that reach a machine. Checked against the game, see README.md."""
    data = stock()["beacon"]
    box, reach, near = entity.box, data["supply"], []
    for beacon, modules, known in beacons:
        b = beacon.box
        if (b.left - reach < box.right and box.left < b.right + reach
                and b.top - reach < box.bottom and box.top < b.bottom + reach):
            near.append((modules, known))
    if not near:
        return 0, 0, True
    if len(near) > len(data["profile"]):
        notes.add("beacon-count", "More beacons reach this machine than the profile table covers.", entity.name)
        return len(near), 0, False
    share = signed(data["effectivity"]) * signed(data["profile"][len(near) - 1])
    return len(near), share * sum(speed for speed, _ in near), all(known for _, known in near)


def units(blueprint, game, annotations, notes):
    chosen = annotations.get("recipes", {})
    beacons = []
    for e in blueprint.entities:
        if e.kind == "beacon":
            modules, known = fitted(e, game, notes)
            known = known and e.raw.get("quality", "normal") == "normal"
            beacons.append((e, sum(game.modules.get(m, {}).get("speed", 0) * n for m, n in modules), known))
    result = []
    for e in blueprint.entities:
        if e.kind not in CRAFTERS:
            continue
        unit = Unit(e)
        result.append(unit)
        name, unit.recipe_source = e.raw.get("recipe"), "blueprint"
        if not name:
            name, unit.recipe_source = chosen.get(str(e.id), chosen.get(e.name)), "annotation"
        unit.modules, known = fitted(e, game, notes)
        if not name:
            unit.recipe_source = None
            if e.kind == "furnace":
                notes.add("furnace-recipe-open", "A furnace takes its recipe from its input, so a blueprint does not "
                          "say what it makes. Annotate it to get rates.", e.name)
            else:
                notes.add("no-recipe", "No recipe is set.", e.name)
            continue
        unit.recipe_name = name
        if name.startswith("parameter-"):
            notes.add("parameter-recipe", "The recipe is a blueprint parameter, chosen when placed.", e.name)
            continue
        recipe = unit.recipe = game.recipes.get(name)
        if not recipe:
            notes.add("unknown-recipe", "This recipe is not in the prototype data.", name)
            continue
        machine = game.machines.get(e.name)
        if not machine:
            notes.add("unknown-machine", "No crafting speed for this machine in the prototype data.", e.name)
            continue
        if not machine.categories & recipe.categories:
            notes.add("wrong-machine", f"The prototype data does not let {e.name} make this.", name)
            continue
        if e.raw.get("quality", "normal") != "normal" or e.raw.get("recipe_quality", "normal") != "normal":
            notes.add("quality", "Only normal quality is supported. No rate is given.", e.name)
            continue
        if machine.slots is not None and sum(n for _, n in unit.modules) > machine.slots:
            notes.add("too-many-modules", "More modules than this machine has slots. No rate is given.", e.name)
            continue
        unit.beacons, boost, reached = beacon_effect(e, beacons, notes)
        if not known or not reached:
            if not reached:
                notes.add("beacon-unknown", "A beacon in reach has modules or quality without known effects.", e.name)
            continue
        effect = defaultdict(int)
        for module, count in unit.modules:
            for key, value in game.modules[module].items():
                effect[key] += value * count
        if effect["quality"] > 0:
            notes.add("quality-mix", "Quality modules turn part of the output into higher quality. Rates are the total.",
                      e.name)
        # The game keeps four decimals of the summed bonus.
        bonus = Fraction(floor((effect["speed"] + boost) * 10000 + Fraction(1, 2)), 10000)
        unit.speed = machine.speed * (1 + max(SLOWEST, bonus))
        if recipe.productivity:
            unit.productivity = min(effect["productivity"] + machine.productivity, recipe.cap)
        elif effect["productivity"]:
            notes.add("productivity-refused", "This recipe does not take productivity. The bonus is ignored.", name)
        crafts = crafts_per_min(recipe, MachineConfig(e.name, unit.speed))
        unit.used = {item: amount * crafts for item, amount in recipe.ingredients.items()}
        unit.made = defaultdict(Fraction)
        for p in recipe.products:
            unit.made[p.name] += (p.protected + (p.amount - p.protected) * (1 + unit.productivity)) * crafts
        if e.name in BURNER_KW:
            notes.add("fuel-not-counted", "Burner fuel is not part of the consumption.", e.name)
    return result


def total(units, field):
    rates = defaultdict(Fraction)
    for unit in units:
        for item, rate in (getattr(unit, field) or {}).items():
            rates[item] += rate
    return rates


def furnace_options(units, game):
    """What unset furnaces would make on each plain smelting recipe. Options, not a claim."""
    result = {}
    for name, count in sorted(Counter(u.entity.name for u in units
                                      if u.entity.kind == "furnace" and not u.recipe_name).items()):
        machine = game.machines.get(name)
        if machine:
            result[name] = dict(count=count, per_min={
                r.name: str(r.products[0].amount * crafts_per_min(r, MachineConfig(name, machine.speed)) * count)
                for r in sorted(game.recipes.values(), key=lambda r: r.name)
                if "smelting" in r.categories and len(r.products) == 1})
    return result


def summary(units, game, conditional, limited):
    """`conditional` holds ids of machines that will not run nonstop."""
    rated = [u for u in units if u.made is not None]
    made, used = total(rated, "made"), total(rated, "used")
    groups = defaultdict(list)
    for u in units:
        groups[(u.entity.name, u.recipe_name or "", u.modules, u.beacons, u.speed or 0, u.productivity,
                u.entity.id in conditional)].append(u)
    machines = []
    for key, rows in sorted(groups.items(), key=lambda kv: kv[0]):
        u = rows[0]
        machines.append(dict(
            machine=u.entity.name, count=len(rows), recipe=u.recipe_name, recipe_source=u.recipe_source,
            speed=None if u.speed is None else str(Fraction(u.speed)), productivity=str(Fraction(u.productivity)),
            modules=dict(u.modules), beacons=u.beacons, operation="conditional" if key[-1] else "continuous",
            produces=None if u.made is None else ranked(total(rows, "made")),
            consumes=None if u.used is None else ranked(total(rows, "used"))))
    items = made.keys() | used.keys()
    return dict(
        machines=machines, coverage=dict(machines=len(units), with_rates=len(rated)),
        theoretical=dict(basis="Every rated machine supplied and running nonstop.",
                         gross_production=ranked(made), gross_consumption=ranked(used)),
        net=dict(produced=ranked({i: made[i] - used[i] for i in items if made[i] > used[i]}),
                 consumed=ranked({i: used[i] - made[i] for i in items if used[i] > made[i]})),
        internal={i: dict(made=str(made[i]), used=str(used[i]), covered=made[i] >= used[i])
                  for i in sorted(items) if made[i] and used[i]},
        furnace_options=furnace_options(units, game),
        logistics_limited=limited,
        verified_achievable=dict(rates=None, reason="Needs a run in Factorio. Nothing here is a delivery claim."))

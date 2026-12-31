"""What a blueprint is for, from its entities and recipes. Labels only support."""
from collections import Counter

from .logistics import BELTS

MINES = {"mining-drill"}
POWER = {"solar-panel", "accumulator", "generator", "boiler", "reactor", "burner-generator", "fusion-reactor",
         "fusion-generator", "lightning-attractor"}
POLES = {"electric-pole", "power-switch"}
DEFENSE = {"ammo-turret", "electric-turret", "fluid-turret", "artillery-turret", "wall", "gate", "land-mine"}
STOCK = {"locomotive", "cargo-wagon", "fluid-wagon", "artillery-wagon"}
WORDS = {
    "mining": ("mining", "drill", "ore", "pumpjack", "outpost"), "smelting": ("smelt", "furnace", "plate", "steel"),
    "intermediate": ("circuit", "gear", "plastic", "module", "engine"), "finished-items": ("robot", "belt", "inserter"),
    "science": ("science", "lab", "research"), "mall": ("mall", "hub", "shop"),
    "belt-logistics": ("balancer", "belt", "bus", "splitter"), "railway": ("rail", "junction", "intersection", "track"),
    "train-stations": ("station", "unload", "load", "train", "stop"),
    "power": ("power", "solar", "nuclear", "reactor", "steam", "turbine"),
    "defense": ("defense", "wall", "turret", "artillery"),
}
LEVELS = ("low", "medium", "high")
MALL_PRODUCTS = 3


def classify(blueprint, units, game, ports):
    kinds = Counter(e.kind for e in blueprint.entities)
    count = lambda group: sum(kinds[k] for k in group)
    rails = sum(n for k, n in kinds.items() if k and "rail" in k and "signal" not in k)
    found = {}

    def add(category, level, *evidence):
        found[category] = dict(category=category, confidence=level, evidence=list(evidence))

    # Production, from what leaves the blueprint rather than every recipe in it.
    known = [u for u in units if u.recipe]
    used = {i for u in known for i in u.recipe.ingredients}
    made = {p.name for u in known for p in u.recipe.products}
    final = made - used or made
    science = {i for i in final if i.endswith("science-pack")}
    smelted = {p.name for u in known if "smelting" in u.recipe.categories for p in u.recipe.products}
    placed = {i for i in final - science - smelted if game.places(i)}
    parts = final - science - placed - smelted
    furnaces = [u for u in units if u.entity.kind == "furnace"]
    names = lambda items: ", ".join(sorted(items)[:6]) + (f" and {len(items) - 6} more" if len(items) > 6 else "")
    makers = {i: sum(i in u.solids_out for u in known) for i in placed}
    stored = sum(1 for p in ports if p["kind"] == "out" and p["medium"] in ("chest", "logistic") and p["items"]
                 for _ in p["items"])

    if len(placed) >= MALL_PRODUCTS and (stored >= MALL_PRODUCTS or len(placed) > MALL_PRODUCTS and max(makers.values()) <= 2):
        add("mall", "high" if stored >= MALL_PRODUCTS else "medium",
            f"{len(placed)} different placeable products: {names(placed)}.", f"{stored} products end in chests.")
    elif placed:
        add("finished-items", "high", f"Makes placeable items: {names(placed)}.")
    if science:
        add("science", "high", f"Makes {names(science)}.")
    elif kinds["lab"]:
        add("science", "high", f"{kinds['lab']} labs consume science packs.")
    if parts and "mall" not in found:
        add("intermediate", "high", f"Makes items or fluids used in other recipes: {names(parts)}.")
    if furnaces and len(furnaces) >= max(2 if len(units) > 1 else 1, len(units) / 5):
        add("smelting", "high" if len(furnaces) >= len(units) / 2 else "medium",
            f"{len(furnaces)} of {len(units)} crafting machines are furnaces.")

    # Infrastructure. Support entities of a factory do not make it infrastructure.
    if kinds["mining-drill"]:
        add("mining", "high" if not units else "medium", f"{kinds['mining-drill']} mining drills or pumpjacks.")
    trains = [p for p in ports if p["medium"] == "train"]
    if trains or kinds["train-stop"] and rails and (kinds["inserter"] or kinds["pump"]):
        add("train-stations", "high" if trains and kinds["train-stop"] else "medium",
            f"{sum(len(p['positions']) for p in trains)} inserters or pumps reach a rail, {kinds['train-stop']} train stops.")
    elif kinds["train-stop"] and rails:
        add("train-stations", "low", f"{kinds['train-stop']} train stops on rails, nothing to load or unload with.")
    if rails and (rails + kinds["rail-signal"] + kinds["rail-chain-signal"]) * 4 >= len(blueprint.entities):
        add("railway", "high", f"{rails} rail pieces and {kinds['rail-signal'] + kinds['rail-chain-signal']} signals.")
    elif count(STOCK) * 2 > len(blueprint.entities):
        add("railway", "medium", f"{count(STOCK)} locomotives or wagons without track.")
    belts = count(BELTS)
    if belts and not units and not kinds["mining-drill"] and not kinds["lab"] and belts * 2 >= len(blueprint.entities):
        add("belt-logistics", "high" if kinds["splitter"] else "medium",
            f"{belts} belt pieces with {kinds['splitter']} splitters and no machines.")
    power = count(POWER)
    if power and (power * 10 >= len(blueprint.entities) or not units or power >= 3):
        add("power", "high" if not units else "medium", f"{power} generators, panels, boilers, reactors or accumulators.")
    elif blueprint.entities and count(POLES) * 2 > len(blueprint.entities):
        add("power", "medium", f"{count(POLES)} poles make up most of it.")
    guns = count(DEFENSE)
    if guns and (guns * 5 >= len(blueprint.entities) or guns >= 3):
        add("defense", "high" if not units else "medium", f"{guns} turrets, walls, gates or mines.")

    text = " ".join((*blueprint.path, blueprint.label)).lower()
    for category, row in found.items():
        word = next((w for w in WORDS[category] if w in text), None)
        if word:
            row["evidence"].append(f'The label or book mentions "{word}".')
            if row["confidence"] == "low":
                row["confidence"] = "medium"

    # Unrelated jobs in one blueprint. Belts, rails beside a station and smelting for a product are ordinary parts.
    jobs = found.keys() - {"belt-logistics", "railway"}
    if "train-stations" in jobs and jobs & {"intermediate", "smelting", "science", "finished-items", "mall", "mining"}:
        jobs = jobs - {"train-stations"}
    if len(jobs) >= 3 or len(final) >= 6 and len(parts) >= 3 and len(jobs) >= 2:
        add("mixed", "high" if len(jobs) >= 3 else "medium", f"Combines {', '.join(sorted(jobs))}.")
    if not found:
        unknown = kinds[None]
        add("unknown", "low", f"{unknown} of {len(blueprint.entities)} entities have no known type." if unknown else
            "No production, transport, power or defense pattern was found." if blueprint.entities else "It has no entities.")
    order = {"mixed": -1, "mall": 0}
    return sorted(found.values(), key=lambda c: (-LEVELS.index(c["confidence"]) if c["category"] not in order else -9,
                                                 order.get(c["category"], 1), c["category"]))

"""Private, versioned library annotations. Only explicit selections enter a plan."""
import argparse
import json
from contextlib import closing
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

from experimental.districts.planner import ACCESS, GAP

from .blueprints import DEFAULT_PATH, BlueprintCatalog, digest, encode
from .intelligence import SCHEMA, Prototypes, analyze, from_importer
from .production_layouts import PREVIEW_RECIPES
from .rates import units_needed
from .recipes import BUILT_IN

ADVANCED = "advanced-circuit"
PLATES = {"iron-plate", "copper-plate"}


def prototypes(game):
    """Use the same plain recipes, machine speeds and belts as the production solver."""
    advanced = PREVIEW_RECIPES[ADVANCED] if game.source.kind == "built-in" else game.advanced
    if advanced:
        game = replace(game, recipes={**game.recipes, ADVANCED: advanced})
    data = Prototypes.from_catalog(game)
    if game.effects:
        # The solver owns recipe quantities and speeds. Retain the snapshot's
        # module slots, productivity limits and protected yields for installed work.
        effects = Prototypes.from_snapshot(game.effects, game.source.sha256)
        data.modules.update(effects.modules)
        for name, spec in effects.machines.items():
            data.machines[name] = replace(spec, speed=data.machines[name].speed)
        for name, spec in effects.recipes.items():
            data.recipes[name] = replace(spec, seconds=data.recipes[name].seconds,
                                         ingredients=data.recipes[name].ingredients)
    if not advanced:
        del data.recipes[ADVANCED]  # The gallery's preview recipe cannot stand in for a snapshot.
    if not data.source["sha256"]:
        # Built-in tables have no file hash. Include the actual values, including preview recipes.
        values = [game.source.game_version, sorted((k, str(v.seconds), str(v.products[0].amount), sorted(v.categories),
                    sorted((i, str(n)) for i, n in v.ingredients.items())) for k, v in data.recipes.items()),
                  sorted((k, str(v.speed), sorted(v.categories)) for k, v in data.machines.items()),
                  sorted((k, str(v)) for k, v in data.belts.items())]
        data.source["sha256"] = digest(encode(values))
    return data


def inspect(library, blueprint_id, annotations=None, game=BUILT_IN, ref=None):
    item = library.get(blueprint_id, ref)
    return analyze(from_importer(item), prototypes(game), annotations)


def validate(record, annotations):
    if not isinstance(annotations, dict) or annotations.keys() - {"recipes", "ports"}:
        raise ValueError("Expected recipes and/or ports")
    recipes, ports = annotations.get("recipes", {}), annotations.get("ports", [])
    furnaces = {str(e["entity_number"]) for e in record["entities"] if e["name"] == "electric-furnace"}
    if not isinstance(recipes, dict) or any(
            not furnaces or k not in furnaces | {"electric-furnace"} or v not in PLATES
            for k, v in recipes.items()):
        raise ValueError("Expected an iron-plate or copper-plate recipe for an electric furnace")
    if not isinstance(ports, list):
        raise ValueError("Expected a list of ports")
    for port in ports:
        if not isinstance(port, dict) or port.keys() - {"position", "kind", "items", "note"}:
            raise ValueError("Invalid port annotation")
        pos, items = port.get("position"), port.get("items")
        if (port.get("kind") not in ("in", "out") or not isinstance(pos, list) or len(pos) != 2
                or any(type(x) not in (int, float) for x in pos) or not isinstance(port.get("note", ""), str)):
            raise ValueError("Expected a port direction and position")
        if (not isinstance(items, list) or not 1 <= len(items) <= 2
                or any(not isinstance(i, str) or not i for i in items) or len(set(items)) != len(items)):
            raise ValueError("Expected one or two distinct materials per belt")


def save(library, blueprint_id, annotations, game=BUILT_IN, ref=None):
    """Save a revision without changing the entry. Return its selection key and analysis."""
    item = library.get(blueprint_id, ref)
    record = from_importer(item)
    validate(record, annotations)
    result = analyze(record, prototypes(game), annotations)
    verified = result["interfaces"]["verified"]
    if len(verified) != len(annotations.get("ports", [])) or any(p["medium"] != "belt" for p in verified):
        raise ValueError("Each annotation must match a distinct belt port")
    key = digest(encode([blueprint_id, item["ref"], SCHEMA, result["prototypes"]["sha256"], annotations]))
    with closing(library.connect()) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS annotations (
            key TEXT PRIMARY KEY, id TEXT NOT NULL, ref TEXT NOT NULL, schema TEXT NOT NULL,
            prototypes TEXT NOT NULL, notes BLOB NOT NULL, analysis BLOB NOT NULL)""")
        db.execute("INSERT OR IGNORE INTO annotations VALUES (?,?,?,?,?,?,?)",
                   (key, blueprint_id, item["ref"], SCHEMA, result["prototypes"]["sha256"],
                    encode(annotations), encode(result)))
    return key, result


def check_proposal(item, result, game, *, placed=False):
    fit = result["compatibility"]
    if fit["readiness"] != "ready":
        raise ValueError("Blueprint is not ready: " + " ".join(fit["blockers"]))
    proposal = fit["proposal"]
    product = proposal["product"]
    if product not in PLATES | {ADVANCED}:
        raise ValueError("Only electric plate smelting and advanced circuits are supported")
    step = proposal["steps"].get(product, {})
    machine = step.get("machine")
    if (len(proposal["steps"]) != 1 or not machine or
            (product in PLATES and machine != "electric-furnace") or
            (product == ADVANCED and not machine.startswith("assembling-machine-"))):
        raise ValueError("Expected one recipe and machine type")
    if (item["confidence"] != "verified" or not all(float(n).is_integer()
            for n in (item["width"], item["height"])) or proposal["orientations"] != [0, 90]):
        raise ValueError("Expected verified whole-tile geometry with quarter turns")
    if any((m["modules"] and not placed) or m["beacons"] or m["operation"] != "continuous"
           for m in result["production"]["machines"]):
        raise ValueError("Only plain, continuously rated machines are supported")
    ports = proposal["ports"]
    for kind, expected in (("in", set(game.recipes[product].ingredients)), ("out", {product})):
        if {i for p in ports if p["kind"] == kind for i in p["items"]} != expected:
            raise ValueError("Port materials do not match the recipe")
    if any(p["medium"] != "belt" or not p["items"] or len(p["items"]) > 2
           or p["kind"] not in ("in", "out") for p in ports):
        raise ValueError("Expected named belt ports")
    return proposal


def has_annotations(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE name='annotations'").fetchone() is not None


def revision_notes(schema, source, notes, data):
    if schema != SCHEMA or source != data.source["sha256"]:
        raise ValueError("Annotations use different analysis or game data. Save again for this plan.")
    return json.loads(notes)


def load_revision(db, key, data):
    if not has_annotations(db):
        raise ValueError("No saved blueprint annotations")
    row = db.execute("SELECT id, ref, schema, prototypes, notes FROM annotations WHERE key=?",
                     (key,)).fetchone()
    if not row:
        raise ValueError("Unknown annotation key")
    blueprint_id, ref, schema, source, notes = row
    return blueprint_id, ref, revision_notes(schema, source, notes, data)


def enable_recipe(game, product):
    if product != ADVANCED:
        return game
    recipe = PREVIEW_RECIPES[ADVANCED] if game.source.kind == "built-in" else game.advanced
    if not recipe or recipe.ingredients.keys() != PREVIEW_RECIPES[ADVANCED].ingredients.keys():
        raise ValueError("This game lacks a supported advanced-circuit recipe")
    return replace(game, recipes={**game.recipes, ADVANCED: recipe})


def select(library, keys, game):
    """Reanalyze against the plan, never install a cached rate or caller-supplied proposal."""
    data, choices = prototypes(game), {}
    with closing(library.connect()) as db:
        for key in keys:
            blueprint_id, ref, notes = load_revision(db, key, data)
            item = library.get(blueprint_id, ref)
            result = analyze(from_importer(item), data, notes)
            proposal = check_proposal(item, result, data)
            product = proposal["product"]
            if product in choices or (product in PLATES and PLATES.intersection(choices)):
                raise ValueError("Select at most one electric column and one advanced-circuit module")
            game = enable_recipe(game, product)
            choices[product] = (item, proposal)
    return game, choices


def fit(district, choice, rows, growth, room, budget):
    """Install one whole module per matching district, with empty space for growth."""
    item, proposal = choice
    product = proposal["product"]
    step = proposal["steps"][product]
    modules = district["modules"]
    if (len(modules) != 1 or modules[0]["steps"].keys() != {product}
            or modules[0]["machine"] != step["machine"] or len(district["outputs"]) != 1
            or {p["item"] for p in district["inputs"]} != proposal["inputs"].keys()):
        return "The blueprint needs a separate district with matching machines and inputs."
    module = modules[0]
    use = module["steps"][product]
    required = rows[product]["operating"] * use["share"]
    rate = Fraction(proposal["rate"])
    slots = step["machines"]
    extra = slots - use["machines"]
    if required > rate or slots * rows[product]["per_machine"] != rate:
        return "The blueprint cannot supply this district at the plan's machine and belt rates."
    if extra > room.get(product, float("inf")) or extra < 0:
        return "The blueprint exceeds the machine cap."
    total = units_needed(required, rate, growth)
    if slots * total > budget:
        return "The blueprint and reserves exceed the machine preview limit."
    if product in room:
        room[product] -= extra
    w, h = int(item["width"]), int(item["height"])
    core = [w + (total - 1) * (w + GAP), h]
    use["machines"] = slots
    module.update(machines=slots, slots=slots, built_modules=1, reserved_modules=total - 1, module_size=[w, h])
    district.update(core_size=core, size=[n + 2 * ACCESS for n in core], layout_id=proposal["id"])
    district["headroom"].update(production=round(float(rate / required), 4),
                                spatial=round(float(total * rate / required), 4))


def preview(district, choice):
    item, proposal = choice
    w, h = district["modules"][0]["module_size"]
    entities = [dict(name=e["name"], x=e["x"] + ACCESS, y=e["y"] + ACCESS, direction=e["direction"])
                for e in item["layout"]["entities"]]
    for e in entities:
        if e["name"] == proposal["steps"][proposal["product"]]["machine"]:
            e["recipe"] = proposal["product"]
    x, y = proposal["origin"]
    ports = [dict(kind=p["kind"], medium=p["medium"], normal=p["normal"], items=p["items"],
                  position=[p["position"][0] + x + ACCESS, p["position"][1] + y + ACCESS])
             for p in proposal["ports"]]
    reserves = [dict(x=ACCESS + i * (w + GAP), y=ACCESS, width=w, height=h)
                for i in range(1, district["modules"][0]["reserved_modules"] + 1)]
    return dict(status="blueprint-backed", entities=entities, ports=ports, reserves=reserves)


def main():
    from .engine import engine_plan
    from .game_catalog import load

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--game-data", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    for name in ("inspect", "save"):
        cmd = commands.add_parser(name)
        cmd.add_argument("id")
        cmd.add_argument("--ref")
        if name == "save":
            cmd.add_argument("file", type=Path)
    plan = commands.add_parser("plan")
    plan.add_argument("file", type=Path)
    plan.add_argument("keys", nargs="+")
    args = parser.parse_args()
    library = BlueprintCatalog(args.library)
    try:
        game = load(args.game_data) if args.game_data else BUILT_IN
        if args.command == "list":
            result = library.entries()
        elif args.command == "inspect":
            result = inspect(library, args.id, game=game, ref=args.ref)
        elif args.command == "save":
            key, result = save(library, args.id, json.loads(args.file.read_bytes()), game, args.ref)
            result = dict(key=key, analysis=result)
        else:
            result = engine_plan(json.loads(args.file.read_bytes()), game, library=library, annotations=args.keys)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (KeyError, ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

"""Read planner placements as transient reservations and reusable production."""
import re
from collections import defaultdict
from contextlib import closing
from fractions import Fraction
from math import ceil, floor

from .annotations import check_proposal, enable_recipe, has_annotations, load_revision, prototypes, revision_notes
from .blueprints import BlueprintCatalog
from .extract import require
from .intelligence import analyze, from_importer
from .model import overlaps
from .preview_map import extent, masks
from .spatial import coverage, obstruction

RECT = {"x", "y", "width", "height"}
REQUIRED = RECT | {"id", "blueprint", "ref", "orientation"}
BLOCKED = (ValueError, TypeError, KeyError, AttributeError, IndexError)


def placements(rows):
    """The saved planner's blueprints array, with an optional revision per instance."""
    require(isinstance(rows, list) and len(rows) <= 64, "Expected up to 64 placed blueprints")
    seen = set()
    for p in rows:
        require(isinstance(p, dict) and REQUIRED <= p.keys() <= REQUIRED | {"annotation", "name", "estimated"},
                "Expected a saved blueprint placement and optional annotation")
        key = p["id"]
        require(isinstance(key, str) and re.fullmatch(r"blueprint-[1-9][0-9]{0,8}", key) and key not in seen,
                "Expected a unique blueprint instance ID")
        seen.add(key)
        for field in ("blueprint", "ref", "annotation"):
            if field in p:
                require(isinstance(p[field], str) and re.fullmatch("[a-f0-9]{64}", p[field]),
                        f"{key}: invalid {field}")
        require(all(type(p[k]) is int for k in RECT | {"orientation"}) and p["width"] > 0 and p["height"] > 0
                and p["orientation"] in (0, 90, 180, 270), f"{key}: invalid footprint or orientation")
        require(type(p.get("estimated", False)) is bool and isinstance(p.get("name", ""), str),
                f"{key}: invalid placement metadata")
    return sorted(rows, key=lambda p: p["id"])


def world_ports(p, item, analysis):
    """Importer coordinates start at the envelope, including floor tiles."""
    left, top, right, bottom = item["box"]
    w, h = ceil(right) - floor(left), ceil(bottom) - floor(top)
    turns = p["orientation"] // 90
    size = (h, w) if turns % 2 else (w, h)
    require(size == (p["width"], p["height"]), "Saved footprint differs from the library copy")
    ports = []
    for group in analysis["interfaces"].values():
        for port in group:
            if port["medium"] != "belt" or not port["connected_to_production"] or port["confidence"] == "low":
                continue
            x, y = port["position"]
            x, y = x + left - floor(left), y + top - floor(top)
            dx, dy = port["normal"]
            width, height = w, h
            for _ in range(turns):
                x, y = height - y, x
                dx, dy = -dy, dx
                width, height = height, width
            ports.append(dict(instance=p["id"], position=[p["x"] + x, p["y"] + y], normal=[dx, dy],
                              **{k: port[k] for k in ("kind", "medium", "items", "capacity_per_min", "status")}))
    return ports


def check_settings(record, machines, game):
    names = {m["machine"] for m in machines}
    for entity in record["entities"]:
        require(entity.get("quality", "normal") == "normal", "Only normal quality is supported")
        if entity["name"] in names:
            items = entity.get("items") or {}
            if isinstance(items, dict):
                require(all(type(v) is int and v > 0 for v in items.values()), "Invalid module counts")
            else:
                slots = [slot["stack"] for item in items for slot in item["items"]["in_inventory"]]
                count = game.effects["entities"][entity["name"]].get("module_slots", 0) if game.effects else 0
                require(len(slots) == len(set(slots)) and all(type(n) is int and 0 <= n < count for n in slots),
                        "Invalid or duplicate module slots")
    if not game.effects:
        return
    for machine in machines:
        entity = game.effects["entities"][machine["machine"]]
        recipe = game.effects["recipes"][machine["recipe"]]
        require(entity.get("fixed_recipe", machine["recipe"]) == machine["recipe"], "Machine has a different fixed recipe")
        for name in machine["modules"]:
            module = game.effects["items"][name]
            require("module_slots" in entity, "Unknown module slot count")
            for owner in (entity, recipe):
                allowed = owner.get("allowed_effects", {})
                require(all(allowed.get(k, True) for k, v in module["module_effects"].items() if v),
                        f"Unsupported effects for {name}")
                categories = owner.get("allowed_module_categories")
                require(not categories or categories.get(module.get("category"), False),
                        f"Unsupported module category for {name}")


def recognize(p, report, library, db, data, game):
    try:
        item = library.get(p["blueprint"], p["ref"])
    except KeyError:
        raise ValueError("Blueprint or source copy missing from the local library") from None
    notes = None
    if "annotation" in p:
        key, ref, notes = load_revision(db, p["annotation"], data)
        require((key, ref) == (p["blueprint"], p["ref"]), "Annotation belongs to another blueprint or copy")
    return recognize_item(item, notes, data, game, report, p)


def recognize_item(item, notes, data, game, report, placement=None):
    """Check production independently of map position. Only placements need world ports."""
    record = from_importer(item)
    result = analyze(record, data, notes)
    production = result["production"]
    report.update(machines=production["machines"], diagnostics=result["diagnostics"],
                  readiness=result["compatibility"]["readiness"])
    if placement is not None:
        report["ports"] = world_ports(placement, item, result)
    require(not (placement and placement.get("estimated")) and all(n == int(n) for n in item["box"]),
            "Expected a verified tile-aligned footprint")
    for entity in item["layout"]["entities"]:
        _, w, h = data.shape(entity["name"])
        if entity["direction"] in (4, 12):
            w, h = h, w
        require((w, h) == (entity["width"], entity["height"]), "Library and analyzer geometry disagree")
    for diagnostic in result["diagnostics"]:
        if diagnostic["code"] in ("quality", "quality-mix", "productivity-refused", "unknown-module",
                                  "fuel-not-counted", "annotation-unmatched"):
            raise ValueError(diagnostic["message"])
    proposal = check_proposal(item, result, data, placed=True)
    check_settings(record, production["machines"], game)
    product = proposal["product"]
    game = enable_recipe(game, product)
    rated = Fraction(production["net"]["produced"][product])
    usable = Fraction(proposal["rate"])
    require(0 < usable <= rated, "No positive compatible production rate")
    ratios = {k: Fraction(v) / rated for k, v in proposal["inputs"].items()}
    report.update(product=product, theoretical=str(rated), installed=str(usable), rate_basis=proposal["rate_basis"],
                  inputs={k: str(v * usable) for k, v in ratios.items()}, assumptions=result["limitations"])
    return game, (usable, ratios)


def revisions(library, blueprint_id, ref, game):
    """List saved choices for one copy, newest first, using the same checks as a plan."""
    item = library.get(blueprint_id, ref)
    with closing(library.connect()) as db:
        if not has_annotations(db):
            return []
        rows = db.execute("""SELECT key, schema, prototypes, notes FROM annotations
                             WHERE id=? AND ref=? ORDER BY rowid DESC""", (blueprint_id, ref)).fetchall()
    if not rows:
        return []
    data = prototypes(game)
    choices = []
    for key, schema, source, raw in rows:
        report = {}
        try:
            notes = revision_notes(schema, source, raw, data)
            recognize_item(item, notes, data, game, report)
        except BLOCKED:
            choices.append(dict(key=key, usable=False, product=None, rate=None))
        else:
            choices.append(dict(key=key, usable=True, product=report["product"], rate=report["installed"]))
    return choices


def resolve(rows, world, options, game, library):
    """Reserve every footprint. Only unobstructed, compatible instances enter the solver."""
    rows = placements(rows)
    reports, reuse = [], defaultdict(list)
    if not rows:
        return game, reports, reuse
    library = library or BlueprintCatalog()
    data = prototypes(game)
    free, _ = masks(world, options)
    with closing(library.connect()) as db:
        for p in rows:
            report = dict(p, installed="0", operating="0", operating_inputs={}, inputs={}, ports=[],
                          machines=[], blockers=[], diagnostics=[], assumptions=[])
            reports.append(report)
            box = extent(p)
            try:
                require(not any(q is not p and overlaps(box, extent(q)) for q in rows),
                        "Overlapping blueprint placements")
                x, y, right, bottom = box
                left, top, max_x, max_y = free.bounds
                require(left <= x and top <= y and right <= max_x and bottom <= max_y, "Outside the scanned map")
                if coverage(free, box) != p["width"] * p["height"]:
                    raise ValueError(obstruction(world, options, [], box))
                game, batch = recognize(p, report, library, db, data, game)
                reuse[report["product"]].append(batch)
            except BLOCKED as exc:
                report["blockers"].append(str(exc))
    # The normalized world is local to this plan. These rectangles
    # must never be saved as permanent management reservations.
    world["structures"].extend(dict(p, kind="reserved", name=p["id"]) for p in rows)
    return game, reports, reuse


def allocate(reports, products):
    """Attribute requested idle work in the same order as production.consumption."""
    remaining = {}
    for report in reports:
        product = report.get("product")
        if product not in products:
            continue
        row = products[product]
        if product not in remaining:
            declared = row["surplus"] - sum(Fraction(r["installed"]) for r in reports if r.get("product") == product)
            remaining[product] = max(0, row["surplus_used"] - declared)
        capacity = Fraction(report["installed"])
        used = min(capacity, remaining[product])
        remaining[product] -= used
        report.update(operating=str(used), operating_inputs={k: str(Fraction(v) * used / capacity)
                                                              for k, v in report["inputs"].items()})

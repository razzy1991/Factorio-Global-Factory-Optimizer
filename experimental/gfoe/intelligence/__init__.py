"""Blueprint intelligence: what a blueprint does and how it connects. Contract and limits: README.md."""
from . import classify, compatibility, production
from .contract import Notes, from_importer, read
from .logistics import Site
from .prototypes import Prototypes

SCHEMA = "gfoe-blueprint-analysis/0.1"
LIMITATIONS = (
    "Rates assume every rated machine is supplied and runs nonstop. Nothing is simulated.",
    "Inserter speed, belt lanes, power, fuel, spoilage and research bonuses are not modeled.",
    "Circuit conditions, robot delivery, train schedules and fluid flow are named, not evaluated.",
    "Candidate ports come from geometry. Only an annotation makes a port verified.",
)

__all__ = ["SCHEMA", "Prototypes", "analyze", "from_importer"]


def analyze(record, game=None, annotations=None):
    """One JSON-ready analysis of an importer record. Pure: no files, no changes to the record.

    annotations: {"ports": [{position, kind, items, note}], "recipes": {entity number or machine name: recipe}}
    """
    game, annotations, notes = game or Prototypes.from_catalog(), annotations or {}, Notes()
    blueprint = read(record, game, notes)
    units = production.units(blueprint, game, annotations, notes)
    site = Site(blueprint, units, game, notes)
    ports = site.interfaces()
    verify(ports, annotations.get("ports", ()), notes)
    found, sections = site.findings(ports)
    conditional = site.conditional()
    rates = production.summary(units, game, conditional, site.limited(ports))
    kinds = classify.classify(blueprint, units, game, ports)
    if any(k["category"] == "mall" for k in kinds):
        notes.add("mall-not-continuous", "Mall machines stop when their chests are full. Rates are installed capacity, "
                  "not demand.")
    unsupported = compatibility.features(blueprint, units)
    fit = compatibility.assess(blueprint, units, game, ports, unsupported, rates)
    linked = {m[2][1] for m in site.moves if m[2][0] == "unit"} | {m[1][1] for m in site.moves if m[1][0] == "unit"}
    for p in ports:
        p.pop("line", None)
    return dict(
        schema=SCHEMA, blueprint_id=blueprint.id, prototypes=game.source,
        classification=kinds, production=rates,
        interfaces=dict(verified=[p for p in ports if p["status"] == "verified"],
                        candidates=[p for p in ports if p["status"] == "candidate"]),
        logistics=dict(belts=site.belts_summary(), sections=sections, findings=found,
                       coverage=dict(inserters=sum(e.kind == "inserter" for e in blueprint.entities),
                                     inserters_followed=len(site.moves) - site.drills, drills_linked=site.drills, machines=len(units),
                                     machines_linked=len(linked))),
        compatibility=fit, unsupported=unsupported, diagnostics=notes.sorted(), limitations=list(LIMITATIONS))


def verify(ports, rows, notes):
    """A person's word turns a matching candidate into a verified port. Nothing else does."""
    for row in rows:
        match = next((p for p in ports if p["position"] == list(row["position"])
                      and p["kind"] in (row["kind"], "unknown", "bidirectional")), None)
        if not match:
            notes.add("annotation-unmatched", "No candidate port at the annotated position and direction.",
                      f"{row['kind']} {row['position'][0]}, {row['position'][1]}")
            continue
        match.update(status="verified", kind=row["kind"], confidence="high", possible_items=[],
                     items=sorted(row["items"]) if row.get("items") else match["items"],
                     evidence="Annotated by a person. " + row.get("note", match["evidence"]))

"""What the importer hands over. See README.md. Reads one record, never decodes or stores blueprints."""
from collections import namedtuple
from dataclasses import dataclass, field

STEPS = {0: (0, -1), 4: (1, 0), 8: (0, 1), 12: (-1, 0)}

Box = namedtuple("Box", "left top right bottom")        # exclusive right and bottom, in tiles


# Factorio 1.x names that 2.0 changed. Rails kept their old shape under a new name.
MODULES = {f"effectivity-module{n}": f"efficiency-module{n}" for n in ("", "-2", "-3")}
RENAMED = {
    **MODULES, "stack-inserter": "bulk-inserter", "stack-filter-inserter": "bulk-inserter",
    "filter-inserter": "fast-inserter",
    **{f"logistic-chest-{n}": f"{n}-chest" for n in ("active-provider", "passive-provider", "storage", "buffer", "requester")},
}
RAILS = {"straight-rail": "legacy-straight-rail", "curved-rail": "legacy-curved-rail"}


def renamed(value):
    """A copy with 1.x names replaced, in names, recipes and module counts."""
    if isinstance(value, dict):
        return {RENAMED.get(k, k): RENAMED.get(v, v) if k in ("name", "recipe") and isinstance(v, str) else renamed(v)
                for k, v in value.items()}
    return [renamed(v) for v in value] if isinstance(value, list) else value


def from_importer(item):
    """A record from BlueprintCatalog.get: its normalized geometry joined with the original settings."""
    originals = {e["entity_number"]: e for e in item["original"]["blueprint"].get("entities", [])}
    old, entities = item["major"] == 1, []
    for row in item["layout"]["entities"]:
        raw = originals[row["id"]]
        if old:
            raw = renamed(raw)
            raw["name"] = RAILS.get(raw["name"], raw["name"])
        entities.append(dict(raw, position=dict(x=row["x"], y=row["y"]), direction=row["direction"]))
    return dict(id=item["id"], label=item["original"]["blueprint"].get("label", ""), path=list(item["path"]),
                entities=entities)


class Notes(list):
    """Diagnostics, one row per code and subject with a count."""

    def add(self, code, message, subject=None):
        for row in self:
            if (row["code"], row["subject"]) == (code, subject):
                row["count"] += 1
                return
        self.append(dict(code=code, subject=subject, count=1, message=message))

    def sorted(self):
        return sorted(self, key=lambda r: (r["code"], r["subject"] or "", r["message"]))


@dataclass(frozen=True, eq=False)
class Entity:
    id: int
    name: str
    kind: str | None        # prototype type, None when unknown
    x: float                # center
    y: float
    direction: int          # 0-15, north is 0 and east is 4
    width: int
    height: int
    raw: dict = field(repr=False)       # the blueprint's own fields

    @property
    def box(self):
        left, top = round(self.x - self.width / 2), round(self.y - self.height / 2)
        return Box(left, top, left + self.width, top + self.height)

    @property
    def tiles(self):
        left, top, right, bottom = self.box
        return [(x, y) for y in range(top, bottom) for x in range(left, right)]

    @property
    def step(self):
        """Tile step for a cardinal direction, else None."""
        return STEPS.get(self.direction)


@dataclass(frozen=True)
class Blueprint:
    id: str
    label: str
    path: tuple
    entities: tuple
    box: Box | None


def read(record, game, notes):
    """Check the record and give every entity a type and a size. The record is not changed."""
    if not isinstance(record, dict) or not isinstance(record.get("id"), str) or not record["id"]:
        raise ValueError("A blueprint record needs a stable text id")
    if not isinstance(record.get("entities"), (list, tuple)):
        raise ValueError("A blueprint record needs a list of entities")
    entities = []
    for i, raw in enumerate(record["entities"]):
        try:
            name, x, y = raw["name"], raw["position"]["x"], raw["position"]["y"]
            number, direction = raw.get("entity_number", i + 1), raw.get("direction", 0)
        except (KeyError, TypeError, AttributeError):
            raise ValueError(f"Entity {i + 1} needs a name and a position") from None
        if type(direction) is not int or not 0 <= direction < 16:
            raise ValueError(f"Entity {i + 1} direction must be 0-15, not {direction!r}")
        kind, width, height = game.shape(name)
        if kind is None:
            notes.add("unknown-entity", "No type or size for this entity. It is treated as one tile.", name)
        if direction in (4, 12):
            width, height = height, width
        entities.append(Entity(number, name, kind, x, y, direction, width, height, raw))
    if len({e.id for e in entities}) != len(entities):
        raise ValueError("Entity numbers must be unique")
    entities.sort(key=lambda e: (e.y, e.x, e.name, e.direction, e.id))
    boxes = [e.box for e in entities]
    box = Box(min(b.left for b in boxes), min(b.top for b in boxes),
              max(b.right for b in boxes), max(b.bottom for b in boxes)) if boxes else None
    return Blueprint(record["id"], record.get("label") or "", tuple(record.get("path") or ()), tuple(entities), box)

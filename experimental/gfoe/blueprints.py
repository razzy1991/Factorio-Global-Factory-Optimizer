"""Local Blueprint Library. See BLUEPRINTS.md for the v1 storage and read contract."""
import base64
import hashlib
import json
import math
import sqlite3
import zlib
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from time import perf_counter

from .connectors import unpack
from .footprints import geometry
from .production import unique_fields

DEFAULT_PATH = Path.home() / ".gfoe" / "blueprints.sqlite3"


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def parse(text):
    text = text.strip().lstrip("\ufeff")
    raw = text if text.startswith(("{", "[")) else unpack("".join(text.split()))
    return json.loads(raw, object_pairs_hook=unique_fields)


def walk(entry, path=(), slots=(), inherited=None):
    """Yield leaves including bad siblings. Book nodes themselves aren't counted."""
    if isinstance(entry, dict) and "blueprint_book" in entry:
        book = entry["blueprint_book"]
        if len(path) >= 100:
            yield path, slots, None, None, "Book nesting exceeds 100 levels"
            return
        if not isinstance(book, dict) or not isinstance(book.get("blueprints", []), list):
            yield path, slots, None, None, "Invalid blueprint book"
            return
        label = book.get("label")
        title = label if isinstance(label, str) and label else "Untitled book"
        for i, child in enumerate(book.get("blueprints", [])):
            slot = child.get("index", i) if isinstance(child, dict) else i
            if type(slot) is not int:
                slot = i
            yield from walk(child, (*path, title), (*slots, slot), book.get("version", inherited))
    elif isinstance(entry, dict) and "blueprint" in entry:
        yield path, slots, entry["blueprint"], inherited, None
    elif isinstance(entry, dict) and (kinds := sorted(entry.keys() - {"index"})):
        yield path, slots, None, None, "Unsupported " + ", ".join(kinds)
    else:
        yield path, slots, None, None, "Invalid entry, expected a blueprint or book"


def validate(bp):
    if not isinstance(bp, dict):
        raise ValueError("Blueprint must be an object")
    if bp.get("item", "blueprint") != "blueprint" or not any(k in bp for k in ("item", "entities", "tiles")):
        raise ValueError("Missing blueprint item, entities or tiles")
    for key in ("label", "description"):
        if key in bp and not isinstance(bp[key], str):
            raise ValueError(f"Invalid {key}")
    for key in ("entities", "tiles", "wires", "schedules", "stock_connections", "icons"):
        if not isinstance(bp.get(key, []), list):
            raise ValueError(f"Expected an array for {key}")
    for kind in ("entities", "tiles"):
        for row in bp.get(kind, []):
            if not isinstance(row, dict) or not isinstance(row.get("name"), str) or not row["name"]:
                raise ValueError(f"Invalid name in {kind}")
            point = row.get("position")
            if not isinstance(point, dict) or any(type(point.get(k)) not in (int, float)
                                                  or not math.isfinite(point[k]) for k in "xy"):
                raise ValueError(f"Invalid position for {row['name']}")
    ids = [e.get("entity_number") for e in bp.get("entities", [])]
    if any(type(i) is not int or i <= 0 for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("Expected unique positive entity numbers")


def fingerprint(bp, version):
    """Canonicalize only presentation, translation and entity identity. Never edit bp."""
    data = {k: v for k, v in bp.items() if k not in ("label", "description", "icons")}
    data["version"] = version
    rows = bp.get("entities", []) + bp.get("tiles", [])
    origin = {k: Decimal(str(min((r["position"][k] for r in rows), default=0))) for k in "xy"}

    def local(row):
        p = row["position"].copy()
        for k in "xy":
            # Don't round small but meaningful differences in fractional tile positions.
            v = Decimal(str(p[k])) - origin[k]
            p[k] = str(v.normalize()) if v else "0"
        return dict(row, position=p)

    if "tiles" in bp:
        data["tiles"] = [local(t) for t in bp["tiles"]]
    entities = [local(e) for e in bp.get("entities", [])]
    # Include configuration as a tie-breaker for entities on different layers at one point.
    entities.sort(key=lambda e: (e["position"]["x"], e["position"]["y"], e["name"],
                                 encode({k: v for k, v in e.items()
                                         if k not in ("entity_number", "connections", "neighbours")})))
    numbers = {e["entity_number"]: i for i, e in enumerate(entities, 1)}

    def ref(n):
        if type(n) is not int or n not in numbers:
            raise ValueError(f"Invalid entity reference {n!r}")
        return numbers[n]

    def connections(value):
        if isinstance(value, list):
            return [connections(item) for item in value]
        if isinstance(value, dict):
            return {k: ref(v) if k == "entity_id" else connections(v) for k, v in value.items()}
        return value

    for e in entities:
        e["entity_number"] = ref(e["entity_number"])
        if "connections" in e:
            if not isinstance(e["connections"], dict):
                raise ValueError("Invalid connections")
            e["connections"] = connections(e["connections"])
        if "neighbours" in e:
            e["neighbours"] = sorted(map(ref, e["neighbours"]))
    if "entities" in bp:
        data["entities"] = entities
    if "wires" in bp:
        wires = []
        for a, plug, b, socket in bp["wires"]:
            wires.append(min([ref(a), plug, ref(b), socket], [ref(b), socket, ref(a), plug]))
        data["wires"] = sorted(wires)
    if "schedules" in bp:
        data["schedules"] = [dict(s, locomotives=sorted(map(ref, s["locomotives"]))) for s in bp["schedules"]]
    if "stock_connections" in bp:
        data["stock_connections"] = [{k: ref(v) if k in ("stock", "front", "back") else v
                                      for k, v in link.items()} for link in bp["stock_connections"]]
    return digest(encode(data))


class BlueprintCatalog:
    """One transaction per import. Index reads never inflate payloads or previews."""

    def __init__(self, path=DEFAULT_PATH, prototypes=None):
        self.path = Path(path)
        self.prototypes = prototypes or {}

    def connect(self):
        self.path.parent.mkdir(exist_ok=True, parents=True)
        db = sqlite3.connect(self.path, timeout=30)
        version, = db.execute("PRAGMA user_version").fetchone()
        if version == 0:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS entries (
                    ref TEXT PRIMARY KEY, id TEXT NOT NULL, summary TEXT NOT NULL,
                    original BLOB NOT NULL, layout BLOB NOT NULL
                );
                CREATE INDEX IF NOT EXISTS by_id ON entries(id);
                PRAGMA user_version=1;
            """)
        elif version != 1:
            db.close()
            raise ValueError(f"Unsupported blueprint catalog version {version}")
        return db

    def import_text(self, source, text):
        start = perf_counter()
        if not isinstance(source, str) or not source.strip() or not isinstance(text, str):
            raise ValueError("Expected a library name and blueprint text")
        root = parse(text)
        report = dict(encountered=0, imported=0, added=0, duplicates=0, unsupported=0, failed=0, diagnostics=[])
        with closing(self.connect()) as db, db:
            for path, slots, bp, inherited, problem in walk(root):
                report["encountered"] += 1
                try:
                    if problem:
                        raise ValueError(problem)
                    validate(bp)
                    version = bp.get("version", inherited)
                    if version is not None and (type(version) is not int or not 0 <= version < 2**64):
                        raise ValueError("Invalid Factorio version")
                    major = (version or 0) >> 48
                    summary, layout = geometry(bp, major, self.prototypes)
                    original = encode({"blueprint": bp})
                    key = fingerprint(bp, version)
                    ref = digest(encode([source, path, slots, key, digest(original)]))
                    summary.update(id=key, fingerprint=key, ref=ref, source=source, path=path, slots=slots,
                                   name=bp.get("label") or "Untitled blueprint", description=bp.get("description", ""),
                                   version=version, major=major, status="warning" if summary["warnings"] else "ok")
                    duplicate = db.execute("SELECT 1 FROM entries WHERE id=? LIMIT 1", (key,)).fetchone()
                    db.execute("""INSERT INTO entries VALUES (?,?,?,?,?)
                                  ON CONFLICT(ref) DO UPDATE SET summary=excluded.summary, layout=excluded.layout
                                  WHERE entries.summary != excluded.summary OR entries.layout != excluded.layout""",
                               (ref, key, encode(summary).decode(), zlib.compress(original), zlib.compress(encode(layout))))
                    report["imported"] += 1
                    report["duplicates" if duplicate else "added"] += 1
                except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
                    message = str(exc)
                    report["unsupported" if message.startswith("Unsupported ") else "failed"] += 1
                    report["diagnostics"].append(dict(path=path, slots=slots, message=message))
            report["unique"], = db.execute("SELECT count(DISTINCT id) FROM entries").fetchone()
        report.update(seconds=round(perf_counter()-start, 3), bytes=self.path.stat().st_size)
        return report

    def entries(self):
        """One summary per source occurrence, grouped by stable ID by the caller."""
        with closing(self.connect()) as db:
            return [json.loads(row) for row, in db.execute("SELECT summary FROM entries ORDER BY rowid")]

    def layout(self, key, ref):
        """Fast preview path. Keep originals compressed and out of the browser."""
        with closing(self.connect()) as db:
            row = db.execute("SELECT layout FROM entries WHERE id=? AND ref=?", (key, ref)).fetchone()
            if not row:
                raise KeyError(key)
            return json.loads(zlib.decompress(row[0]))

    def get(self, key, ref=None):
        with closing(self.connect()) as db:
            rows = db.execute("SELECT summary FROM entries WHERE id=? ORDER BY rowid", (key,))
            sources = [json.loads(s) for s, in rows]
            item = next((s for s in sources if ref is None or s["ref"] == ref), None)
            if item is None:
                raise KeyError(key)
            original, layout = db.execute("SELECT original, layout FROM entries WHERE ref=?", (item["ref"],)).fetchone()
            return dict(item, sources=sources, original=json.loads(zlib.decompress(original)),
                        layout=json.loads(zlib.decompress(layout)))

    def export(self, key, ref=None):
        with closing(self.connect()) as db:
            row = db.execute("SELECT original FROM entries WHERE id=? AND (? IS NULL OR ref=?) "
                             "ORDER BY rowid LIMIT 1", (key, ref, ref)).fetchone()
            if not row:
                raise KeyError(key)
            return "0" + base64.b64encode(row[0]).decode()

"""Synthetic exchange strings only. Never load the player's library."""
import base64
import json
import sqlite3
import tempfile
import unittest
import zlib
from copy import deepcopy
from pathlib import Path

from .api import dispatch
from .blueprints import BlueprintCatalog
from .connectors import decode, unpack


def entity(number, name, x, y, **fields):
    return dict(entity_number=number, name=name, position=dict(x=x, y=y), **fields)


def blueprint(**fields):
    return dict(blueprint=dict(item="blueprint", version=2 << 48, label="Line", entities=[
        entity(3, "splitter", -3.25, 1.5, direction=4),
        entity(6, "assembling-machine-2", 1.5, 1.5, recipe="iron-gear-wheel", items={"speed-module": 1}),
    ]) | fields)


def book(name, *entries):
    return dict(blueprint_book=dict(label=name, blueprints=list(entries)))


def exchange(data):
    return "0" + base64.b64encode(zlib.compress(json.dumps(data).encode())).decode()


class Blueprints(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.sqlite3"
        self.catalog = BlueprintCatalog(self.path)

    def test_json_encoded_nested_sources_and_reopen(self):
        root = blueprint(description="A line", icons=[{"index": 1}], custom={"keep": True})
        report = self.catalog.import_text("File", json.dumps(root))
        self.assertEqual((report["added"], report["imported"]), (1, 1))
        other = blueprint(label="Second", custom={"keep": True})
        code = exchange(book("Outer", book("Inner", dict(other, index=7))))
        for _ in range(2):
            self.assertEqual(self.catalog.import_text("Paste", code)["duplicates"], 1)
        catalog = BlueprintCatalog(self.path)
        a, b = catalog.entries()
        self.assertEqual(a["id"], b["id"])
        self.assertEqual((b["source"], b["path"], b["slots"]), ("Paste", ["Outer", "Inner"], [0, 7]))
        item = catalog.get(a["id"])
        self.assertEqual(item["sources"], [a, b])
        self.assertEqual(item["original"], root)
        self.assertEqual(decode(catalog.export(b["id"], b["ref"])), other["blueprint"])
        self.assertEqual(decode(catalog.export(a["id"])), root["blueprint"])
        self.assertEqual(item["recipes"], {"iron-gear-wheel": 1})
        self.assertEqual(item["entity_types"], {"splitter": 1, "assembling-machine-2": 1})
        self.assertEqual(item["box"], [-3.75, 0, 3, 3])
        self.assertEqual((item["width"], item["height"], item["confidence"]), (6.75, 3, "verified"))
        splitter, machine = item["layout"]["entities"]
        self.assertEqual((splitter["width"], splitter["height"], splitter["x"], machine["x"]), (1, 2, .5, 5.25))

    def test_numbering_translation_wires_and_configuration(self):
        a = blueprint(wires=[[3, 1, 6, 2]], schedules=[dict(locomotives=[6])],
                      stock_connections=[dict(stock=3, back=6)],
                      tiles=[dict(name="concrete", position=dict(x=-4, y=0))])["blueprint"]
        a["entities"][0].update(neighbours=[6], connections={"1": {"red": [dict(entity_id=6)]}})
        b = deepcopy(a)
        b["entities"].reverse()
        machine, splitter = b["entities"]
        machine.update(entity_number=1)
        splitter.update(entity_number=2, neighbours=[1], connections={"1": {"red": [dict(entity_id=1)]}})
        b.update(wires=[[1, 2, 2, 1]], schedules=[dict(locomotives=[1])], stock_connections=[dict(stock=2, back=1)])
        for row in b["entities"] + b["tiles"]:
            row["position"]["x"] += 100
        variants = []
        for change in (dict(recipe="other"), dict(items={}), dict(position=dict(x=1, y=2)),
                       dict(direction=8), dict(tags={"unknown": "keep"})):
            variant = deepcopy(a)
            variant["entities"][1].update(change)
            variants.append(variant)
        variants.extend([dict(a, wires=[]), dict(a, tiles=[]), dict(a, version=(2 << 48)+1)])
        root = book("Test", *(dict(blueprint=bp) for bp in [a, b, *variants]))
        report = self.catalog.import_text("Wiring", exchange(root))
        self.assertEqual((report["duplicates"], report["unique"]), (1, 1+len(variants)))
        first, second, *_ = self.catalog.entries()
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(decode(self.catalog.export(second["id"], second["ref"])), b)

    def test_legacy_and_prototype(self):
        root = blueprint(version=1 << 48, entities=[entity(1, "mod", .5, 1, direction=2)])
        catalog = BlueprintCatalog(self.path, {"mod": dict(tile_width=2, tile_height=5)})
        catalog.import_text("Old", json.dumps(root))
        entry, = catalog.entries()
        self.assertEqual((entry["major"], entry["width"], entry["height"]), (1, 5, 2))
        self.assertEqual(entry["confidence"], "estimated")
        item = catalog.get(entry["id"])
        self.assertEqual(item["layout"]["entities"][0]["direction"], 4)
        self.assertEqual(item["original"], root)

    def test_bad_siblings_and_unknown_footprints(self):
        root = book("Mixed", None, {"upgrade_planner": {}}, {"blueprint_book": []}, {"blueprint": None},
                    blueprint(entities=[{}]), blueprint(entities=[entity(1, "bad", "x", 0)]),
                    blueprint(wires=[[3, 1, 9, 1]]), blueprint(entities=[entity(1, "mod-machine", .25, -1)]))
        result = self.catalog.import_text("File", json.dumps(root))
        self.assertEqual((result["encountered"], result["failed"], result["unsupported"], result["imported"]),
                         (8, 6, 1, 1))
        self.assertEqual(len(result["diagnostics"]), 7)
        entry, = self.catalog.entries()
        self.assertEqual((entry["status"], entry["confidence"]), ("warning", "estimated"))
        self.assertIn("mod-machine", entry["warnings"][0])
        for text in ("0not-a-code", "1version", "{", exchange(root)[:-4]):
            with self.assertRaises(ValueError):
                self.catalog.import_text("Bad", text)
        with self.assertRaisesRegex(ValueError, "size limit"):
            unpack(exchange(root), 20)

    def test_inherited_version_tiles_and_updated_prototype(self):
        sample = blueprint(entities=[entity(1, "custom", 0, 1, direction=4)],
                           tiles=[dict(name="brick", position=dict(x=-2, y=0))])
        del sample["blueprint"]["version"]
        root = book("Parent", book("Nested", sample))
        root["blueprint_book"]["version"] = 2 << 48
        text = exchange(root)
        self.catalog.import_text("File", text)
        row, = self.catalog.entries()
        self.assertEqual(row["confidence"], "estimated")
        updated = BlueprintCatalog(self.path, {"custom": dict(tile_width=2, tile_height=4)})
        updated.import_text("File", text)
        same, = updated.entries()
        self.assertEqual((same["id"], same["major"], same["confidence"]), (row["id"], 2, "verified"))
        self.assertEqual(same["box"], [-2, 0, 2, 2])
        self.assertEqual(updated.layout(row["id"], row["ref"])["tiles"][0]["x"], .5)
        self.assertEqual(decode(updated.export(row["id"])), sample["blueprint"])

    def test_revisions_before_first_save(self):
        self.catalog.import_text("File", exchange(blueprint()))
        item, = self.catalog.entries()
        path = f"/api/blueprints/{item['id']}/{item['ref']}/annotations"
        self.assertEqual(dispatch("GET", path, b"", library=self.catalog), (200, []))
        self.assertEqual(dispatch("POST", path, b"", library=self.catalog)[0], 404)

    def test_api_and_storage_version(self):
        def call(method, suffix="", **body):
            return dispatch(method, "/api/blueprints" + suffix, json.dumps(body).encode(), library=self.catalog)

        self.assertEqual(call("POST", source="Paste", text=exchange(blueprint()))[1]["added"], 1)
        row, = call("GET")[1]["entries"]
        self.assertNotIn("layout", row)
        path = f"/{row['id']}/{row['ref']}/"
        self.assertEqual(len(call("GET", path+"layout")[1]["entities"]), 2)
        self.assertEqual(decode(call("GET", path+"export")[1]["text"]), blueprint()["blueprint"])
        self.assertEqual(call("GET", path.replace(row["ref"], "0"*64)+"layout")[0], 404)
        db = sqlite3.connect(self.path)
        db.execute("PRAGMA user_version=99")
        db.close()
        with self.assertRaisesRegex(ValueError, "version 99"):
            self.catalog.entries()

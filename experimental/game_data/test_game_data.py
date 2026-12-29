"""Small, hand-written fixtures. Factorio and private captures are not needed."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from .export import capture, normalize
from .reader import FORMAT, SCHEMA, VALIDATOR, read, serialize, unstacked_items_per_second, validate


def fixture():
    return {
        "format": FORMAT, "game_version": "2.1.23",
        "active_mods": {"base": "2.1.23", "gfoe-prototypes": "1.0.0"},
        "items": {name: {"type": "item", "stack_size": 100}
                  for name in ("iron-gear-wheel", "iron-plate")},
        "fluids": {"molten-iron": {"default_temperature": 1500, "max_temperature": 1500}},
        "recipes": {"iron-gear-wheel": {
            "categories": ["crafting"], "energy": 0.5, "enabled": True, "hidden": False,
            "ingredients": [{"name": "iron-plate", "type": "item", "amount": 2}],
            "products": [{"name": "iron-gear-wheel", "type": "item", "amount": 1,
                          "independent_probability": 1, "shared_probability": {"min": 0, "max": 1}}],
            "maximum_productivity": 3, "allowed_effects": {"productivity": True}}},
        "entities": {"transport-belt": {
            "type": "transport-belt", "belt_speed": 0.03125, "tile_width": 1, "tile_height": 1,
            "collision_box": {"left_top": {"x": -0.4, "y": -0.4}, "right_bottom": {"x": 0.4, "y": 0.4}}}},
        "technologies": {"automation": {"prerequisites": [], "unlocks": []}},
        "surface_properties": {"pressure": 1000},
        "locations": {"vulcanus": {"type": "planet", "surface_properties": {"pressure": 4000}}}
    }


class GameDataTests(unittest.TestCase):
    def test_schema_and_stable_round_trip(self):
        VALIDATOR.check_schema(SCHEMA)
        data = fixture()
        encoded = serialize(data)
        data["items"] = dict(reversed(data["items"].items()))
        self.assertEqual(encoded, serialize(dict(reversed(data.items()))))
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "data.json"
            file.write_bytes(encoded)
            self.assertEqual(read(file), data)
            self.assertEqual(serialize(read(file)), encoded)

    def test_space_age_and_probability_fields(self):
        data = fixture()
        data["active_mods"]["space-age"] = "2.1.23"
        gear = data["recipes"]["iron-gear-wheel"]
        data["recipes"]["casting-iron-gear-wheel"] = dict(
            gear, categories=["metallurgy"], enabled=False, energy=1,
            ingredients=[dict(type="fluid", name="molten-iron", amount=10)])
        data["recipes"]["synthetic"] = dict(
            gear, surface_conditions=[dict(property="pressure", min=4000, max=4000)],
            products=[dict(type="item", name="iron-plate", amount_min=0, amount_max=2,
                           independent_probability=0.5, shared_probability=dict(min=0, max=0.25),
                           ignored_by_productivity=1),
                      dict(type="item", name="iron-gear-wheel", amount=0, extra_count_fraction=0.5)])
        self.assertEqual(json.loads(serialize(data)), data)

    def test_legacy_probability(self):
        data = fixture()
        data["game_version"] = data["active_mods"]["base"] = "2.0.72"
        product = dict(type="item", name="iron-plate", amount=1, probability=0.25)
        data["recipes"]["iron-gear-wheel"]["products"] = [product]
        self.assertEqual(json.loads(serialize(data)), data)

    def test_empty_tables_and_absent_values(self):
        data = fixture()
        tech = data["technologies"]["automation"]
        tech.update(prerequisites={}, unlocks={})
        recipe = data["recipes"]["iron-gear-wheel"]
        recipe.update(products={}, allowed_effects={})
        validate(normalize(data))
        self.assertEqual(tech, dict(prerequisites=[], unlocks=[]))
        self.assertEqual(recipe["products"], [])
        self.assertEqual(recipe["allowed_effects"], {})
        self.assertNotIn("surface_conditions", recipe)

    def test_belt_ceiling_is_derived(self):
        belt = fixture()["entities"]["transport-belt"]
        self.assertEqual(unstacked_items_per_second(belt), 15)
        self.assertEqual(unstacked_items_per_second(dict(belt, belt_speed=0.125)), 60)
        with self.assertRaises(ValueError):
            unstacked_items_per_second(dict(belt, type="splitter"))

    def test_invalid_fields_and_references(self):
        for path, value in [
            ("format", "gfoe-game-data/9"), ("active_mods.base", "2.1.22"),
            ("recipes.iron-gear-wheel.energy", -1), ("items.iron-plate.stack_size", True),
            ("recipes.iron-gear-wheel.ingredients", [{}]),
            ("recipes.iron-gear-wheel.surface_conditions", [dict(property="pressure", min=2, max=1)]),
            ("technologies.automation.prerequisites", ["absent"]),
            ("technologies.automation.unlocks", ["absent"]),
            ("entities.transport-belt.collision_box.left_top.x", 5),
            ("entities.transport-belt.belt_speed", None),
            ("locations.vulcanus.surface_properties", {"unknown": 5}),
            ("items", {"iron-plate": {"type": "item", "stack_size": 100}})
        ]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                data = fixture()
                row = data
                *keys, field = path.split(".")
                for key in keys:
                    row = row[key]
                row[field] = value
                validate(data)

    def test_invalid_products(self):
        for fields in [{}, dict(amount_min=1), dict(amount=1, amount_min=1, amount_max=1),
                       dict(amount_min=2, amount_max=1), dict(amount=1, probability=1.1),
                       dict(amount=1, independent_probability=1, shared_probability=dict(min=1, max=0))]:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                data = fixture()
                data["recipes"]["iron-gear-wheel"]["products"] = [
                    dict(type="item", name="iron-plate", **fields)]
                validate(data)

    def test_ambiguous_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            for value in ('{"a":1,"a":2}', 'NaN', '1e999'):
                path.write_text(value)
                with self.assertRaisesRegex(ValueError, "Duplicate|Non-finite"):
                    read(path)

    @patch("experimental.game_data.export.subprocess.run")
    def test_isolated_profile_and_mismatched_mods(self, run):
        def create(args, **kwargs):
            mods = args[args.index("--mod-directory") + 1]
            root = mods.parent
            self.assertEqual(args[args.index("--create") + 1], root / "scratch.zip")
            self.assertIn(f"write-data={root.as_posix()}", (root / "config.ini").read_text(encoding="utf-8"))
            enabled = {m["name"] for m in json.loads((mods / "mod-list.json").read_bytes())["mods"]
                       if m["enabled"]}
            self.assertEqual(enabled, {"base", "gfoe-prototypes"})
            (root / "script-output").mkdir()
            (root / "script-output/prototypes.json").write_text(json.dumps(raw))
            return subprocess.CompletedProcess(args, 0)

        run.side_effect = create
        with tempfile.TemporaryDirectory() as tmp:
            exe = self.installation(tmp, "2.1.23")
            self.install_mod(tmp, "space-age", "2.1.23")
            raw = fixture()
            del raw["format"]
            raw["technologies"]["automation"]["unlocks"] = {}
            self.assertEqual(capture(exe), fixture())
            raw["active_mods"]["unexpected"] = "1.0.0"
            with self.assertRaisesRegex(ValueError, "Unexpected"):
                capture(exe)

    def install_mod(self, tmp, name, version):
        info = Path(tmp) / "data" / name / "info.json"
        info.parent.mkdir(parents=True, exist_ok=True)
        info.write_text(json.dumps(dict(version=version)))

    def installation(self, tmp, version):
        exe = Path(tmp) / "bin/x64/factorio.exe"
        exe.parent.mkdir(parents=True)
        exe.touch()
        self.install_mod(tmp, "base", version)
        return exe

    @patch("experimental.game_data.export.subprocess.run")
    def test_unsupported_installation_stops_before_launch(self, run):
        with tempfile.TemporaryDirectory() as tmp:
            exe = self.installation(tmp, "1.1.110")
            with self.assertRaisesRegex(ValueError, "Unsupported"):
                capture(exe)
            self.install_mod(tmp, "base", "2.1.23")
            with self.assertRaisesRegex(ValueError, "Missing bundled"):
                capture(exe, space_age=True)
            run.assert_not_called()

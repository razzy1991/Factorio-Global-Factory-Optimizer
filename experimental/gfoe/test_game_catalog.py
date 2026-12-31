"""Exported prototypes to planner types. A handwritten snapshot, so Factorio is not needed."""
import dataclasses
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction as F
from pathlib import Path
from unittest.mock import patch

from .game_catalog import BUILT_IN, CatalogError, compare, convert, load, main
from .rates import output_per_min, units_needed
from .recipes import MachineConfig

try:
    import jsonschema
except ModuleNotFoundError:
    jsonschema = None

# Product: seconds, amount, ingredients. Typed from the game's own numbers, not from recipes.py.
RECIPES = {
    "iron-plate": (3.2, 1, {"iron-ore": 1}), "copper-plate": (3.2, 1, {"copper-ore": 1}),
    "steel-plate": (16, 1, {"iron-plate": 5}), "iron-gear-wheel": (.5, 1, {"iron-plate": 2}),
    "copper-cable": (.5, 2, {"copper-plate": 1}), "electronic-circuit": (.5, 1, {"copper-cable": 3, "iron-plate": 1}),
    "transport-belt": (.5, 2, {"iron-plate": 1, "iron-gear-wheel": 1}),
    "inserter": (.5, 1, {"electronic-circuit": 1, "iron-gear-wheel": 1, "iron-plate": 1}),
    "assembling-machine-1": (.5, 1, {"electronic-circuit": 3, "iron-gear-wheel": 5, "iron-plate": 9}),
    "assembling-machine-2": (.5, 1, {"assembling-machine-1": 1, "electronic-circuit": 3, "iron-gear-wheel": 5,
                                     "steel-plate": 2}),
    "automation-science-pack": (5, 1, {"copper-plate": 1, "iron-gear-wheel": 1}),
    "logistic-science-pack": (6, 1, {"inserter": 1, "transport-belt": 1})}
MACHINES = {"stone-furnace": 1, "steel-furnace": 2, "electric-furnace": 2,
            "assembling-machine-1": .5, "assembling-machine-2": .75, "assembling-machine-3": 1.25}
BELTS = {"transport-belt": .03125, "fast-transport-belt": .0625}


def snapshot():
    size = dict(tile_width=3, tile_height=3, collision_box=dict(left_top=dict(x=-1, y=-1), right_bottom=dict(x=1, y=1)))
    entities = {name: dict(size, type="furnace" if "furnace" in name else "assembling-machine", crafting_speed=speed,
                           crafting_categories=["smelting"] if "furnace" in name else ["basic-crafting", "crafting"])
                for name, speed in MACHINES.items()}
    entities.update({name: dict(size, type="transport-belt", belt_speed=speed) for name, speed in BELTS.items()})
    return {
        "format": "gfoe-game-data/1", "game_version": "2.1.25",
        "active_mods": {"base": "2.1.25", "gfoe-prototypes": "1.0.0"},
        "items": {name: dict(type="item", stack_size=100) for name in (*RECIPES, "iron-ore", "copper-ore", "wood")},
        "fluids": {"water": dict(default_temperature=15, max_temperature=100)},
        "recipes": {name: dict(
            categories=["smelting" if name.endswith("-plate") else "crafting"], energy=energy, enabled=True, hidden=False,
            ingredients=[dict(type="item", name=k, amount=n) for k, n in used.items()],
            products=[dict(type="item", name=name, amount=amount, independent_probability=1,
                           shared_probability=dict(min=0, max=1))],
            maximum_productivity=3) for name, (energy, amount, used) in RECIPES.items()},
        "entities": entities, "technologies": {}, "surface_properties": {"pressure": 1000}, "locations": {}}


class ConversionTests(unittest.TestCase):
    def test_shortest_decimal(self):
        for token, expected in [("3.2", F(16, 5)), ("3.2000000000000002", F(16, 5)), ("0.5", F(1, 2)), ("0.75", F(3, 4)),
                                ("1.25", F(5, 4)), ("0.03125", F(1, 32)), ("0.007", F(7, 1000)), ("1e-05", F(1, 100000)),
                                ("0.3333333333333333", F(3333333333333333, 10**16)),
                                ("0.014000000432133675", F(560000017285347, 4 * 10**16))]:
            with self.subTest(token=token):
                self.assertEqual(convert(json.loads(token), "x"), expected)
        for token in ("2", "2.0"):
            self.assertIs(type(convert(json.loads(token), "x")), int)

    def test_rejected_values(self):
        for value in (True, False, 0, 0.0, -1, -.5, float("nan"), float("inf"), "1", None):
            with self.subTest(value=value), self.assertRaisesRegex(CatalogError, "speed"):
                convert(value, "speed")
        self.assertEqual(convert(0, "amount", positive=False), 0)

    def test_exact_conversion_does_not_add_a_furnace(self):
        def furnaces(seconds):
            recipe = dataclasses.replace(BUILT_IN.recipes["iron-plate"], seconds=seconds)
            return units_needed(2700, output_per_min(recipe, MachineConfig("stone-furnace", 1)))
        self.assertEqual((furnaces(convert(3.2, "x")), furnaces(F(3.2))), (144, 145))


class IsolationTests(unittest.TestCase):
    def test_planners_never_load_exported_data(self):
        code = ("import sys, experimental.gfoe.api, experimental.gfoe.engine; "
                "print([m for m in sys.modules if m.endswith('game_catalog') or m.startswith(('jsonschema', 'experimental.game_data'))])")
        run = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, check=True,
                             cwd=Path(__file__).parents[2])
        self.assertEqual(run.stdout.strip(), "[]")

    def test_missing_package_says_how_to_install_it(self):
        gone = {m: None for m in sys.modules if m.startswith("experimental.game_data.reader")}
        with patch.dict(sys.modules, {**gone, "jsonschema": None}):
            sys.modules.pop("experimental.game_data.reader", None)
            with self.assertRaisesRegex(CatalogError, "pip install -r experimental/game_data/requirements.txt"):
                load("absent.json")


@unittest.skipUnless(jsonschema, "needs experimental/game_data/requirements.txt")
class LoadTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path, self.data = Path(folder.name) / "data.json", snapshot()

    def load(self, text=None):
        self.path.write_text(text or json.dumps(self.data), encoding="utf-8")
        return load(self.path)

    def fails(self, pattern, text=None):
        with self.assertRaisesRegex(CatalogError, pattern):
            self.load(text)

    def test_matching_snapshot(self):
        catalog = self.load()
        self.assertEqual(compare(catalog), [])
        self.assertEqual((catalog.recipes, catalog.speeds), (BUILT_IN.recipes, BUILT_IN.speeds))
        self.assertEqual(catalog.belts, {"transport-belt": 900, "fast-transport-belt": 1800})
        self.assertEqual((catalog.source.kind, catalog.source.game_version, catalog.source.sha256),
                         ("snapshot", "2.1.25", hashlib.sha256(self.path.read_bytes()).hexdigest()))
        # Response text and mixed belts follow recipe order, so exported order must not leak in.
        self.assertEqual([list(r.ingredients) for r in catalog.recipes.values()],
                         [list(r.ingredients) for r in BUILT_IN.recipes.values()])
        json.dumps([r.ingredients for r in catalog.recipes.values()])

    def test_differences_are_listed(self):
        self.data["recipes"]["iron-plate"]["energy"] = 4
        self.data["recipes"]["electronic-circuit"]["ingredients"][0]["amount"] = 4
        self.data["recipes"]["copper-cable"]["products"][0]["amount"] = 3
        self.data["entities"]["stone-furnace"]["crafting_speed"] = 1.5
        self.data["entities"]["transport-belt"]["belt_speed"] = .0625
        text = compare(self.load())
        self.assertEqual(len(text), 5)
        for line in ("iron-plate seconds: 16/5 built in, 4 in the snapshot", "copper-cable amount: 2 built in, 3 in",
                     "stone-furnace speed: 1 built in, 3/2 in", "transport-belt items/min: 900 built in, 1800 in",
                     "electronic-circuit ingredients: "):
            self.assertTrue(any(t.startswith(line) for t in text), line)

    def test_unsupported_recipes_are_rejected_by_name(self):
        def product(**kw):
            return lambda r: r["products"][0].update(kw)
        cases = {
            "fluid": lambda r: r["ingredients"].append(dict(type="fluid", name="water", amount=1)),
            "one product": lambda r: r["products"].append(dict(type="item", name="wood", amount=1)),
            "probability": product(independent_probability=.5), "whole": product(amount=1.5),
            "fixed amount": lambda r: r["products"][0].pop("amount") and r["products"][0].update(amount_min=1, amount_max=2),
            "extra": product(extra_count_fraction=.5), "wood": lambda r: r["ingredients"].append(dict(type="item", name="wood", amount=1)),
            "twice": lambda r: r["ingredients"].append(dict(type="item", name="iron-plate", amount=1)),
            "surface": lambda r: r.update(surface_conditions=[dict(property="pressure", min=1, max=2)]),
            "cannot be made in": lambda r: r.update(categories=["chemistry"])}
        for reason, change in cases.items():
            with self.subTest(reason=reason):
                self.data = snapshot()
                change(self.data["recipes"]["iron-gear-wheel"])
                self.fails(f"iron-gear-wheel.*{reason}")
        self.data = snapshot()
        row = self.data["recipes"]["iron-gear-wheel"]["products"][0]
        del row["independent_probability"], row["shared_probability"]
        self.load()

    def test_shared_probability(self):
        self.data["recipes"]["iron-gear-wheel"]["products"][0]["shared_probability"]["max"] = .5
        self.fails("iron-gear-wheel.*probability")

    def test_everything_missing_is_listed_at_once(self):
        del self.data["recipes"]["inserter"], self.data["recipes"]["steel-plate"]
        del self.data["entities"]["steel-furnace"], self.data["entities"]["transport-belt"]
        with self.assertRaises(CatalogError) as caught:
            self.load()
        for name in ("inserter", "steel-plate", "steel-furnace", "transport-belt"):
            self.assertIn(name, str(caught.exception))

    def test_any_of_several_categories_will_do(self):
        self.data["recipes"]["iron-gear-wheel"]["categories"] = ["pressing", "crafting"]
        self.assertEqual(self.load().recipes["iron-gear-wheel"].category, "crafting")

    def test_cycle(self):
        self.data["recipes"]["iron-plate"]["ingredients"] = [dict(type="item", name="steel-plate", amount=1)]
        self.fails("cycle")

    def test_unreadable_snapshots(self):
        good = json.dumps(self.data)
        for text in ("{", good.replace("3.2", "1e999"), good.replace("3.2", "NaN"), good.replace("3.2", "true"),
                     good.replace("3.2", "-1"), good.replace("data/1", "data/9")):
            self.fails(".", text)
        with self.assertRaises(CatalogError):
            load(self.path.with_name("absent.json"))

    def test_command_reports_without_failing_on_differences(self):
        self.data["recipes"]["iron-plate"]["energy"] = 4
        self.load()
        with patch("builtins.print") as shown:
            self.assertEqual(main([str(self.path)]), 0)
            self.assertEqual(main([str(self.path.with_name("absent.json"))]), 1)
        text = "\n".join(str(c.args[0]) for c in shown.call_args_list)
        self.assertIn("2.1.25", text)
        self.assertIn("iron-plate seconds", text)


if __name__ == "__main__":
    unittest.main()

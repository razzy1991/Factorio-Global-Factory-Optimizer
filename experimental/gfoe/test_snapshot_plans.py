"""Plans from selected game data. One plan must use one source everywhere."""
import dataclasses
import json
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction as F
from pathlib import Path
from unittest.mock import patch

from . import entities
from .api import dispatch
from .engine_fixtures import FOLDER, world
from .production_layouts import module_steps
from .recipes import BUILT_IN, Catalog, Source
from .test_game_catalog import jsonschema, snapshot

ROOT = Path(__file__).parents[2]
SOURCE = Source("snapshot", "2.1.25", "ab" * 32)
WIDE = world(384, (-150, -20), (140, -20))


def changed(recipes=None, speeds=None, belt=900):
    """The built-in data with some values replaced, as if exported from another version."""
    return Catalog({k: dataclasses.replace(r, **(recipes or {}).get(k, {})) for k, r in BUILT_IN.recipes.items()},
                   {c: {m: (speeds or {}).get(m, s) for m, s in row.items()} for c, row in BUILT_IN.speeds.items()},
                   {"transport-belt": belt}, SOURCE)


def call(path, data=None, game=BUILT_IN):
    status, body = dispatch("POST" if data else "GET", "/api/" + path, json.dumps(data).encode() if data else b"", game)
    return status, json.loads(json.dumps(body, allow_nan=False))


def ask(targets, game, path="engine/plan", **more):
    request = dict(targets=targets, **more)
    if path == "plan":
        request = dict(headroom=0, installed={}, committed={}, raw_limits={"iron-ore": 10**5, "copper-ore": 10**5},
                       machines={"crafting": "assembling-machine-2", "smelting": "stone-furnace"}, **request)
    return call(path, dict(map=WIDE, production_request=request), game)


class OneSourceTests(unittest.TestCase):
    def test_equivalent_data_gives_the_same_plan(self):
        # Double every batch and triple every speed, with six times the crafting time. Every rate stays the
        # same, so a function that still reads the built-in tables shows up as a wrong count or rate.
        game = changed({k: dict(ingredients={i: 2 * n for i, n in r.ingredients.items()}, amount=2 * r.amount,
                                seconds=6 * r.seconds) for k, r in BUILT_IN.recipes.items()},
                       {m: 3 * s for row in BUILT_IN.speeds.values() for m, s in row.items()})
        cases = [json.loads(p.read_bytes()) for p in sorted(FOLDER.glob("*.request.json"))]
        cases += [dict(map=WIDE, production_request=dict(targets=t, target_basis=basis)) for basis in ("net", "gross") for t in (
            {"iron-plate": 900, "steel-plate": 180}, {"electronic-circuit": 270, "inserter": 45},
            {"logistic-science-pack": 60, "assembling-machine-2": 5})]
        for case in cases:
            with self.subTest(case["production_request"]):
                (a, before), (b, after) = call("engine/plan", case), call("engine/plan", case, game)
                self.assertEqual(a, b)
                if before["production"]:
                    old, new = before["production"].pop("assumptions"), after["production"].pop("assumptions")
                    self.assertEqual(old[1:], new[1:])
                self.assertEqual(before, after)
        for targets in ({"iron-plate": 900}, {"steel-plate": 180}, {"electronic-circuit": 270}):
            (_, before), (_, after) = ask(targets, BUILT_IN, "plan"), ask(targets, game, "plan")
            before["production"].pop("assumptions"), after["production"].pop("assumptions")
            self.assertEqual(before, after)

    def test_plan_names_its_source(self):
        for path in ("plan", "engine/plan"):
            line = ask({"iron-plate": 90}, changed(), path)[1]["production"]["assumptions"][0]
            self.assertIn("2.1.25", line)
            self.assertIn("ab" * 32, line)
            self.assertNotIn("2.1.23 base recipes", line)
            self.assertIn("Fuel and power estimates use built-in values", line)
            self.assertIn("Factorio 2.1.23 base recipes", ask({"iron-plate": 90}, BUILT_IN, path)[1]["production"]["assumptions"][0])

    def test_catalog_and_health(self):
        game = changed({"iron-plate": dict(seconds=4)})
        self.assertEqual(call("catalog", game=game)[1]["products"]["iron-plate"]["seconds"], "4")
        # The changed bank is not offered. Steel needs iron plate too.
        self.assertEqual([l["id"] for l in call("catalog", game=game)[1]["layouts"]], ["stone-copper-bank"])
        self.assertEqual(call("health", game=game)[1]["app"]["game_data"], dict(game_version="2.1.25", sha256="ab" * 32))
        self.assertNotIn("game_data", call("health")[1]["app"])


class ChangedDataTests(unittest.TestCase):
    def test_slower_plates_need_more_furnaces_and_no_checked_bank(self):
        game = changed({"iron-plate": dict(seconds=4)})       # 15 plates/min per stone furnace
        # As if the private blueprints were here, so a drawn bank cannot slip through unnoticed.
        drawn = dict(entities=[])
        with patch.object(entities, "blueprint", return_value=drawn), patch.object(entities, "bank", return_value=[]):
            status, plan = ask({"iron-plate": 900}, game)
            self.assertEqual(status, 200)
            self.assertEqual(plan["requirements"]["products"]["iron-plate"]["required_machines"], 60)
            self.assertEqual({i["layout"]["readiness"] for i in plan["instances"]}, {"schematic"})
            self.assertFalse(any("catalog" in d for d in plan["districts"]["districts"]))
            # 48 furnaces make 720/min here, not the 900 the bank was checked for.
            part = ask({"iron-plate": 720}, game)[1]
            reasons = " ".join(g["reason"] for g in part["gaps"]["missing_layouts"])
            self.assertRegex(reasons, "checked bank makes 900 iron-plate/min.* 720")
            self.assertEqual({i["layout"]["readiness"] for i in part["instances"]}, {"schematic"})
            self.assertEqual(ask({"copper-plate": 900}, game)[1]["instances"][0]["layout"]["id"], "stone-copper-bank")

    def test_steel_bank_depends_on_its_iron(self):
        for change in (dict(recipes={"iron-plate": dict(seconds=4)}), dict(recipes={"steel-plate": dict(ingredients={"iron-plate": 4})}),
                       dict(belt=450)):
            plan = ask({"steel-plate": 180}, changed(**change))[1]
            self.assertNotIn("stone-steel-bank", [i["layout"]["id"] for i in plan["instances"]], change)
            self.assertIn("checked bank", " ".join(g["reason"] for g in plan["gaps"]["missing_layouts"]), change)

    def test_preview_api_checks_banks_too(self):
        # Slightly faster furnaces still round to 48, but the bank was not checked at that rate.
        for recipes in ({}, {"iron-plate": dict(seconds=F(63, 20))}):
            plan = ask({"iron-plate": 900}, changed(recipes, belt=1800), "plan")[1]
            self.assertEqual(plan["production"]["required"]["products"]["iron-plate"]["required_machines"], 48)
            self.assertEqual(any("catalog" in p for p in plan["placements"]), not recipes)

    def test_belt_speed_reaches_links_and_modules(self):
        for path in ("plan", "engine/plan"):
            slow, fast = (ask({"iron-plate": 900}, changed(belt=b), path)[1]["districts"] for b in (450, 900))
            self.assertEqual(slow["policy"]["belt"], 450)
            self.assertLess(sum(l["belts"] for l in fast["links"]), sum(l["belts"] for l in slow["links"]))

    def test_changed_ingredients_are_followed_to_the_ore(self):
        # The gears fit on this small map. One of their copper plate districts does not.
        data = dict(map=world(96, (-34, -34), (22, -34)), production_request=dict(targets={"iron-gear-wheel": 800}))
        plan = call("engine/plan", data, changed({"iron-gear-wheel": dict(ingredients={"copper-plate": 2})}))[1]
        self.assertEqual(list(plan["requirements"]["raw"]), ["copper-ore"])
        self.assertEqual({i["placement"] for i in plan["instances"] if "iron-gear-wheel" in i["products"]}, {"placed"})
        self.assertEqual(plan["targets"]["iron-gear-wheel"]["status"], "incomplete")

    def test_schematics_use_the_same_recipes(self):
        game = changed({"iron-gear-wheel": dict(seconds=1)})
        self.assertEqual(module_steps("iron-gear-wheel", game)["iron-gear-wheel"].output,
                         module_steps("iron-gear-wheel")["iron-gear-wheel"].output / 2)
        self.assertEqual(call("layout-references", game=game)[1]["iron-gear-wheel"]["steps"]["iron-gear-wheel"]["seconds"], 1)
        plan = ask({"iron-gear-wheel": 270}, game)[1]
        gears = next(d for d in plan["districts"]["districts"] if d.get("layout_id") == "schematic-iron-gear-wheel")
        self.assertEqual(gears["schematic"]["installed"], 270)        # six assemblers at 45/min

    def test_schematic_refuses_three_items_on_one_belt(self):
        used = dict.fromkeys(("iron-plate", "copper-plate", "steel-plate", "iron-ore", "copper-ore"), 1)
        plan = ask({"inserter": 45}, changed({"inserter": dict(ingredients=used)}))[1]
        reason = next(g["reason"] for g in plan["gaps"]["missing_layouts"] if g["products"] == ["inserter"])
        self.assertIn("two items on one belt", reason)


class SelectionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "game data.json"

    def test_a_request_cannot_name_a_file(self):
        self.path.write_text("{}")
        for case in (dict(map=WIDE, production_request=dict(targets={"iron-plate": 9}), game_data=str(self.path)),
                     dict(map=WIDE, production_request=dict(targets={"iron-plate": 9}, game_data=str(self.path)))):
            with self.assertRaises(ValueError):
                call("engine/plan", case)

    def test_bad_game_data_stops_the_service(self):
        self.path.write_text("{}")
        for path in (self.path, self.path.with_name("absent.json")):
            run = subprocess.run([sys.executable, "-B", "-m", "experimental.gfoe.api", "--port", "0", "--game-data", str(path)],
                                 capture_output=True, text=True, timeout=30, cwd=ROOT)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("snapshot", run.stderr)
            self.assertNotIn("Traceback", run.stderr)
            self.assertNotIn("GFOE preview at", run.stdout)

    @unittest.skipUnless(jsonschema, "needs experimental/game_data/requirements.txt")
    def test_matching_snapshot_changes_only_the_named_source(self):
        from .game_catalog import CatalogError, load
        data = snapshot()
        self.path.write_text(json.dumps(data))
        game = load(self.path)
        for targets in ({"logistic-science-pack": 60}, {"steel-plate": 180, "electronic-circuit": 270}):
            (_, before), (_, after) = ask(targets, BUILT_IN), ask(targets, game)
            self.assertIn(game.source.sha256, after["production"]["assumptions"].pop(0))
            before["production"]["assumptions"].pop(0)
            self.assertEqual(before, after)
        data["entities"]["transport-belt"]["belt_speed"] = .033333
        self.path.write_text(json.dumps(data))
        with self.assertRaisesRegex(CatalogError, "transport-belt.*whole"):
            load(self.path)


if __name__ == "__main__":
    unittest.main()

"""Only synthetic designs, in a disposable library."""
import tempfile
import unittest
from pathlib import Path

from .annotations import inspect, save
from .blueprints import BlueprintCatalog
from .engine import engine_plan
from .engine_fixtures import world
from .game_catalog import from_snapshot
from .recipes import BUILT_IN
from .test_blueprints import blueprint, exchange
from .test_intelligence import E, Sheet, from_layout
from .test_snapshot_plans import changed, snapshot


def column():
    return (Sheet().belt(0, 0, E, 6).cell(0, None, "electric-furnace")
            .cell(3, None, "electric-furnace").belt(0, 6, E, 6).entities)


FURNACES = dict(recipes={"electric-furnace": "iron-plate"})
CIRCUITS = dict(ports=[dict(kind="in", position=[15, y],
                            items=["copper-cable"] if y in (.5, 14.5) else ["plastic-bar", "electronic-circuit"])
                       for y in (.5, 1.5, 13.5, 14.5)])


class Annotations(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.library = BlueprintCatalog(Path(folder.name) / "library.sqlite3")
        self.iron = self.import_entry(column())
        self.red = self.import_entry(from_layout("advanced-circuit")["entities"])
        self.request = dict(map=world(128, (-60, -60), (50, -60)),
                            production_request=dict(targets={"iron-plate": 75},
                                                    machines={"smelting": "electric-furnace"}))

    def import_entry(self, entities, **extra):
        text = exchange(blueprint(entities=entities, **extra))
        self.assertEqual(self.library.import_text("synthetic", text)["added"], 1)
        return self.library.entries()[-1]["id"]

    def plan(self, *keys, game=BUILT_IN):
        return engine_plan(self.request, game, library=self.library, annotations=keys)

    def test_separate_revisions_and_explicit_selection(self):
        original = self.library.export(self.iron)
        before = self.plan()
        key, result = save(self.library, self.iron, FURNACES)
        self.assertEqual(result["compatibility"]["proposal"]["rate"], "75")
        self.library = BlueprintCatalog(self.library.path)
        self.assertEqual(save(self.library, self.iron, FURNACES)[0], key)
        other, _ = save(self.library, self.iron, dict(recipes={"electric-furnace": "copper-plate"}))
        self.assertNotEqual(other, key)
        with self.assertRaisesRegex(ValueError, "one electric column"):
            self.plan(key, other)
        self.assertEqual(self.library.export(self.iron), original)
        self.assertEqual(self.plan(), before)
        self.assertEqual(self.plan(key)["instances"][0]["layout"]["readiness"], "blueprint-backed")
        with self.assertRaisesRegex(ValueError, "Unknown annotation"):
            self.plan(self.iron)

    def test_only_ready_and_matching(self):
        key, _ = save(self.library, self.iron, {})
        with self.assertRaisesRegex(ValueError, "not ready"):
            self.plan(key)
        with self.assertRaisesRegex(ValueError, "distinct belt"):
            save(self.library, self.red, dict(ports=[dict(kind="in", position=[0, 0], items=["plastic-bar"])]))
        key, _ = save(self.library, self.iron, FURNACES)
        for change in (dict(machines={"smelting": "stone-furnace"}), dict(targets={"iron-plate": 76}),
                       dict(targets={"iron-plate": 20}, machine_caps={"iron-plate": 1})):
            self.request["production_request"] = {"targets": {"iron-plate": 75},
                                                  "machines": {"smelting": "electric-furnace"}, **change}
            self.assertNotEqual(self.plan(key)["instances"][0]["layout"]["id"], "blueprint/" + self.iron)

    def test_geometry_ports_and_reservations(self):
        key, _ = save(self.library, self.iron, FURNACES)
        self.request["production_request"]["headroom"] = "1/2"
        self.request["options"] = dict(reserved=[dict(x=-64, y=-64, width=64, height=128)])
        plan = self.plan(key)
        site = plan["placements"][0]
        self.assertGreaterEqual(site["x"], 0)
        layout = site["layout"]
        self.assertEqual(layout["reserves"], [dict(x=12, y=4, width=6, height=7)])
        self.assertEqual([p["position"] for p in layout["ports"]], [[4, 4.5], [10, 10.5]])
        self.assertEqual(len(layout["entities"]), len(column()))
        self.assertEqual(plan["requirements"]["products"]["iron-plate"]["installed_capacity"], "75")

    def test_rate_uses_plan_game_data(self):
        old, _ = save(self.library, self.iron, FURNACES)
        game = changed(speeds={"electric-furnace": 1})
        with self.assertRaisesRegex(ValueError, "different analysis or game data"):
            self.plan(old, game=game)
        key, result = save(self.library, self.iron, FURNACES, game)
        self.assertEqual(result["compatibility"]["proposal"]["rate"], "75/2")
        self.request["production_request"]["targets"]["iron-plate"] = "75/2"
        self.assertEqual(self.plan(key, game=game)["instances"][0]["products"]["iron-plate"]["capacity"], "75/2")

    def test_snapshot_recipe(self):
        data = snapshot()
        recipe = data["recipes"]["electronic-circuit"]
        data["recipes"]["advanced-circuit"] = dict(
            recipe, energy=12, products=[dict(recipe["products"][0], name="advanced-circuit")],
            ingredients=[dict(name=k, amount=n, type="item") for k, n in
                         (("electronic-circuit", 2), ("plastic-bar", 2), ("copper-cable", 4))])
        game = from_snapshot("synthetic", data, "cd" * 32)
        key, result = save(self.library, self.red, CIRCUITS, game)
        self.assertEqual(result["compatibility"]["proposal"]["rate"], "45/2")
        self.request["production_request"].update(targets={"advanced-circuit": "45/2"}, raw_limits={"plastic-bar": 45})
        self.assertEqual(self.plan(key, game=game)["instances"][0]["products"]["advanced-circuit"]["capacity"], "45/2")
        self.assertNotIn("advanced-circuit", game.recipes)

    def test_importer_origin_includes_tiles(self):
        entry = self.import_entry(column(), tiles=[dict(name="concrete", position=dict(x=-2, y=-1))])
        key, _ = save(self.library, entry, FURNACES)
        self.request["production_request"] = dict(targets={"iron-plate": 75}, machines={"smelting": "electric-furnace"})
        self.request["options"] = dict(fixed={"iron-plate-1": dict(x=0, y=0, orientation=90)})
        site = self.plan(key)["placements"][0]
        self.assertEqual((site["width"], site["height"]), (16, 16))
        self.assertEqual(site["layout"]["ports"][0]["position"], [6, 5.5])
        self.assertEqual(site["layout"]["entities"][0]["x"], 6.5)

    def test_belt_limit_blocks_nominal_capacity_claim(self):
        game = changed(belt=60)
        key, result = save(self.library, self.iron, FURNACES, game)
        self.assertEqual(result["compatibility"]["proposal"]["rate"], "60")
        self.request["production_request"]["targets"]["iron-plate"] = 60
        plan = self.plan(key, game=game)
        self.assertNotEqual(plan["instances"][0]["layout"]["id"], "blueprint/" + self.iron)

    def test_unsupported_proposal_cannot_be_selected(self):
        entry = self.import_entry(from_layout("iron-gear-wheel")["entities"])
        key, result = save(self.library, entry, {})
        self.assertEqual(result["compatibility"]["readiness"], "ready")
        with self.assertRaisesRegex(ValueError, "Only electric"):
            self.plan(key)

    def test_advanced_circuit_with_external_plastic(self):
        self.assertEqual(inspect(self.library, self.red)["compatibility"]["readiness"], "manual_annotation")
        key, result = save(self.library, self.red, CIRCUITS)
        self.assertEqual(result["compatibility"]["proposal"]["rate"], "45")
        req = self.request["production_request"]
        req["targets"] = {"advanced-circuit": 45}
        self.assertEqual(self.plan()["targets"]["advanced-circuit"]["status"], "unsupported")
        with self.assertRaisesRegex(ValueError, "plastic-bar"):
            self.plan(key)
        req["raw_limits"] = {"plastic-bar": 90}
        plan = self.plan(key)
        self.assertEqual(plan["status"], "complete")
        self.assertEqual(plan["requirements"]["raw"]["plastic-bar"]["required"], "90")
        site = next(p for p in plan["placements"] if p["id"] == "advanced-circuit-1")
        self.assertEqual(site["layout"]["status"], "blueprint-backed")
        self.assertEqual(len(site["layout"]["ports"]), 5)
        self.assertEqual(len(site["layout"]["entities"]), len(from_layout("advanced-circuit")["entities"]))
        req["raw_limits"]["plastic-bar"] = 45
        self.assertEqual(self.plan(key)["targets"]["advanced-circuit"]["achieved"], "45/2")

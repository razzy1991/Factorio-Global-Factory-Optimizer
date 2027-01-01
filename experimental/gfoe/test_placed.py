"""Planner save records through the engine endpoint, using a disposable library."""
import json
import tempfile
import unittest
from pathlib import Path

from .annotations import save
from .api import dispatch
from .blueprints import BlueprintCatalog
from .engine_fixtures import world
from .game_catalog import from_snapshot
from .recipes import BUILT_IN
from .test_annotations import CIRCUITS, FURNACES, column
from .test_blueprints import blueprint, exchange
from .test_intelligence import from_layout, modules
from .test_snapshot_plans import changed, snapshot


class PlacedProduction(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.library = BlueprintCatalog(Path(folder.name) / "library.sqlite3")
        self.data = dict(map=world(128, (-60, -60), (50, -60)),
                         production_request=dict(targets={"iron-plate": 150}))
        self.iron = self.import_entry(column(), FURNACES)

    def import_entry(self, entities, notes, game=BUILT_IN, **extra):
        self.library.import_text("test", exchange(blueprint(entities=entities, **extra)))
        item = self.library.entries()[-1]
        key, _ = save(self.library, item["id"], notes, game, ref=item["ref"])
        return dict(id="blueprint-1", blueprint=item["id"], ref=item["ref"], name=item["name"],
                    estimated=False, annotation=key, x=0, y=0, width=int(item["width"]),
                    height=int(item["height"]), orientation=0)

    def plan(self, *placements, game=BUILT_IN, status=200, **extra):
        body = json.dumps(dict(self.data, blueprints=placements, **extra)).encode()
        code, plan = dispatch("POST", "/api/engine/plan", body, game, self.library)
        self.assertEqual(code, status)
        return json.loads(json.dumps(plan, allow_nan=False))

    def revisions(self, item, game=BUILT_IN, status=200):
        path = f"/api/blueprints/{item['blueprint']}/{item['ref']}/annotations"
        code, result = dispatch("GET", path, b"", game, self.library)
        self.assertEqual(code, status)
        return result

    def test_revision_listing_is_copy_specific_and_read_only(self):
        self.library.import_text("another source", exchange(blueprint(entities=column())))
        copy = dict(self.iron, ref=self.library.entries()[-1]["ref"])
        self.assertNotEqual(copy["ref"], self.iron["ref"])
        self.assertEqual(self.revisions(copy), [])
        self.assertEqual(self.revisions(self.iron), [
            dict(key=self.iron["annotation"], usable=True, product="iron-plate", rate="75")])
        self.revisions(dict(copy, blueprint="a" * 64), status=404)
        self.revisions(dict(copy, ref="b" * 64), status=404)
        self.assertEqual(self.plan()["requirements"]["products"]["iron-plate"]["new_production"], "150")

    def test_revision_listing_matches_placement_and_active_game(self):
        game = changed(belt=60)
        limited, _ = save(self.library, self.iron["blueprint"], FURNACES, game)
        incomplete, _ = save(self.library, self.iron["blueprint"], {}, game)
        rows = self.revisions(self.iron, game)
        self.assertEqual(rows, [
            dict(key=incomplete, usable=False, product=None, rate=None),
            dict(key=limited, usable=True, product="iron-plate", rate="60"),
            dict(key=self.iron["annotation"], usable=False, product=None, rate=None)])
        for row in rows:
            report = self.plan(dict(self.iron, annotation=row["key"]), game=game)["blueprints"][0]
            self.assertEqual(row["usable"], not report["blockers"])
            self.assertEqual(row["rate"] or "0", report["installed"])
        red = self.import_entry(from_layout("advanced-circuit")["entities"], CIRCUITS)
        self.assertEqual(self.revisions(red), [
            dict(key=red["annotation"], usable=True, product="advanced-circuit", rate="45")])

    def test_copies_removal_and_replay(self):
        second = dict(self.iron, id="blueprint-2", x=12)
        for placements, new, machines, districts in [
                ([], "150", 8, 1), ([self.iron], "75", 4, 1), ([self.iron, second], "0", 0, 0)]:
            plan = self.plan(*placements)
            self.assertEqual(plan, self.plan(*reversed(placements)))
            self.assertEqual(plan["requirements"]["raw"]["iron-ore"]["required"], "150")
            plate = plan["requirements"]["products"]["iron-plate"]
            self.assertEqual((plate["new_production"], plate["required_machines"], len(plate["districts"])),
                             (new, machines, districts))
            self.assertEqual(plan["production"]["required"]["products"]["iron-plate"]["installed"],
                             str(75 * len(placements)))
            for p in plan["blueprints"]:
                self.assertEqual((p["installed"], p["operating"], p["operating_inputs"]),
                                 ("75", "75", {"iron-ore": "75"}))
                self.assertEqual(p["machines"][0]["count"], 2)
                self.assertTrue(all(port["instance"] == p["id"] for port in p["ports"]))
                self.assertTrue(all(port["status"] == "candidate" for port in p["ports"]))
        self.assertEqual(self.plan(self.iron)["requirements"]["products"]["iron-plate"]["new_production"], "75")
        self.assertEqual(self.plan()["requirements"]["products"]["iron-plate"]["new_production"], "150")

    def test_turns_and_move(self):
        notes = dict(FURNACES, ports=[dict(kind="in", position=[0, .5], items=["iron-ore"])])
        key, _ = save(self.library, self.iron["blueprint"], notes)
        for angle, position, normal, output in [
                (0, [10, -9.5], [-1, 0], [16, -3.5]), (90, [16.5, -10], [0, -1], [10.5, -4]),
                (180, [16, -3.5], [1, 0], [10, -9.5]), (270, [10.5, -4], [0, 1], [16.5, -10])]:
            w, h = (7, 6) if angle % 180 else (6, 7)
            p = dict(self.iron, x=10, y=-10, width=w, height=h, orientation=angle, annotation=key)
            report = self.plan(p)["blueprints"][0]
            entry, exit_ = report["ports"]
            self.assertEqual((entry["position"], entry["normal"], entry["status"], entry["capacity_per_min"]),
                             (position, normal, "verified", "900"))
            self.assertEqual((exit_["position"], exit_["status"]), (output, "candidate"))
            moved = self.plan(dict(p, x=20))["blueprints"][0]
            self.assertEqual(moved["installed"], report["installed"])
            self.assertEqual(moved["ports"][0]["position"], [position[0] + 10, position[1]])

    def test_invalid_or_unapproved_stays_reserved(self):
        unresolved = dict(self.iron)
        del unresolved["annotation"]
        for p in [unresolved, dict(self.iron, ref="a" * 64), dict(self.iron, annotation="b" * 64),
                  dict(self.iron, width=7), dict(self.iron, estimated=True), dict(self.iron, x=-80),
                  dict(self.iron, x=-60, y=-60), self.import_entry(column(), {}, label="iron-plate")]:
            plan = self.plan(p)
            report = plan["blueprints"][0]
            self.assertTrue(report["blockers"])
            self.assertEqual(report["installed"], "0")
            self.assertEqual(plan["requirements"]["products"]["iron-plate"]["new_production"], "150")
        with self.assertRaisesRegex(ValueError, "unique"):
            self.plan(self.iron, self.iron)
        overlaps = self.plan(self.iron, dict(self.iron, id="blueprint-2", x=1))
        self.assertEqual([p["installed"] for p in overlaps["blueprints"]], ["0", "0"])
        with self.assertRaisesRegex(ValueError, "protected reserved"):
            self.plan(unresolved, options=dict(fixed={"iron-plate-1": dict(x=0, y=0, orientation=0)}))

    def test_reconcile_finished_supply_and_committed_capacity(self):
        self.data["production_request"].update(installed={"iron-plate": 60}, committed={"iron-plate": 40},
                                               existing_supply={"iron-plate": 100})
        plan = self.plan(self.iron)
        self.assertEqual(plan["blueprints"][0]["operating"], "30")
        self.assertEqual(plan["requirements"]["raw"]["iron-ore"]["required"], "50")
        self.assertEqual(plan["districts"]["reused"]["iron-plate"]["output"], "50")
        self.data["production_request"]["committed"]["iron-plate"] = 61
        with self.assertRaisesRegex(ValueError, "Committed"):
            self.plan(self.iron)

    def test_recomputed_rates_and_belt_ceiling(self):
        game = changed(belt=60)
        self.assertEqual(self.plan(self.iron, game=game)["blueprints"][0]["installed"], "0")
        p = self.import_entry(column(), FURNACES, game, label="limited")
        report = self.plan(p, game=game)["blueprints"][0]
        self.assertEqual((report["theoretical"], report["installed"], report["inputs"]),
                         ("75", "60", {"iron-ore": "60"}))

    def test_explicit_recipe_and_tile_offset_without_revision(self):
        entities = column()
        for e in entities:
            if e["name"] == "electric-furnace":
                e["recipe"] = "iron-plate"
        p = self.import_entry(entities, {}, tiles=[dict(name="concrete", position=dict(x=-2, y=-1))])
        del p["annotation"]
        game = changed(speeds={"electric-furnace": 1})
        report = self.plan(p, game=game)["blueprints"][0]
        self.assertEqual(report["installed"], "75/2")
        self.assertEqual(report["ports"][0]["position"], [2, 1.5])
        self.assertEqual(report["machines"][0]["recipe_source"], "blueprint")

    def test_unsupported_settings(self):
        for fields in (dict(quality="rare"), dict(items=modules(speed_module=1)), dict(recipe="copper-plate")):
            entities = column()
            next(e for e in entities if e["name"] == "electric-furnace").update(fields)
            p = self.import_entry(entities, FURNACES)
            report = self.plan(p)["blueprints"][0]
            self.assertEqual(report["installed"], "0")
            self.assertTrue(report["blockers"])

    def test_managed_work_and_persistent_reservations(self):
        self.data["production_request"]["targets"]["iron-plate"] = 225
        reservation = dict(x=20, y=0, width=6, height=7)
        self.data["options"] = dict(reserved=[reservation])
        edit = dict(operation=dict(action="add", product="iron-plate", rate=75))
        plan = self.plan(self.iron, management=edit)
        plate = plan["requirements"]["products"]["iron-plate"]
        self.assertEqual((plate["directed"], plate["automatic"], plate["idle_capacity_used"]), ("75", "75", "75"))
        state = plan["management"]["state"]
        self.assertEqual(state["options"]["reserved"], [reservation])
        del self.data["options"]
        blocked = self.plan(dict(self.iron, x=20), management=dict(state=state))
        self.assertEqual(blocked["blueprints"][0]["blockers"], ["reserved land"])
        self.assertEqual(blocked["requirements"]["products"]["iron-plate"]["new_production"], "225")

    def test_productivity_mixed_with_new_work_and_limited_ore(self):
        data = snapshot()
        data["recipes"]["iron-plate"]["allowed_effects"] = {"productivity": True}
        data["entities"]["electric-furnace"]["module_slots"] = 2
        data["items"]["productivity-module"] = dict(module_effects=dict(productivity=.1, speed=-.1))
        game = from_snapshot("synthetic", data, "ac" * 32)
        entities = column()
        for e in entities:
            if e["name"] == "electric-furnace":
                e["items"] = modules(productivity_module=2)
        p = self.import_entry(entities, FURNACES, game)
        self.data["production_request"]["raw_limits"] = {"iron-ore": 90}
        plan = self.plan(p, game=game, status=422)
        self.assertEqual(plan["blueprints"][0]["installed"], "72")
        self.assertEqual(plan["districts"]["reused"]["iron-plate"]["inputs"], {"iron-ore": "60"})
        self.assertEqual(plan["requirements"]["raw"]["iron-ore"]["required"], "138")
        self.assertEqual(plan["targets"]["iron-plate"]["achieved"], "102")
        self.assertEqual(plan["districts"]["districts"][0]["inputs"][0]["rate"], 78)
        self.assertEqual(plan["production"]["achievable"]["products"]["iron-plate"]["operating"], "30")

    def test_advanced_circuit_inputs_and_managed_replay(self):
        p = self.import_entry(from_layout("advanced-circuit")["entities"], CIRCUITS)
        self.data["production_request"] = dict(targets={"advanced-circuit": 45}, raw_limits={"plastic-bar": 90})
        plan = self.plan(p, management={})
        self.assertEqual(plan["blueprints"][0]["operating_inputs"],
                         {"copper-cable": "180", "electronic-circuit": "90", "plastic-bar": "90"})
        self.assertEqual(plan["requirements"]["raw"]["iron-ore"]["required"], "90")
        self.assertEqual(plan["requirements"]["raw"]["copper-ore"]["required"], "225")
        state = plan["management"]["state"]
        self.assertEqual(state["options"]["reserved"], [])
        moved = self.plan(dict(p, x=20), management=dict(state=state))
        self.assertEqual(moved["requirements"], plan["requirements"])

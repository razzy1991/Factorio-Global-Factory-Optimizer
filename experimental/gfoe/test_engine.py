"""Production-driven engine. Hand balances at nominal items/min on synthetic maps only."""
import json
import random
import unittest
from collections import Counter, defaultdict
from dataclasses import replace
from fractions import Fraction
from unittest.mock import patch

from . import production
from .api import dispatch, integrated_plan
from .engine import catalog, engine_plan
from .engine_fixtures import FOLDER, build
from .engineering.cases import COPPER, IRON, fixture
from .integrate import HERE
from .layouts import companions
from .preview_map import extent, masks, normalize
from .recipes import BUILT_IN, RECIPES
from .spatial import PlacementError

REFERENCE = {"iron-plate": 1800, "electronic-circuit": 900}
PATCHES = [(IRON, -300, 0), (COPPER, 300, 0)]


def ask(targets, patches=PATCHES, size=1024, options=None, **request):
    data = fixture(targets, patches, size, **(options or {}))
    data["production_request"] = dict(targets=targets, **request)
    return data


def run(targets, **kw):
    return engine_plan(ask(targets, **kw))


def ids(plan, product):
    return [i["id"] for i in plan["instances"] if product in i["products"]]


def exact(value):
    return Fraction(value)


class ExistingSupplyTests(unittest.TestCase):
    """Production level. Finished output already available is not idle capacity."""
    def plan(self, targets, **changes):
        return production.plan(dict(
            dict(targets=targets, installed={}, committed={}, headroom=0, raw_limits={IRON: 9000, COPPER: 9000},
                 machines=dict(crafting="assembling-machine-2", smelting="stone-furnace")), **changes))

    def test_supply_replaces_production_and_its_ingredients(self):
        rows = self.plan({"electronic-circuit": 900}, existing_supply={"electronic-circuit": 300})["required"]
        row = rows["products"]["electronic-circuit"]
        self.assertEqual((row["required"], row["existing_supply_used"], row["operating"]), (900, 300, 600))
        self.assertEqual(row["inputs"], {"iron-plate": 600, "copper-cable": 1800})
        self.assertEqual(rows["raw"][COPPER]["required"], 900)

    def test_idle_capacity_still_draws_ingredients_after_supply_is_spent(self):
        rows = self.plan({"iron-gear-wheel": 100}, existing_supply={"iron-gear-wheel": 30},
                         installed={"iron-gear-wheel": 50})["required"]
        row = rows["products"]["iron-gear-wheel"]
        self.assertEqual((row["existing_supply_used"], row["surplus_used"], row["operating"]), (30, 50, 20))
        self.assertEqual(rows["raw"][IRON]["required"], 140)

    def test_exact_limit_after_supply_runs_out(self):
        # Copper feeds 900 cable on top of 1200 supplied, so 2100 / 3 = 700 of 900 circuits.
        result = self.plan({"electronic-circuit": 900}, existing_supply={"copper-cable": 1200},
                           raw_limits={IRON: 9000, COPPER: 450})
        self.assertEqual(result["uniform_fraction"], Fraction(7, 9))
        self.assertEqual(result["limiting_constraints"], [{"item": COPPER, "kind": "raw_limit"}])

    def test_invalid_supply(self):
        for supply in ({IRON: 5}, {"unknown": 5}, {"iron-plate": -1}, []):
            with self.subTest(supply=supply), self.assertRaises(ValueError):
                self.plan({"iron-plate": 10}, existing_supply=supply)

    def test_results_without_supply_are_unchanged(self):
        self.assertNotIn("existing_supply_used", self.plan({"iron-plate": 1})["required"]["products"]["iron-plate"])


class ReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = run(REFERENCE)

    def test_requirements(self):
        products, raw = (self.plan["requirements"][k] for k in ("products", "raw"))
        gross = {k: exact(v["gross_required"]) for k, v in products.items()}
        self.assertEqual(gross, {"iron-plate": 2700, "copper-plate": 1350, "copper-cable": 2700,
                                 "electronic-circuit": 900})
        self.assertEqual({k: exact(v["required"]) for k, v in raw.items()}, {IRON: 2700, COPPER: 1350})
        iron = products["iron-plate"]
        self.assertEqual([exact(iron[k]) for k in ("net_target", "internal_consumption", "new_production")],
                         [1800, 900, 2700])
        self.assertEqual((iron["required_machines"], iron["installed_machines"]), (144, 144))
        self.assertEqual(raw[IRON]["limit"], None)

    def test_three_iron_banks_are_separate_districts(self):
        self.assertEqual(self.plan["status"], "complete")
        self.assertEqual(ids(self.plan, "iron-plate"), ["iron-plate-1", "iron-plate-2", "iron-plate-3"])
        for bank in self.plan["instances"][:]:
            if "iron-plate" in bank["products"]:
                self.assertEqual(bank["layout"]["id"], "stone-iron-bank")
                self.assertEqual(bank["products"]["iron-plate"], dict(
                    machines=48, output=900.0, capacity="900", utilization=1.0))
        sites = {p["id"]: p for p in self.plan["placements"]}
        for key in ids(self.plan, "iron-plate"):
            self.assertEqual(sorted((sites[key]["width"], sites[key]["height"])), [19, 63])
            self.assertEqual(sites[key]["assigned_patch"]["name"], IRON)

    def test_partly_used_bank_reports_spare_capacity(self):
        copper = self.plan["requirements"]["products"]["copper-plate"]
        self.assertEqual((copper["required_machines"], copper["installed_machines"]), (72, 96))
        self.assertEqual((copper["installed_capacity"], copper["spare_capacity"]), ("1800", "450"))

    def test_unmodeled_needs_are_named_with_estimates(self):
        rows = {r["kind"]: r for r in self.plan["unmodeled"]}
        self.assertEqual(rows.keys(), {"fuel", "power", "mining", "logistics"})
        # 216 stone furnaces at 90 kW on 4 MJ coal.
        self.assertEqual((rows["fuel"]["item"], exact(rows["fuel"]["estimate"])), ("coal", Fraction("291.6")))
        # 25 assembler equivalents working, plus standby drain for all 30 installed.
        self.assertEqual(exact(rows["power"]["estimate"]), 3900)

    def test_same_request_gives_the_same_answer(self):
        self.assertEqual(self.plan, run(REFERENCE))


class SpatialCatalogTests(unittest.TestCase):
    key = "electronic-circuit-1"

    def circuits(self, demand=900, **kw):
        plan = run({"electronic-circuit": demand}, patches=[], size=256, **kw)
        return next(p for p in plan["placements"] if p["id"] == self.key)

    def test_partial_pair_and_external_shortage(self):
        site = self.circuits(810, raw_limits={COPPER: 900})
        match = site["schematic"]
        self.assertEqual((match["repeats"], match["utilization"], match["last_utilization"]), (5, .9, .5))
        self.assertEqual([match[k] for k in ("requested", "installed", "surplus", "ingredient_limited", "achievable")],
                         [810, 1350, 540, 900, 600])
        self.assertEqual(Counter(e["recipe"] for e in site["layout"]["entities"] if "recipe" in e),
                         {"electronic-circuit": 15, "copper-cable": 15})

    def test_mismatch_preserves_estimate_and_choice(self):
        for changes, reason in [({"machines": {"crafting": "assembling-machine-3"}}, "assembling-machine-3"),
                                ({"existing_supply": {"copper-cable": 300}}, "Ingredient"),
                                ({"machine_caps": {"electronic-circuit": 10}}, "cap")]:
            plan = run(REFERENCE, patches=[], size=256, **changes)
            site = next(p for p in plan["placements"] if p["id"] == self.key)
            gap = next(g for g in plan["gaps"]["missing_layouts"] if self.key in g["districts"])
            self.assertIn(reason, gap["reason"])
            self.assertEqual(site["footprint_source"], "estimate")
            self.assertEqual(site["layout"]["status"], "schematic")
            machines = {e["name"] for e in site["layout"]["entities"] if "recipe" in e}
            self.assertEqual(machines, {changes.get("machines", {}).get("crafting", "assembling-machine-2")})

    def test_supplied_plates_match_steel_strip_and_recipe_drift_falls_back(self):
        from .production_layouts import layout
        def steel():
            plan = run({"steel-plate": 100}, patches=[], size=128, existing_supply={"iron-plate": 500},
                       machines={"smelting": "steel-furnace"})
            return plan["placements"][0]

        self.assertEqual(steel()["schematic"]["repeats"], 3)
        wrong = layout("steel-plate")
        wrong["steps"]["steel-plate"]["ingredients"]["iron-plate"] = 4
        with patch("experimental.gfoe.production_layouts.layout", return_value=wrong):
            self.assertEqual(steel()["footprint_source"], "estimate")

    def test_fixed_growth_and_protection_at_far_corner(self):
        for angle, w, h in [(0, 108, 20), (90, 20, 108)]:
            point = dict(x=0, y=0, orientation=angle)
            options = dict(fixed={self.key: point})
            site = self.circuits(headroom="1/5", options=options)
            self.assertEqual({k: site[k] for k in point}, point)
            self.assertEqual((site["width"], site["height"]), (w, h))
            self.assertEqual(site["layout"]["reserves"], [dict(x=89, y=4, width=15, height=12)])
            options["reserved"] = [dict(x=w-1, y=h-1, width=1, height=1)]
            with self.assertRaisesRegex(PlacementError, "reserved land"):
                self.circuits(headroom="1/5", options=options)
            data = ask({"electronic-circuit": 900}, patches=[], size=256, headroom="1/5",
                       options=dict(fixed={self.key: point}))
            data["map"]["structures"] = [dict(name="steel-chest", box=[w-2, h-2, w-1, h-1])]
            with self.assertRaisesRegex(PlacementError, "protected"):
                engine_plan(data)

    def test_preview_only_products_never_reach_bank_export(self):
        plan = run({"advanced-circuit": 1, "processing-unit": 1, "electronic-circuit": 900},
                   patches=[], size=256)
        self.assertEqual({g["item"] for g in plan["gaps"]["unsupported"]}, {"advanced-circuit", "processing-unit"})
        site = next(p for p in plan["placements"] if p["id"] == self.key)
        self.assertNotIn("catalog", site)
        self.assertEqual(site["layout"]["status"], "schematic")
        self.assertFalse({"advanced-circuit", "processing-unit"} & plan["requirements"]["products"].keys())


class AccountingTests(unittest.TestCase):
    def test_shared_dependency_is_pooled_once(self):
        plan = run({"iron-gear-wheel": 400, "automation-science-pack": 300, "transport-belt": 600,
                    "electronic-circuit": 1000})
        products = plan["requirements"]["products"]
        # Gears: 400 sold + 300 packs + 600/2 belts. Iron: 2 per gear + 300 for belts + 1000 for circuits.
        self.assertEqual(exact(products["iron-gear-wheel"]["gross_required"]), 1000)
        self.assertEqual(exact(products["iron-plate"]["gross_required"]), 3300)
        self.assertEqual(exact(products["copper-plate"]["gross_required"]), 1800)
        made = Counter()
        for instance in plan["instances"]:
            for item, row in instance["products"].items():
                made[item] += row["output"]
        for item, row in products.items():
            self.assertAlmostEqual(made[item], float(exact(row["new_production"])), places=3)

    def test_net_is_default_and_gross_counts_internal_use(self):
        net = run(REFERENCE)
        gross = run({"iron-plate": 2700, "electronic-circuit": 900}, target_basis="gross")
        self.assertEqual(net["requirements"], gross["requirements"])
        self.assertEqual(net["targets"]["iron-plate"]["basis"], "net")
        row = gross["targets"]["iron-plate"]
        self.assertEqual([row[k] for k in ("basis", "requested", "net", "gross")], ["gross", "2700", "1800", "2700"])

    def test_gross_target_below_internal_use_leaves_nothing_net(self):
        row = run({"iron-plate": 500, "electronic-circuit": 900}, target_basis="gross")["targets"]["iron-plate"]
        self.assertEqual([row[k] for k in ("requested", "net", "gross")], ["500", "0", "900"])

    def test_existing_supply_removes_a_bank(self):
        plan = run(REFERENCE, existing_supply={"iron-plate": 900})
        iron = plan["requirements"]["products"]["iron-plate"]
        self.assertEqual([iron[k] for k in ("gross_required", "existing_supply_used", "new_production")],
                         ["2700", "900", "1800"])
        self.assertEqual(len(ids(plan, "iron-plate")), 2)
        self.assertEqual(plan["requirements"]["raw"][IRON]["required"], "1800")
        self.assertTrue(any(l["from"] == "existing" and l["item"] == "iron-plate" for l in plan["districts"]["links"]))

    def test_supply_covering_everything_builds_nothing(self):
        plan = run({"iron-plate": 500}, existing_supply={"iron-plate": 600})
        self.assertEqual((plan["status"], plan["instances"]), ("complete", []))
        self.assertEqual(plan["requirements"]["raw"][IRON]["required"], "0")

    def test_idle_capacity_feeds_through_the_engine(self):
        plan = run({"iron-plate": 1800}, installed={"iron-plate": 900})
        iron = plan["requirements"]["products"]["iron-plate"]
        self.assertEqual((iron["idle_capacity_used"], iron["new_production"]), ("900", "900"))
        self.assertEqual(plan["requirements"]["raw"][IRON]["required"], "1800")

    def test_random_requests_balance_across_instances(self):
        names = sorted(RECIPES)
        for seed in range(60):
            rng = random.Random(seed)
            targets = {k: rng.choice([7, 90, 400, 1300]) for k in rng.sample(names, rng.randint(1, 3))}
            request = dict(machines=dict(smelting=rng.choice(["stone-furnace", "steel-furnace", "electric-furnace"]),
                                         crafting=rng.choice(["assembling-machine-1", "assembling-machine-3"])),
                           headroom=rng.choice([0, "1/4"]),
                           existing_supply={k: rng.choice([5, 333]) for k in rng.sample(names, 2)})
            with self.subTest(seed=seed):
                plan = run(targets, patches=[], size=64, **request)     # the engine audits every balance
                made, machines = defaultdict(float), Counter()
                for instance in plan["instances"]:
                    for item, row in instance["products"].items():
                        made[item] += row["output"]
                        machines[item] += row["machines"]
                        self.assertLessEqual(row["output"], float(exact(row["capacity"])) + 1e-3)
                for item, row in plan["requirements"]["products"].items():
                    want = float(exact(row["new_production"]))
                    self.assertAlmostEqual(made[item], want, delta=max(1, want) * 1e-4)
                    self.assertEqual(machines[item], row["installed_machines"])
                    self.assertGreaterEqual(machines[item], row["required_machines"])


class InstanceTests(unittest.TestCase):
    def test_large_demand_splits_every_kind(self):
        plan = run({"electronic-circuit": 2000, "automation-science-pack": 1800, "steel-plate": 400})
        self.assertEqual(ids(plan, "electronic-circuit"), [f"electronic-circuit-{k}" for k in (1, 2, 3)])
        # 200 needed, rounded up to whole six-machine modules in the last district.
        self.assertEqual([i["products"]["automation-science-pack"]["machines"] for i in plan["instances"]
                          if "automation-science-pack" in i["products"]], [96, 96, 12])
        for instance in plan["instances"]:
            if instance["kind"] != "science":
                lead = instance["id"].rsplit("-", 1)[0]
                self.assertLessEqual(instance["products"][lead]["output"], 900)

    def test_other_products_do_not_rename_a_district(self):
        alone, both = run({"iron-plate": 1800}), run({"iron-plate": 1800, "copper-plate": 2700})
        self.assertEqual(ids(alone, "iron-plate"), ids(both, "iron-plate"))

    def test_steel_uses_the_combined_bank(self):
        plan = run({"steel-plate": 360})
        self.assertEqual([i["layout"]["id"] for i in plan["instances"]], ["stone-steel-bank"] * 2)
        self.assertEqual({k: v["machines"] for k, v in plan["instances"][0]["products"].items()},
                         {"steel-plate": 48, "iron-plate": 48})

    def test_combined_banks_win_at_any_scale(self):
        plan = run({"steel-plate": 500, "iron-plate": 900})
        self.assertEqual([i["layout"]["id"] for i in plan["instances"] if "steel-plate" in i["products"]],
                         ["stone-steel-bank"] * 3)
        self.assertEqual(exact(plan["requirements"]["products"]["iron-plate"]["gross_required"]), 3400)
        choice = next(d for d in plan["districts"]["decisions"] if d["step"] == "iron-plate")
        self.assertEqual((choice["choice"], choice["reason"]), ("distributed", "matches a catalog layout"))

    def test_circuits_keep_their_own_cable_at_any_scale(self):
        # Circuits fed with cable by belt match no layout and would have no ports.
        for scale in (1, 7, 10):
            with self.subTest(scale=scale):
                plan = run({k: v * scale for k, v in REFERENCE.items()}, size=4096)
                self.assertEqual({k for i in plan["instances"] for k in i["products"] if len(i["products"]) == 1},
                                 {"iron-plate", "copper-plate"})
                self.assertEqual([i["layout"]["id"] for i in plan["instances"] if "electronic-circuit" in i["products"]],
                                 ["schematic-electronic-circuit"] * scale)

    def test_only_the_paired_machines_keep_cable_beside_circuits(self):
        paired = {"copper-cable": "assembling-machine-2", "electronic-circuit": "assembling-machine-2"}
        self.assertEqual(companions(paired), {"copper-cable"})
        for item in paired:
            self.assertEqual(companions({**paired, item: "assembling-machine-3"}), set())
            self.assertEqual(companions({item: paired[item]}), set())

    def test_a_small_need_is_not_given_a_whole_bank(self):
        plan = run({"iron-plate": 60})
        self.assertEqual(plan["requirements"]["products"]["iron-plate"]["installed_machines"], 4)
        self.assertIsNone(plan["instances"][0]["layout"]["id"])
        self.assertIn("half", plan["gaps"]["missing_layouts"][0]["reason"])

    def test_cap_blocks_a_larger_bank_but_not_the_plan(self):
        plan = run({"iron-plate": 700}, machine_caps={"iron-plate": 40})
        self.assertEqual(plan["status"], "complete")
        self.assertEqual(plan["requirements"]["products"]["iron-plate"]["installed_machines"], 38)
        self.assertIn("cap", plan["gaps"]["missing_layouts"][0]["reason"])

    def test_headroom_keeps_reserved_space(self):
        plan = run({"iron-plate": 1800}, headroom="1/4")
        for d in plan["districts"]["districts"]:
            self.assertEqual(d["modules"][0]["reserved_modules"], 1)
        covered = run({"iron-plate": 700}, headroom="1/4")["districts"]["districts"][0]
        self.assertEqual((covered["modules"][0]["machines"], covered["modules"][0]["reserved_modules"]), (48, 0))


class GapTests(unittest.TestCase):
    def test_capacity_shortfalls(self):
        plan = run(REFERENCE, raw_limits={IRON: 1800}, machine_caps={"electronic-circuit": 5})
        self.assertEqual(plan["status"], "infeasible")
        rows = {(r["item"], r["kind"]): r for r in plan["gaps"]["shortfalls"]}
        self.assertEqual(rows[IRON, "raw_limit"], dict(item=IRON, kind="raw_limit", unit="items/min",
                                                      required="2700", available="1800", deficit="900"))
        self.assertEqual(rows["electronic-circuit", "machine_cap"]["deficit"], "5")
        # Half the circuits is the tighter limit, so half of each target is achievable.
        self.assertEqual(rows["iron-plate", "target"]["deficit"], "900")
        self.assertEqual(plan["targets"]["iron-plate"]["status"], "short")
        self.assertNotIn((COPPER, "raw_limit"), rows)

    def test_unsupported_targets_do_not_sink_the_rest(self):
        plan = run({"iron-plate": 900, "sulfuric-acid": 60, "iron-ore": 5})
        self.assertEqual(plan["status"], "partial")
        self.assertEqual([r["item"] for r in plan["gaps"]["unsupported"]], ["iron-ore", "sulfuric-acid"])
        self.assertEqual(plan["targets"]["sulfuric-acid"]["status"], "unsupported")
        self.assertEqual(plan["targets"]["sulfuric-acid"]["deficit"], "60")
        self.assertEqual(ids(plan, "iron-plate"), ["iron-plate-1"])

    def test_nothing_supported(self):
        plan = run({"plastic-bar": 60})
        self.assertEqual((plan["status"], plan["production"], plan["instances"]), ("infeasible", None, []))
        self.assertEqual(len(plan["gaps"]["unsupported"]), 1)

    def test_missing_layouts(self):
        plan = run(REFERENCE, machines=dict(smelting="steel-furnace", crafting="assembling-machine-2"))
        self.assertEqual(len(ids(plan, "iron-plate")), 3)
        missing = {r["districts"][0]: r for r in plan["gaps"]["missing_layouts"]}
        self.assertEqual(missing["iron-plate-1"]["districts"], ids(plan, "iron-plate"))
        self.assertIn("steel-furnace", missing["iron-plate-1"]["reason"])
        self.assertNotIn("electronic-circuit-1", missing)
        self.assertTrue(all(i["layout"]["readiness"] == "schematic" for i in plan["instances"]))

    def test_insufficient_space(self):
        plan = run({"iron-plate": 2700}, patches=[], size=64)
        self.assertEqual(plan["status"], "partial")
        placed = [p for p in plan["placements"] if p["status"] == "placed"]
        self.assertTrue(0 < len(placed) <= 3)
        self.assertEqual(len(plan["placements"]), 3)
        tight = ask({"iron-plate": 2700}, patches=[], size=64, options=dict(
            reserved=[dict(x=-32, y=-11, width=64, height=43)]))
        plan = engine_plan(tight)
        self.assertEqual([p["status"] for p in plan["placements"]].count("placed"), 1)
        self.assertEqual([r["outputs"] for r in plan["gaps"]["unplaced"]], [{"iron-plate": 900.0}] * 2)
        iron = plan["requirements"]["products"]["iron-plate"]
        self.assertEqual((iron["installed_capacity"], iron["placed_capacity"]), ("2700", "900"))
        self.assertTrue(plan["production"]["feasible"])

    def test_a_target_missing_a_district_upstream_is_not_called_planned(self):
        plan = run({"iron-gear-wheel": 90, "copper-plate": 900, "iron-plate": 900}, patches=[], size=64, options=dict(
            fixed={"copper-plate-1": dict(x=-32, y=-32, orientation=0)},
            reserved=[dict(x=-32, y=-13, width=40, height=45), dict(x=8, y=8, width=24, height=24)]))
        lost = {i["id"] for i in plan["instances"] if i["placement"] != "placed"}
        self.assertTrue(lost and all(k.startswith("iron-plate") for k in lost), lost)
        self.assertEqual({k: t["status"] for k, t in plan["targets"].items()},
                         {"iron-gear-wheel": "incomplete", "iron-plate": "incomplete", "copper-plate": "planned"})

    def test_readiness_separates_checked_banks_from_schematics(self):
        with patch("experimental.gfoe.entities.blueprint", return_value=None):
            plan = run({"iron-plate": 900})
        self.assertEqual(plan["instances"][0]["layout"]["readiness"], "schematic")
        self.assertIn("not available", plan["gaps"]["missing_layouts"][0]["reason"])
        from .entities import blueprint
        if not blueprint(0):
            self.skipTest("Pinned local catalog absent")
        plan = run(REFERENCE)
        ready = {i["id"]: i["layout"]["readiness"] for i in plan["instances"]}
        self.assertEqual(ready["iron-plate-1"], "construction-ready")
        self.assertEqual(ready["electronic-circuit-1"], "schematic")
        self.assertEqual(run({"steel-plate": 180})["instances"][0]["layout"]["readiness"], "blueprint-backed")


class PlacementTests(unittest.TestCase):
    def legal(self, data, plan):
        """Recheck tiles from the raw export instead of trusting the placement masks after painting."""
        free, _ = masks(normalize(data["map"]), data["options"])
        left, top = free.bounds[:2]
        used = set()
        for p in plan["placements"]:
            if p["status"] != "placed":
                continue
            x, y, r, b = extent(p)
            for j in range(y, b):
                for i in range(x, r):
                    self.assertTrue(free.rows[j - top] >> (i - left) & 1, (p["id"], i, j))
                    self.assertNotIn((i, j), used)
                    used.add((i, j))

    def test_terrain_and_protection(self):
        data = ask(REFERENCE, size=512, patches=[(IRON, -150, 0), (COPPER, 150, 0)],
                   options=dict(reserved=[dict(x=-60, y=-60, width=120, height=40)]))
        data["map"].update(water_runs=[dict(x=-100, y=y, n=200) for y in range(40, 60)],
                           rails=[dict(box=[-256, -100, 256, -98])],
                           structures=[dict(name="steel-chest", box=[-110, 20, -100, 30])],
                           cliffs=[dict(box=[-140, 30, -120, 34])])
        plan = engine_plan(data)
        self.assertEqual(plan["status"], "complete")
        self.legal(data, plan)

    def test_locked_and_turned_sites_hold(self):
        fixed = {"iron-plate-2": dict(x=0, y=-200, orientation=90), "copper-plate-1": dict(x=40, y=100, orientation=0)}
        data = ask(REFERENCE, options=dict(fixed=fixed))
        plan = engine_plan(data)
        sites = {p["id"]: p for p in plan["placements"]}
        for key, want in fixed.items():
            self.assertEqual({k: sites[key][k] for k in want}, want)
        self.assertEqual((sites["iron-plate-2"]["width"], sites["iron-plate-2"]["height"]), (19, 63))
        self.legal(data, plan)

    def test_illegal_or_stale_locks_are_rejected(self):
        for key, point in [("iron-plate-1", dict(x=-310, y=0, orientation=0)),      # on the ore
                           ("iron-plate-9", dict(x=0, y=0, orientation=0))]:        # no longer needed
            with self.subTest(key=key), self.assertRaises(PlacementError):
                run(REFERENCE, options=dict(fixed={key: point}))

    def test_destination_for_an_unsupported_target_is_ignored(self):
        plan = run({"iron-plate": 900, "plastic-bar": 5}, options=dict(
            destinations={"plastic-bar": dict(x=0, y=0), "iron-plate": dict(x=5, y=5)}))
        self.assertEqual([d["item"] for d in plan["destinations"]], ["iron-plate"])


class ContractTests(unittest.TestCase):
    def post(self, data, path="/api/engine/plan"):
        return dispatch("POST", path, json.dumps(data).encode())

    def test_statuses(self):
        self.assertEqual(self.post(ask({"iron-plate": 900}))[0], 200)
        status, body = self.post(ask({"iron-plate": 900}, raw_limits={IRON: 1}))
        self.assertEqual((status, body["error"]["code"], body["status"]), (422, "infeasible", "infeasible"))
        self.assertEqual(self.post(ask({"plastic-bar": 1}))[0], 422)

    def test_a_current_gui_request_is_accepted(self):
        data = fixture({"iron-plate": 900})
        self.assertEqual(self.post(data)[0], 200)

    def test_existing_endpoint_keeps_its_districts(self):
        data = fixture({"iron-plate": 2700})
        data["production_request"]["raw_limits"][IRON] = 2700
        plan = integrated_plan(data)
        self.assertEqual([d["id"] for d in plan["districts"]["districts"]], ["processing-1"])
        self.assertNotIn("instances", plan)

    def test_bad_requests(self):
        good = ask({"iron-plate": 900})
        for change in (dict(target_basis="half"), dict(targets={}), dict(targets={"iron-plate": -1}),
                       dict(targets={"plastic-bar": "x"}), dict(machines=dict(smelting="big-furnace")),
                       dict(typo=1), dict(existing_supply={IRON: 5}), dict(raw_limits={"coal": 1}),
                       dict(targets={"iron-plate": 10 ** 7})):
            data = dict(good, production_request=dict(good["production_request"], **change))
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.post(data)
        for data in (dict(good, extra=1), dict(map=good["map"]), []):
            with self.assertRaises(ValueError):
                self.post(data)

    def test_catalog(self):
        status, body = dispatch("GET", "/api/catalog", b"")
        self.assertEqual((status, body), (200, catalog()))
        self.assertEqual(body["products"].keys(), RECIPES.keys())
        self.assertEqual(body["defaults"]["machines"]["smelting"], "stone-furnace")
        self.assertEqual(body["belts"], {"transport-belt": 900})
        listed = {"transport-belt": 900, "turbo-transport-belt": 3600, "odd-transport-belt": Fraction(1801, 2)}
        belts = catalog(replace(BUILT_IN, belts=listed))["belts"]
        self.assertEqual(json.loads(json.dumps(belts)), dict(listed, **{"odd-transport-belt": 900.5}))
        self.assertEqual({l["product"]: l["rate"] for l in body["layouts"]},
                         {"iron-plate": 900, "copper-plate": 900, "steel-plate": 180})

    def test_committed_examples_are_current(self):
        for name, text in build():
            with self.subTest(name=name):
                self.assertEqual((FOLDER / name).read_text(encoding="utf-8"), text)

    def test_fuel_matches_the_independent_reference(self):
        scenarios = json.loads((HERE / "reference/production_v01_scenarios.json").read_bytes())["scenarios"]
        case = next(s for s in scenarios if s["id"].startswith("S1"))
        plan = run(case["targets_per_min"])
        fuel = next(r for r in plan["unmodeled"] if r["kind"] == "fuel")
        self.assertEqual(exact(fuel["estimate"]), Fraction(str(case["expected"]["furnace_fuel_coal"])))


if __name__ == "__main__":
    unittest.main()

"""District planner checks. Synthetic plans only, no private fixtures."""
import contextlib
import copy
import io
import json
import random
import tempfile
import unittest
from pathlib import Path

from experimental.gfoe.model import Bank

from .__main__ import main
from .audit import audit
from .contract import FORMAT, load
from .examples import circuits, mall, plan, science, step
from .planner import Policy, plan_districts


def district(result, id):
    return next(d for d in result["districts"] if d["id"] == id)


def steps_in(d):
    return {s for m in d["modules"] for s in m["steps"]}


def homes(result, step_id):
    return sorted(d["id"] for d in result["districts"] if step_id in steps_in(d))


def decision(result, step_id):
    return next(d for d in result["decisions"] if d["step"] == step_id)


class ContractTests(unittest.TestCase):
    def rejects(self, message, change):
        raw = circuits()
        change(raw)
        with self.assertRaisesRegex(ValueError, message):
            load(raw)

    def test_bad_plans_are_rejected(self):
        self.rejects("format", lambda p: p.update(format="other"))
        self.rejects("Duplicate step", lambda p: p["steps"].append(p["steps"][0]))
        self.rejects("category", lambda p: p["steps"][0].update(category="magic"))
        self.rejects("machines", lambda p: p["steps"][0].update(machines=0))
        self.rejects("machines", lambda p: p["steps"][0].update(machines=float("nan")))
        self.rejects("machines", lambda p: p["steps"][0].update(machines=True))
        self.rejects("outputs", lambda p: p["steps"][0].update(outputs={}))
        self.rejects("inputs", lambda p: p["steps"][0]["inputs"].update({"iron-plate": -1}))
        self.rejects("machine_size", lambda p: p["steps"][0].update(machine_size=[3]))
        self.rejects("Missing", lambda p: p["steps"][0].pop("recipe"))
        self.rejects("committed", lambda p: p["existing"].append(
            {"site": "a", "recipe": "copper-cable", "machine": "assembling-machine-2",
             "machines": 2, "committed": 3}))

    def test_bad_policy_is_rejected(self):
        for bad in ({"belt": 0}, {"growth": -1}, {"max_slots": 1}, {"weights": {"space": 1}},
                    {"placement": {"copper-cable": "sideways"}}):
            with self.assertRaises(ValueError):
                Policy(**bad)
        with self.assertRaisesRegex(ValueError, "nothing"):
            plan_districts(circuits(), Policy(placement={"nothing": "central"}))

    def test_input_is_not_changed_and_output_is_repeatable_json(self):
        raw = science()
        before = copy.deepcopy(raw)
        first = json.dumps(plan_districts(raw), allow_nan=False)
        self.assertEqual(raw, before)
        self.assertEqual(first, json.dumps(plan_districts(raw), allow_nan=False))


class GroupingTests(unittest.TestCase):
    def test_cable_is_made_beside_its_only_consumer(self):
        result = plan_districts(circuits())
        self.assertEqual([d["id"] for d in result["districts"]], ["electronic-circuit"])
        inputs = {i["item"] for i in result["districts"][0]["inputs"]}
        self.assertEqual(inputs, {"iron-plate", "copper-plate"})
        self.assertAlmostEqual(decision(result, "copper-cable")["throughput_ratio"], 2)

    def test_smelting_stays_out_of_manufacturing(self):
        result = plan_districts(science())
        self.assertEqual(homes(result, "iron-plate"), ["iron-plate"])
        self.assertEqual(district(result, "iron-plate")["kind"], "processing")

    def test_small_science_shares_a_district_and_large_science_splits(self):
        self.assertEqual(homes(plan_districts(science(90)), "automation-science-pack"),
                         homes(plan_districts(science(90)), "logistic-science-pack"))
        self.assertNotEqual(homes(plan_districts(science(900)), "automation-science-pack"),
                            homes(plan_districts(science(900)), "logistic-science-pack"))

    def shared(self, item, rate, users=4):
        """`users` separate products that each consume `rate` of one intermediate."""
        steps = [{"id": f"product-{n}", "recipe": f"product-{n}", "category": "manufacturing",
                  "machine": "assembling-machine-2", "machine_size": [3, 3], "machines": 4,
                  "inputs": {item: rate}, "outputs": {f"product-{n}": 10}} for n in range(users)]
        extra = [step("copper-cable", 3 * rate * users)] if item == "electronic-circuit" else []
        return plan("shared", steps + [step(item, rate * users)] + extra,
                    {f"product-{n}": 10 for n in range(users)})

    def test_bulky_intermediate_is_distributed(self):
        result = plan_districts(self.shared("copper-cable", 1500))
        self.assertEqual(decision(result, "copper-cable")["choice"], "distributed")
        self.assertEqual(homes(result, "copper-cable"), [f"product-{n}" for n in range(4)])
        audit(self.shared("copper-cable", 1500), result)

    def test_light_multi_input_intermediate_is_centralized(self):
        result = plan_districts(self.shared("electronic-circuit", 20))
        self.assertEqual(decision(result, "electronic-circuit")["choice"], "central")
        self.assertEqual(homes(result, "electronic-circuit"), ["electronic-circuit"])
        self.assertEqual(homes(result, "copper-cable"), ["electronic-circuit"])

    def test_weights_change_the_choice(self):
        raw = self.shared("electronic-circuit", 20)
        only = lambda name: Policy(weights={k: int(k == name) for k in Policy().weights})
        self.assertEqual(decision(plan_districts(raw, only("space")), "electronic-circuit")["choice"], "central")
        bulky = self.shared("copper-cable", 1500)
        self.assertEqual(decision(plan_districts(bulky, only("logistics")), "copper-cable")["choice"], "distributed")
        self.assertEqual(decision(plan_districts(bulky, only("expandability")), "copper-cable")["choice"], "central")

    def test_player_override_beats_the_score(self):
        raw = self.shared("electronic-circuit", 20)
        result = plan_districts(raw, Policy(placement={"electronic-circuit": "distributed"}))
        self.assertEqual(len(homes(result, "electronic-circuit")), 4)
        self.assertEqual(decision(result, "electronic-circuit")["reason"], "player override")
        audit(raw, result)

    def test_export_share_keeps_its_own_district(self):
        raw = self.shared("copper-cable", 1500, users=2)
        raw["steps"][-1] = step("copper-cable", 4000)
        raw["targets"]["copper-cable"] = 1000
        raw["supplies"]["copper-plate"] = 2000
        result = plan_districts(raw)
        self.assertEqual(homes(result, "copper-cable"), ["copper-cable", "product-0", "product-1"])
        self.assertAlmostEqual(district(result, "copper-cable")["outputs"][0]["rate"], 1000)
        audit(raw, result)

    def test_recipe_loop_terminates(self):
        raw = plan("loop", [
            {"id": a, "recipe": a, "category": "manufacturing", "machine": "m", "machine_size": [3, 3],
             "machines": 1, "inputs": {b: 5}, "outputs": {a: 10}} for a, b in (("a", "b"), ("b", "a"))],
            {"a": 5, "b": 5})
        result = plan_districts(raw)
        audit(raw, result)
        self.assertEqual(len(result["districts"]), 2)


class FootprintTests(unittest.TestCase):
    def test_smelter_estimate_matches_the_catalog_bank(self):
        raw = plan("smelt", [step("iron-plate", 1440, "processing")], {"iron-plate": 1440})
        d = plan_districts(raw)["districts"][0]
        m = d["modules"][0]
        self.assertEqual((m["slots"], m["built_modules"], m["reserved_modules"]), (48, 2, 1))
        x, y, r, b = Bank(0, 0, 1, 2, 1).box
        self.assertEqual(d["core_size"], [r - x, b - y])

    def test_one_belt_limits_a_module(self):
        # A gear machine makes 90/min and takes 180 plates/min over two input belts.
        raw = plan("gears", [step("iron-gear-wheel", 1800)], {"iron-gear-wheel": 1800})
        m = plan_districts(raw)["districts"][0]["modules"][0]
        self.assertEqual((m["slots"], m["built_modules"]), (10, 2))
        m = plan_districts(raw, Policy(belt=1800))["districts"][0]["modules"][0]
        self.assertEqual((m["slots"], m["built_modules"]), (20, 1))

    def test_bulky_local_intermediate_is_inserted_directly(self):
        # On a belt, 270 cable/min per machine would cap circuit modules at three machines.
        modules = {next(iter(m["steps"])): m for m in plan_districts(circuits())["districts"][0]["modules"]}
        self.assertEqual(modules["electronic-circuit"]["direct"], ["copper-cable"])
        self.assertEqual(modules["electronic-circuit"]["slots"], 10)

    def test_mall_recipes_share_rows(self):
        result = plan_districts(mall())
        self.assertEqual(len(result["districts"]), 1)
        d = result["districts"][0]
        self.assertEqual(d["kind"], "mall")
        self.assertTrue(any(len(m["steps"]) > 1 for m in d["modules"]))
        for m in d["modules"]:
            self.assertGreaterEqual(m["slots"] * m["built_modules"], m["machines"])


class ExpansionTests(unittest.TestCase):
    def test_reserve_covers_growth_and_costs_space(self):
        base = plan_districts(circuits(), Policy(growth=0))
        grown = plan_districts(circuits(), Policy(growth=0.5))
        a, b = base["districts"][0], grown["districts"][0]
        self.assertEqual(sum(m["reserved_modules"] for m in a["modules"]), 0)
        self.assertGreaterEqual(b["headroom"]["spatial"], 1.5)
        self.assertGreater(b["size"][0] * b["size"][1], a["size"][0] * a["size"][1])

    def test_empty_slots_avoid_a_needless_reserve(self):
        raw = plan("tiny", [step("iron-gear-wheel", 60)], {"iron-gear-wheel": 60})   # 0.67 machines
        m = plan_districts(raw)["districts"][0]["modules"][0]
        self.assertEqual((m["machines"], m["slots"], m["reserved_modules"]), (1, 2, 0))

    def test_headrooms_are_separate(self):
        # 800 circuits/min need 8.89 machines. 9 are built. The full iron belt carries 900.
        h = plan_districts(circuits(800))["districts"][0]["headroom"]
        self.assertAlmostEqual(h["production"], 9 / (800 / 90), places=3)
        self.assertAlmostEqual(h["logistics"], 900 / 800, places=3)
        self.assertGreater(h["spatial"], h["logistics"])

    def test_interface_reserves_belts_for_growth(self):
        inputs = {i["item"]: i for i in plan_districts(circuits(800))["districts"][0]["inputs"]}
        self.assertEqual((inputs["iron-plate"]["belts"], inputs["iron-plate"]["reserved_belts"]), (1, 1))
        self.assertAlmostEqual(inputs["iron-plate"]["wagons_per_min"], 800 / 4000)


class ReuseTests(unittest.TestCase):
    SITE = {"site": "old", "recipe": "electronic-circuit", "machine": "assembling-machine-2",
            "machines": 6, "committed": 4, "free_slots": 3}

    def test_reuse_then_expand_then_construct(self):
        raw = circuits(900, [self.SITE])     # 10 machines needed
        result = plan_districts(raw)
        old = district(result, "existing:old")
        self.assertTrue(old["protected"])
        self.assertIsNone(old["size"])
        m = old["modules"][0]
        self.assertEqual((m["reuse"], m["expand"], m["free_slots"]), (2, 3, 0))
        new = [m for m in district(result, "electronic-circuit")["modules"]
               if "electronic-circuit" in m["steps"]][0]
        self.assertEqual(new["machines"], 5)
        audit(raw, result)

    def test_idle_machines_everywhere_come_before_any_expansion(self):
        first = dict(self.SITE, committed=6, free_slots=10)
        second = dict(self.SITE, site="idle", committed=0, machines=10, free_slots=0)
        result = plan_districts(circuits(900, [first, second]))
        self.assertEqual(homes(result, "electronic-circuit"), ["existing:idle"])

    def test_different_machine_is_left_alone_with_a_warning(self):
        result = plan_districts(circuits(900, [dict(self.SITE, machine="assembling-machine-1")]))
        self.assertEqual(homes(result, "electronic-circuit"), ["electronic-circuit"])
        self.assertTrue(any("old" in w for w in result["warnings"]))


class TargetTests(unittest.TestCase):
    def test_examples_meet_their_targets(self):
        for raw in (circuits(), circuits(3000), science(90), science(900), mall()):
            result = plan_districts(raw)
            self.assertTrue(result["complete"], result["unmet"])
            audit(raw, result)

    def test_shortfall_is_reported_and_never_hidden(self):
        raw = circuits()
        raw["supplies"]["iron-plate"] = 500
        result = plan_districts(raw)
        self.assertFalse(result["complete"])
        self.assertAlmostEqual(result["unmet"]["iron-plate"], 400)

    def test_audit_catches_tampering(self):
        raw = circuits()
        for change in (lambda r: r["districts"][0]["modules"][0].update(machines=1),
                       lambda r: r["districts"][0]["modules"].pop(),
                       lambda r: r["districts"][0]["inputs"].pop(),
                       lambda r: r["districts"][0]["modules"][0].update(reserved_modules=0)):
            result = plan_districts(raw)
            change(result)
            with self.assertRaises(ValueError):
                audit(raw, result)

    def test_random_plans_add_up(self):
        for seed in range(400):
            rng = random.Random(seed)
            items = [f"i{n}" for n in range(8)]
            steps = []
            for n in range(rng.randint(1, 9)):
                into = rng.sample(items, rng.randint(0, 3))
                out = rng.sample([i for i in items if i not in into], rng.choice((1, 1, 1, 2)))
                steps.append({
                    "id": f"s{n}", "recipe": f"r{rng.randint(0, 5)}", "machine": rng.choice("ab"),
                    "category": rng.choice(("extraction", "processing", "manufacturing", "manufacturing",
                                            "science", "mall")),
                    "machine_size": [rng.randint(2, 5), 3], "machines": rng.choice((0.3, 4, 57.5, 210)),
                    "inputs": {i: rng.choice((0, 7, 450, 3100)) for i in into},
                    "outputs": {i: rng.choice((5, 900, 2750)) for i in out}})
            existing = [{"site": f"e{rng.randint(0, 1)}{n}", "recipe": f"r{rng.randint(0, 5)}",
                         "machine": rng.choice("ab"), "machines": 9, "committed": rng.randint(0, 9),
                         "free_slots": rng.randint(0, 20)} for n in range(rng.randint(0, 3))]
            raw = plan("random", steps, {rng.choice(items): 500}, existing)
            raw["fluids"] = rng.sample(items, rng.randint(0, 2))
            if rng.random() < 0.3:
                raw["supplies"] = {}
            placement = {s["id"]: rng.choice(("central", "distributed")) for s in steps if rng.random() < 0.2}
            with self.subTest(seed=seed):
                audit(raw, plan_districts(raw, Policy(growth=rng.choice((0, 0.5, 2)), placement=placement)))


class CommandTests(unittest.TestCase):
    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(args)
        return out.getvalue()

    def test_plan_file_gives_the_same_json_as_the_example(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "plan.json"
            path.write_text(json.dumps(mall()), encoding="utf-8")
            self.assertEqual(self.run_main(str(path), "--json"), self.run_main("mall", "--json"))

    def test_summary_names_each_district_and_override(self):
        text = self.run_main("science", "--place", "electronic-circuit=central")
        self.assertIn("science-1", text)
        self.assertIn("player override", text)


if __name__ == "__main__":
    unittest.main()

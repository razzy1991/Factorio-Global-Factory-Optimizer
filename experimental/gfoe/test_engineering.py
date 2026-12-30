"""Focused checks of the independent scoring rules and synthetic references."""
import json
import math
import unittest
from pathlib import Path

from .api import integrated_plan
from .engineering.cases import COPPER, IRON, PLATES, PORTS, chambers, established, fixture, grove
from .engineering.gates import BEST, FIXED, check, examples, failed, marked, stable, suite, translated
from .engineering.probe import patches, sampling, turned
from .engineering.run import results
from .engineering.score import beside, center, clear, score
from .preview_map import masks, normalize
from .spatial import cost


class EngineeringTests(unittest.TestCase):
    def test_free_clearing(self):
        self.assertEqual(stable(), {"padding": True, "trees": True})
        bare = integrated_plan(grove())["placements"]
        for spacing, rocks in [(4, []), (None, [dict(box=[-120, -120, 120, 120])]),
                               (4, [dict(box=[-20, 27, 19, 46])])]:
            with self.subTest(spacing=spacing, rocks=rocks):
                data = grove(spacing=spacing)
                data["map"]["rocks"] = rocks
                plan = integrated_plan(data)
                self.assertEqual(plan["placements"], bare)
                self.assertAlmostEqual(score(data, plan)["total"], 900 * math.hypot(.5, 32.5))

    def test_site_refinement(self):
        self.assertEqual(turned(), ("placed", False, True))
        chosen, optimum = sampling(256)
        self.assertEqual(chosen, optimum)
        for name, data, plan, best, known in suite():
            if name in ("separate", "competing", "stock", "forest"):
                with self.subTest(name=name):
                    self.assertTrue(check(data, plan, best, **known)[1]["near_ore"])

    def test_refinement_preserves_stock_tie_break(self):
        self.assertEqual(dict(patches())["one minute of ore"][1], 9000000)

    def test_only_consented_cliffs_cost_construction(self):
        data = grove(spacing=4)
        data["map"].update(rocks=[dict(box=[-20, 27, 20, 47])])

        def evaluate(consent):
            free, clearing = masks(normalize(data["map"]), dict(allow_cliff_removal=consent))
            return clear(free, (-20, 27, 20, 47)), cost((-20, 27), 40, 20, free, clearing, (0, 0), (0, 0))[0]

        legal, base = evaluate(False)
        self.assertTrue(legal)
        data["map"]["cliffs"] = [dict(box=[-20, 27, 0, 47])]
        self.assertFalse(evaluate(False)[0])
        legal, penalty = evaluate(True)
        self.assertTrue(legal)
        self.assertAlmostEqual(penalty - base, .20 * .5)

    def test_distance_and_assignment(self):
        data = grove(128)
        plan = integrated_plan(data)
        site, = plan["placements"]
        site.update(x=-20, y=25)
        row = score(data, plan)
        self.assertAlmostEqual(row["total"], 900 * math.hypot(.5, 34.5))
        self.assertAlmostEqual(row["baseline"], 900 * math.hypot(.5, 24.5))
        self.assertAlmostEqual(row["excess"], row["total"] - row["baseline"])
        self.assertEqual((row["correct"], row["new_ore_links"], row["room"]), (1, 1, 1))
        claim = site.pop("assigned_patch")
        inferred = score(data, plan)
        self.assertEqual(inferred["total"], row["total"])
        self.assertEqual((inferred["correct"], inferred["inferred"]), (0, 1))
        located = score(data, plan, sinks={"iron-plate": [0, 0]})
        self.assertEqual(located["final_links_excluded"], 0)
        self.assertAlmostEqual(located["total"], 2 * row["total"])
        self.assertAlmostEqual(located["baseline"], 2 * row["baseline"])
        site["assigned_patch"] = dict(claim, name=COPPER)
        self.assertIsNone(score(data, plan)["total"])

    def test_best_patch_and_stock(self):
        data = fixture({"iron-plate": 900}, [(IRON, -85, 0), (IRON, 85, 0)], 256)
        plan = integrated_plan(data)
        site, = plan["placements"]
        patch = site["assigned_patch"]
        site.update(x=65 if patch["x"] < 0 else -105, y=25)
        self.assertEqual(score(data, plan)["correct"], 0)
        for r in data["map"]["resources"]:
            if r["x"] * patch["x"] < 0:
                r["amount"] = .1
        self.assertEqual(score(data, plan)["correct"], 1)

    def test_nearest_against_every_start(self):
        data = fixture({"iron-plate": 30}, [], 64, reserved=[dict(x=-10, y=-10, width=26, height=20)])
        mask, _ = masks(normalize(data["map"]), data["options"])
        patches = [dict(name=IRON, x=x, y=y, anchor=[x, y]) for x, y in [(-2, 3), (6, -9)]]
        site = beside(mask, dict(width=7, height=10), patches)
        expected = min(math.dist((x + 3.5, y + 5), (p["x"], p["y"]))
                       for x in range(-32, 26) for y in range(-32, 23)
                       if clear(mask, (x, y, x + 7, y + 10)) for p in patches)
        self.assertEqual(min(math.dist(center(site), (p["x"], p["y"])) for p in patches), expected)

    def test_protection_and_growth_room(self):
        data = fixture(PLATES)
        plan = integrated_plan(data)
        a, b = plan["placements"]
        a.update(x=0, y=0)
        b.update(x=0, y=0)
        self.assertEqual(score(data, plan)["collisions"], [b["id"]])
        b.update(x=60, y=0)
        data["map"].update(rails=[dict(box=[44, 0, 46, 2])], cliffs=[dict(x=60, y=0)])
        self.assertCountEqual(score(data, plan)["protected"], [a["id"], b["id"]])
        data["options"]["allow_cliff_removal"] = True
        self.assertEqual(score(data, plan)["protected"], [a["id"]])
        data["options"]["reserved"] = [dict(x=60, y=18, width=1, height=1)]
        self.assertCountEqual(score(data, plan)["protected"], [a["id"], b["id"]])
        pocket = chambers()
        recovered = score(pocket, integrated_plan(pocket))
        self.assertEqual((recovered["room"], recovered["missing"], recovered["protected"]), (0, 0, []))
        # Holding the greedy site blocks the only chamber tall enough for gears.
        pocket["options"]["fixed"] = {"processing-1": dict(x=-32, y=-32, orientation=0)}
        partial = score(pocket, integrated_plan(pocket))
        self.assertEqual((partial["room"], partial["missing"]), (0, 1))
        self.assertIsNone(partial["excess"])

    def test_existing_requires_locations(self):
        data = established(90)
        plan = integrated_plan(data)
        unlocated = score(data, plan)
        self.assertEqual(unlocated["missing"], 2)
        self.assertIsNone(unlocated["total"])
        row = score(data, plan, integrated_plan(established(60)), PORTS)
        self.assertEqual(row["missing"], 0)
        self.assertEqual(row["used"], {"iron-plate": 225})
        self.assertEqual(row["idle"], row["used"])
        self.assertEqual(row["growth"]["matched"], 3)
        self.assertGreater(row["reuse_distance"], 0)

    def test_circuits_follow_their_mines(self):
        _, plan, chain, _ = translated()
        for dx, dy in ((600, 0), (0, 300)):
            _, moved, total, _ = translated(dx, dy)
            self.assertLess(total, 333988)
            if dx:
                self.assertAlmostEqual(total, chain, places=3)
                self.assertEqual([(s["x"] - dx, s["y"]) for s in moved["placements"]],
                                 [(s["x"], s["y"]) for s in plan["placements"]])

    def test_fixed_receiver_leg_is_separate(self):
        data, plan, chain, _ = translated(600, receiver=FIXED)
        row, = plan["destinations"]
        sinks = {"electronic-circuit": list(FIXED)}
        self.assertAlmostEqual(score(data, plan, sinks=sinks)["total"], chain + row["haul"], places=3)
        self.assertLess(chain + row["haul"], score(data, translated(600)[1], sinks=sinks)["total"] + 1e-6)

    def test_marked_receivers_keep_the_haul_mark(self):
        for name, data, plan, best, known in marked():
            with self.subTest(name=name):
                self.assertEqual(failed(check(data, plan, best, **known)[1]), [])

    def test_known_verdicts(self):
        for name, expected, (data, plan, best) in examples():
            with self.subTest(name=name):
                self.assertEqual(failed(check(data, plan, best)[1]), expected)

    def test_best_known_layouts_pass(self):
        # A new orientation can beat the fixed reference. Check it against the recorded planner.
        recorded = Path(__file__).parent / "engineering/current.jsonl"
        baseline = {row["case"]: row for row in map(json.loads, recorded.read_text().splitlines())}
        seen = set()
        for name, data, plan, best, known in suite():
            with self.subTest(name=name):
                row, marks, _ = check(data, best, best, **known)
                self.assertEqual(failed(marks), [])
                self.assertTrue(marks["haul"])
                self.assertLessEqual(row["total"], baseline[name]["total"] + 1e-6)
                actual = score(data, plan, **known)["total"]
                if name == "central":
                    # The two turned banks are a new witness, not a replacement haul reference.
                    self.assertAlmostEqual(actual, 900 * (math.hypot(107.5, .5) + math.hypot(62.5, .5)) * 2)
                    self.assertLess(actual, row["total"])
                else:
                    self.assertLessEqual(row["total"], actual + 1e-6)
            seen.add(name)
        complete = {n for n, r in results() if r["status"] == "complete" and not n.endswith("_reference")}
        self.assertEqual(seen | {"chambers"}, complete)  # recovery case has no approved haul reference
        self.assertEqual(seen, BEST.keys())

    def test_suite_coverage(self):
        rows = dict(results())
        self.assertEqual({n for n, r in rows.items() if r["status"] == "unsupported"},
                         {"unloading", "bus", "rail", "oil", "power", "foundry", "freshness"})
        for name, row in rows.items():
            with self.subTest(name=name):
                geometry = row.get("geometry", row)
                if geometry["status"] == "unsupported":
                    continue
                self.assertFalse(geometry["protected"] or geometry["collisions"])
                if name.endswith("_reference"):
                    self.assertEqual(geometry["status"], "complete")
                    self.assertIsNotNone(geometry["total"])
                    self.assertEqual(geometry["correct"], geometry["new_ore_links"])

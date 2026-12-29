"""Hand balances at nominal items/min. Only the checked-in request and base subset are used."""
import json
import subprocess
import sys
import unittest
from fractions import Fraction
from pathlib import Path

from .production import plan, unique_fields
from .recipes import Recipe, production_order

HERE = Path(__file__).parent


def request(targets, **changes):
    data = dict(targets=targets, installed={}, committed={}, headroom=0,
                machines={"crafting": "assembling-machine-2", "smelting": "steel-furnace"},
                raw_limits={"iron-ore": 10000, "copper-ore": 10000})
    return dict(data, **changes)


class ProductionTests(unittest.TestCase):
    def test_circuits_use_operating_rate(self):
        result = plan(request({"electronic-circuit": 61}))
        self.assertTrue(result["feasible"])
        rows = result["required"]["products"]
        circuit = rows["electronic-circuit"]
        self.assertEqual(circuit["inputs"], {"iron-plate": 61, "copper-cable": 183})
        self.assertEqual(circuit["required_machines"], 1)
        self.assertEqual(circuit["planned_capacity"], 90)
        self.assertEqual(circuit["utilization"], Fraction(61, 90))
        self.assertEqual(circuit["excess_capacity"], 29)
        # Two cables per craft. Rounding to two assemblers must not double consumption.
        self.assertEqual(rows["copper-cable"]["required_machines"], 2)
        self.assertEqual(rows["copper-plate"]["operating"], Fraction(183, 2))
        self.assertEqual(rows["copper-plate"]["per_machine"], Fraction(75, 2))
        self.assertEqual(rows["copper-plate"]["required_machines"], 3)

    def test_logistic_science(self):
        required = plan(request({"logistic-science-pack": 60}))["required"]
        rows = required["products"]
        self.assertEqual(rows["logistic-science-pack"]["required_machines"], 8)
        self.assertEqual(rows["inserter"]["required"], 60)
        self.assertEqual(rows["transport-belt"]["required"], 60)
        self.assertEqual(rows["iron-gear-wheel"]["required"], 90)
        # Each inserter costs 4 iron and 1.5 copper, each belt 1.5 iron.
        self.assertEqual(required["raw"]["iron-ore"]["required"], 330)
        self.assertEqual(required["raw"]["copper-ore"]["required"], 90)

    def test_mall(self):
        required = plan(request({"transport-belt": 2, "inserter": 1,
                                 "assembling-machine-2": 1}))["required"]
        rows = required["products"]
        self.assertEqual(rows["assembling-machine-1"]["required"], 1)
        self.assertEqual(rows["steel-plate"]["required"], 2)
        self.assertEqual(rows["electronic-circuit"]["required"], 7)
        self.assertEqual(rows["iron-gear-wheel"]["required"], 12)
        # 11 direct + 24 gears + 7 circuits + 10 steel.
        self.assertEqual(required["raw"]["iron-ore"]["required"], 52)
        self.assertEqual(required["raw"]["copper-ore"]["required"], Fraction(21, 2))

    def test_shared_target_and_intermediate_spend_surplus_once(self):
        result = plan(request({"iron-gear-wheel": 10, "automation-science-pack": 40,
                               "logistic-science-pack": 20},
                              installed={"iron-gear-wheel": 100}, committed={"iron-gear-wheel": 45}))
        gear = result["required"]["products"]["iron-gear-wheel"]
        self.assertEqual(gear["required"], 80)
        self.assertEqual(gear["surplus"], 55)
        self.assertEqual(gear["surplus_used"], 55)
        self.assertEqual(gear["operating"], 25)
        self.assertEqual(gear["inputs"], {"iron-plate": 50})

    def test_fixed_surplus_and_tied_ore_limits(self):
        result = plan(json.loads((HERE / "production_request.json").read_bytes()))
        # Above 20 packs of each, iron = 7.5q - 20 and copper = 2.5q - 30.
        self.assertFalse(result["feasible"])
        self.assertEqual(result["uniform_fraction"], Fraction(2, 3))
        self.assertEqual(result["limiting_constraints"], [
            {"item": "copper-ore", "kind": "raw_limit"}, {"item": "iron-ore", "kind": "raw_limit"}])
        for target in result["targets"].values():
            self.assertEqual(target, {"requested": 60, "achieved": 40, "deficit": 20})
        self.assertEqual(result["required"]["raw"]["iron-ore"]["deficit"], 150)
        self.assertEqual(result["required"]["raw"]["copper-ore"]["deficit"], 50)
        self.assertEqual(result["required"]["products"]["copper-plate"]["machine_deficit"], 2)
        achieved = result["achievable"]
        self.assertEqual(achieved["products"]["electronic-circuit"]["operating"], 20)
        self.assertEqual(achieved["raw"]["copper-ore"]["required"], 70)
        self.assertEqual(achieved["raw"]["iron-ore"]["required"], 280)

    def test_machine_cap_after_multiple_surpluses(self):
        result = plan(request({"electronic-circuit": 120},
                              installed={"electronic-circuit": 10, "copper-cable": 40},
                              committed={"copper-cable": 10}, machine_caps={"copper-cable": 1}))
        # 10 existing circuits + (30 spare cables + 180 new) / 3 = 80.
        self.assertEqual(result["uniform_fraction"], Fraction(2, 3))
        self.assertEqual(result["limiting_constraints"], [{"item": "copper-cable", "kind": "machine_cap"}])
        self.assertEqual(result["achievable"]["products"]["copper-cable"]["required_machines"], 1)

    def test_zero_cap_and_idle_capacity(self):
        data = request({"electronic-circuit": 10}, machine_caps={"copper-cable": 0})
        self.assertEqual(plan(data)["uniform_fraction"], 0)
        data["installed"] = {"electronic-circuit": 20}
        result = plan(data)
        self.assertTrue(result["feasible"])
        self.assertEqual(result["required"]["raw"]["iron-ore"]["required"], 0)
        row = result["required"]["products"]["electronic-circuit"]
        self.assertEqual(row["surplus_used"], 10)
        self.assertEqual(row["required_machines"], 0)
        self.assertEqual(row["utilization"], 0)

    def test_headroom_is_not_built(self):
        result = plan(request({"automation-science-pack": 18}, headroom="1/4",
                              machine_caps={"automation-science-pack": 2}))
        self.assertTrue(result["feasible"])
        rows = result["required"]["products"]
        pack = rows["automation-science-pack"]
        self.assertEqual(pack["required_machines"], 2)
        self.assertEqual(pack["reserved_machines"], 1)
        self.assertEqual(pack["planned_capacity"], 18)
        self.assertEqual(rows["iron-plate"]["required"], 36)
        self.assertEqual(rows["iron-gear-wheel"]["reserved_machines"], 0)

    def test_unsupported_and_cycle(self):
        for name in ("sulfuric-acid", "advanced-oil-processing", "unknown"):
            with self.assertRaisesRegex(ValueError, "Unsupported recipe: " + name):
                plan(request({name: 1}))
        with self.assertRaisesRegex(ValueError, "Unsupported recipe: missing"):
            production_order(["a"], {"a": Recipe({"missing": 1})})
        with self.assertRaisesRegex(ValueError, "Recipe cycle: a -> b -> a"):
            production_order(["a"], {"a": Recipe({"b": 1}), "b": Recipe({"a": 1})})

    def test_validation(self):
        for changes in [dict(targets={}), dict(targets={"inserter": -1}), dict(headroom="-1/4"),
                        dict(committed={"inserter": 2}, installed={"inserter": 1}),
                        dict(installed={"inserter": True}), dict(installed={"unknown": 1}),
                        dict(raw_limits={"iron-ore": 3}), dict(raw_limits={"water": 2}),
                        dict(machines={"crafting": "steel-furnace"}), dict(machines={}),
                        dict(machine_caps={"inserter": "1/2"}), dict(machine_caps={"inserter": -1}),
                        dict(headroom="1/0"), dict(typo=1)]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                plan(dict(request({"inserter": 1}), **changes))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            json.loads('{"inserter":1,"inserter":2}', object_pairs_hook=unique_fields)

    def test_decimal_and_fraction_targets(self):
        targets = json.loads('{"iron-plate":0.1,"iron-gear-wheel":"1/3"}', parse_float=Fraction)
        result = plan(request(targets, machines={"smelting": "stone-furnace",
                                                 "crafting": "assembling-machine-3"}))
        self.assertEqual(result["required"]["raw"]["iron-ore"]["required"], Fraction(23, 30))
        self.assertEqual(result["required"]["products"]["iron-gear-wheel"]["per_machine"], 150)

    def test_cli_matches_example_bytes(self):
        command = [sys.executable, "-B", "-m", "experimental.gfoe.production",
                   str(HERE / "production_request.json")]
        runs = [subprocess.run(command, check=True, capture_output=True, cwd=HERE.parents[1])
                for _ in range(2)]
        self.assertEqual(runs[0].stdout, runs[1].stdout)
        self.assertEqual(runs[0].stdout, (HERE / "production_plan.json").read_text().encode())
        self.assertIn(b"nominal items/min", runs[0].stderr)
        self.assertIn(b"INFEASIBLE", runs[0].stderr)

"""Shared machine rates and recipe ratios. Expected values are worked out by hand."""
import unittest
from fractions import Fraction as F
from unittest.mock import patch

from . import layouts, model, production, production_layouts, rates, spatial
from .engine import engine_plan
from .engineering.cases import fixture
from .recipes import RECIPES, SPEEDS, Recipe, machine_config

STONE, ASSEMBLER = machine_config("smelting", "stone-furnace"), machine_config("crafting", "assembling-machine-2")


class RateTests(unittest.TestCase):
    def test_hand_rates_for_every_recipe(self):
        # 60 x speed x yield / seconds, with a stone furnace or assembling machine 2.
        expected = {
            "iron-plate": F(75, 4), "copper-plate": F(75, 4), "steel-plate": F(15, 4), "iron-gear-wheel": 90,
            "copper-cable": 180, "electronic-circuit": 90, "transport-belt": 180, "inserter": 90,
            "assembling-machine-1": 90, "assembling-machine-2": 90, "automation-science-pack": 9,
            "logistic-science-pack": F(15, 2)}
        actual = {item: rates.output_per_min(r, STONE if r.category == "smelting" else ASSEMBLER)
                  for item, r in RECIPES.items()}
        self.assertEqual(actual, expected)

    def test_crafts_ignore_yield_and_output_scales_with_count(self):
        cable = RECIPES["copper-cable"]
        self.assertEqual(rates.crafts_per_min(cable, ASSEMBLER), 90)
        self.assertEqual(rates.output_per_min(cable, ASSEMBLER, 3), 540)
        self.assertEqual(rates.output_per_min(cable, ASSEMBLER, 0), 0)

    def test_ratios_divide_by_yield_and_keep_recipe_order(self):
        self.assertEqual(list(rates.input_ratios(RECIPES["transport-belt"]).items()),
                         [("iron-plate", F(1, 2)), ("iron-gear-wheel", F(1, 2))])
        self.assertEqual(list(rates.input_ratios(RECIPES["electronic-circuit"]).items()),
                         [("iron-plate", 1), ("copper-cable", 3)])

    def test_units_round_up_exactly(self):
        for output, headroom, count in [(0, 0, 0), (2700, 0, 144), (2700 + F(1, 10**12), 0, 145),
                                        (900, F(1, 3), 64), (900, F(1, 10), 53)]:
            with self.subTest(output=output, headroom=headroom):
                self.assertEqual(rates.units_needed(output, F(75, 4), headroom), count)

    def test_floats_are_a_caller_bug(self):
        plate = RECIPES["iron-plate"]
        for call in (lambda: rates.units_needed(1.0, 1), lambda: rates.units_needed(1, 1.0),
                     lambda: rates.units_needed(1, 1, .1),
                     lambda: rates.output_per_min(plate, rates.MachineConfig("m", 1.0)),
                     lambda: rates.output_per_min(plate, STONE, 1.0),
                     lambda: rates.crafts_per_min(Recipe({}, seconds=3.2), STONE),
                     lambda: rates.input_ratios(Recipe({"iron-ore": 1.0}))):
            with self.assertRaises(TypeError):
                call()

    def test_invalid_values_are_named(self):
        plate = RECIPES["iron-plate"]
        for field, call in [
                ("seconds", lambda: rates.crafts_per_min(Recipe({}, seconds=F(0)), STONE)),
                ("speed", lambda: rates.crafts_per_min(plate, rates.MachineConfig("m", -1))),
                ("amount", lambda: rates.output_per_min(Recipe({}, amount=0), STONE)),
                ("amount", lambda: rates.input_ratios(Recipe({"iron-ore": 1}, amount=0))),
                ("count", lambda: rates.output_per_min(plate, STONE, -1)),
                ("per_unit", lambda: rates.units_needed(1, 0)),
                ("output", lambda: rates.units_needed(-1, 1)),
                ("headroom", lambda: rates.units_needed(1, 1, -1))]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                call()

    def test_unknown_machines(self):
        for category, name in [("smelting", "assembling-machine-2"), ("chemistry", "stone-furnace")]:
            with self.assertRaises(ValueError):
                machine_config(category, name)
        self.assertEqual({c: {n: machine_config(c, n).speed for n in s} for c, s in SPEEDS.items()}, SPEEDS)


class ModuleCapacityTests(unittest.TestCase):
    def test_internal_feed_limits_the_product(self):
        got = rates.module_capacity("circuit", dict(circuit=F(270), cable=F(540)), dict(cable=F(3)))
        self.assertEqual(got, rates.ModuleCapacity(nominal=270, limited=180, bottleneck="cable"))

    def test_product_is_the_limit_without_feeds_or_on_a_tie(self):
        self.assertEqual(rates.module_capacity("gear", dict(gear=540), {}), rates.ModuleCapacity(540, 540, "gear"))
        tied = rates.module_capacity("circuit", dict(circuit=180, cable=540), dict(cable=3))
        self.assertEqual((tied.limited, tied.bottleneck), (180, "circuit"))

    def test_tied_feeds_are_named_in_order_whatever_the_input_order(self):
        for names in ("ba", "ab"):
            got = rates.module_capacity("p", dict(p=9, **{n: 4 for n in names}), {n: 2 for n in names})
            self.assertEqual((got.limited, got.bottleneck), (2, "a"))

    def test_unsupported_shapes(self):
        for nominal, feeds in [(dict(a=1), {}), (dict(p=1, a=1), {}), (dict(p=1), dict(a=1)),
                               (dict(p=1), dict(p=1)), (dict(p=0), {}), (dict(p=1, a=1), dict(a=0))]:
            with self.subTest(nominal=nominal, feeds=feeds), self.assertRaises(ValueError):
                rates.module_capacity("p", nominal, feeds)
        with self.assertRaises(TypeError):
            rates.module_capacity("p", dict(p=1.5), {})


class SchematicMatchTests(unittest.TestCase):
    def circuits(self):
        data = fixture({"electronic-circuit": 900}, [], 256)
        data["production_request"] = dict(targets={"electronic-circuit": 900})
        plan = engine_plan(data)
        return next(p for p in plan["placements"] if p["id"] == "electronic-circuit-1")

    def test_module_steps_are_exact(self):
        steps = production_layouts.module_steps("electronic-circuit")
        self.assertEqual({i: (s.machine, s.count, s.output) for i, s in steps.items()},
                         {"copper-cable": (ASSEMBLER, 3, 540), "electronic-circuit": (ASSEMBLER, 3, 270)})
        self.assertEqual(steps["copper-cable"].recipe, RECIPES["copper-cable"])
        for product in production_layouts.PRODUCTS:
            shown = production_layouts.layout(product)["steps"]
            self.assertEqual({i: (s.machine.name, s.count, float(s.output))
                              for i, s in production_layouts.module_steps(product).items()},
                             {i: (s["machine"], s["machines"], s["craft_ceiling_per_min"]) for i, s in shown.items()})

    def test_whole_repeats_for_900_circuits(self):
        match = self.circuits()["schematic"]
        self.assertEqual([match[k] for k in ("repeats", "installed", "surplus", "ingredient_limited", "utilization")],
                         [5, 1350, 450, 900, 1])

    def test_drift_too_small_for_a_float_is_a_mismatch(self):
        cable = RECIPES["copper-cable"]
        drift = Recipe(cable.ingredients, cable.amount, cable.seconds + F(1, 10**20))
        self.assertEqual(float(drift.seconds), float(cable.seconds))
        with patch.dict(production_layouts.RECIPES_BY_PRODUCT, {"copper-cable": drift}):
            self.assertEqual(self.circuits()["footprint_source"], "estimate")


class AgreementTests(unittest.TestCase):
    def test_layout_ceiling_matches_the_planner(self):
        checked = 0
        for product in production_layouts.PRODUCTS:
            for item, step in production_layouts.layout(product)["steps"].items():
                if item in RECIPES:
                    request = dict(machines={RECIPES[item].category: step["machine"]})
                    self.assertEqual(step["craft_ceiling_per_min"],
                                     float(production.machine_rate(request, item) * step["machines"]))
                    checked += 1
        self.assertGreaterEqual(checked, 10)

    def test_typed_in_bank_rates(self):
        for bank in layouts.LAYOUTS:
            made = {i: rates.output_per_min(RECIPES[i], STONE, n) for i, n in bank.machines.items()}
            self.assertEqual(made[bank.product], bank.rate)
        self.assertEqual(model.LINE, rates.output_per_min(RECIPES["iron-plate"], STONE, 48))

    def test_spatial_bank_matching_uses_the_same_rates(self):
        def district(steps, inputs, outputs):
            flow = lambda item, rate: dict(item=item, rate=rate, medium="belt", belts=1)
            return dict(modules=[dict(machine="stone-furnace", machines=48, built_modules=1, reserved_modules=0,
                                      steps={s: {}}) for s in steps],
                        inputs=[flow(*inputs)], outputs=[flow(*outputs)])

        full = {i: rates.output_per_min(RECIPES[i], STONE, 48) for i in ("iron-plate", "steel-plate")}
        plates, steel = full["iron-plate"], full["steel-plate"]
        for d in (district(["iron-plate"], ("iron-ore", plates), ("iron-plate", plates)),
                  district(["iron-plate", "steel-plate"], ("iron-ore", plates), ("steel-plate", steel))):
            rows = {i: dict(operating=r) for i, r in full.items()}
            self.assertIn("catalog", spatial.footprint(d, rows))
            rows["iron-plate"]["operating"] += 1
            self.assertNotIn("catalog", spatial.footprint(d, rows))

    def test_research_coal_ratio(self):
        # A pack needs 2 iron and 1 copper plate. A 90 kW furnace burns 4 MJ coal.
        seconds = sum(RECIPES[f"{ore}-plate"].seconds * n for ore, n in (("iron", 2), ("copper", 1)))
        self.assertEqual(1 / (seconds * F(90, 4000)), F(125, 27))
        self.assertEqual(sum(model.RATIO.values()), 3)


if __name__ == "__main__":
    unittest.main()

"""Integration with the merged Production Planner, including its fraction-string CLI format."""
import contextlib
import io
import json
import math
import unittest
from fractions import Fraction
from pathlib import Path

from experimental.gfoe.production import plan

from .__main__ import main
from .adapter import adapt
from .audit import audit
from .contract import load
from .planner import plan_districts

HERE = Path(__file__).parents[1] / "gfoe"


def request():
    return json.loads((HERE / "production_request.json").read_bytes())


class AdapterTests(unittest.TestCase):
    def run_plan(self, data):
        production = plan(data)
        raw = adapt(production)
        self.assertEqual(raw, adapt(json.loads(json.dumps(production, default=str))))
        checked = load(raw)
        result = plan_districts(raw)
        audit(checked, result)
        json.dumps(result, allow_nan=False)
        self.assertEqual(production["feasible"], result["complete"])
        return production, checked, result

    def test_exact_accounting_and_cli(self):
        production, raw, result = self.run_plan(request())
        self.assertEqual(raw["targets"], {k: row["requested"] for k, row in production["targets"].items()})
        self.assertEqual(result["shortages"], {k: "32" for k in raw["targets"]})
        self.assertEqual(result["unmet"], {"iron-ore": 170, "copper-ore": 80})
        self.assertEqual(result["policy"]["growth"], 0.25)
        self.assertEqual(result["reused"]["electronic-circuit"]["output"], "20")
        for step in raw["steps"]:
            item = step["id"]
            row = production["required"]["products"][item]
            old = raw["reused"].get(item, {"output": "0", "inputs": {}})
            self.assertEqual(step["machines"], row["operating"] / row["per_machine"])
            self.assertEqual(math.ceil(step["machines"]), row["required_machines"])
            self.assertEqual(step["outputs"][item] + Fraction(old["output"]), row["required"])
            for material, rate in row["inputs"].items():
                self.assertEqual(step["inputs"][material] + Fraction(old["inputs"].get(material, 0)), rate)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main([str(HERE / "production_plan.json"), "--json"])
        self.assertEqual(json.loads(output.getvalue()), result)
        result["shortages"] = {}
        with self.assertRaisesRegex(ValueError, "deficits"):
            audit(raw, result)

    def test_cap_only_and_fractional_target(self):
        data = dict(request(), targets={"iron-plate": "151/4"}, machine_caps={"iron-plate": 1})
        _, raw, result = self.run_plan(data)
        self.assertEqual(raw["steps"][0]["machines"], Fraction(151, 150))
        self.assertEqual(result["unmet"], {})
        self.assertEqual(result["shortages"], {"iron-plate": "1/4"})
        self.assertFalse(result["complete"])

    def test_idle_inputs_count_even_without_new_steps(self):
        data = dict(request(), targets={"iron-plate": "5/3"}, installed={"iron-plate": 2},
                    committed={}, raw_limits={"iron-ore": 1})
        _, raw, result = self.run_plan(data)
        self.assertFalse(raw["steps"])
        self.assertEqual(result["unmet"], {"iron-ore": 0.666667})
        self.assertEqual(result["shortages"], {"iron-plate": "2/3"})
        self.assertEqual(result["reused"]["iron-plate"]["inputs"], {"iron-ore": "5/3"})
        self.assertTrue(any(link["to"] == "existing" for link in result["links"]))

    def test_local_rounding_cannot_break_machine_cap(self):
        data = dict(request(), targets={"assembling-machine-2": 617, "copper-cable": 28,
                                        "steel-plate": 575, "iron-plate": 204},
                    raw_limits={"iron-ore": 100000, "copper-ore": 100000},
                    installed={}, committed={}, machine_caps={})
        cap = plan(data)["required"]["products"]["copper-cable"]["required_machines"]
        data["machine_caps"]["copper-cable"] = cap
        _, _, result = self.run_plan(data)
        self.assertTrue(result["complete"])
        self.assertEqual(sum(m["steps"]["copper-cable"]["machines"] for d in result["districts"]
                             for m in d["modules"] if "copper-cable" in m["steps"]), cap)

    def test_tiny_rates_and_just_over_one_machine(self):
        for rate, count in [("1/10000000", 1), ("37.5000001", 2)]:
            _, _, result = self.run_plan(dict(request(), targets={"iron-plate": rate}))
            self.assertEqual(result["machines"]["construct"], count)
            self.assertTrue(result["complete"])

    def test_mall_reserves_based_on_output_before_rounding(self):
        data = dict(request(), targets={"transport-belt": "1/1000"}, headroom=1000)
        _, _, result = self.run_plan(data)
        mall = next(d for d in result["districts"] if d["kind"] == "mall")
        row = next(m for m in mall["modules"] if "transport-belt" in m["steps"])
        self.assertEqual(row["reserved_modules"], 0)

"""test_integration.py's checks on hand-written fixtures and a scripted adapter.

GFOE's own code runs for real. The railway and smelter releases do not: see
synthetic_adapter.py for what that leaves unchecked.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from . import synthetic
from .extract import MAPS
from .integrate import integrate, load_inputs, service_review
from .model import Request, World, locks

ADAPTER = Path(__file__).parent / "synthetic_adapter.py"
CLIFF_RAILS = {"user": {"coal": "rail-coal"},
               "imported": {"iron-near": "rail-iron", "coal": "rail-coal"}}


class SyntheticPhysicalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root, cls.data = synthetic.build(Path(folder.name))
        cls.reviews = {name: cls.run_review(name, Request()) for name in ("user", "imported")}

    @classmethod
    def run_review(cls, name, request, envelopes=(), **options):
        config = {"cliff_rails": CLIFF_RAILS[name], "envelopes": list(envelopes)}
        config.update(options.pop("config", {}))
        adapter = [sys.executable, "-B", str(ADAPTER), json.dumps(config)]
        return integrate(name, request, cls.root, fixtures=cls.data, adapter=adapter, **options)

    def world(self, name):
        return World(name, fixtures=self.data)

    def test_both_maps(self):
        for name, review in self.reviews.items():
            with self.subTest(map=name):
                validation = review["validation"]
                self.assertTrue(validation["physically_placeable"])
                self.assertTrue(validation["directed_geometry"])
                self.assertEqual(validation["selected_circuits_clear"], name == "user")
                self.assertFalse(validation["network_clear"])
                self.assertFalse(validation["operationally_validated"])
                self.assertFalse(validation["ready_for_player_approval"])
                self.assertFalse(validation["deployment_authorized"])
                self.assertIsNone(review["capacity"]["verified_delivery_spm"])
                self.assertEqual(review["capacity"]["smelting_ceiling_spm"], 900)
                self.assertEqual(review["model"]["spm"], 720)
                self.assertEqual(review["construction"]["new_smelter_entities"], 3 * 348)
                self.assertEqual(review["construction"]["occupied_tiles"], 3 * 348)
                self.assertEqual(review["model"]["machines"], {"gear":8, "pack":80})
                self.assertEqual(review["power"]["inserter_idle_kw"], 115.2)
                self.assertEqual(review["power"]["lamps_if_lit_kw"], 60)
                self.assertEqual(review["reuse"]["existing_rails"], 0)
                self.assertEqual(review["construction"]["removal_penalty"], 0)
                prep = review["construction"]["smelter_preparation"]
                self.assertTrue(prep["tree_cells"])
                self.assertTrue(prep["rocks"])
                rail = review["railway"]
                self.assertEqual(len(rail["components"]), 2 if name == "user" else 3)
                self.assertTrue(all(s["directed_round_trip"] for s in rail["selected_services"].values()))
                self.assertEqual(len(rail["audit"]["blocked_rails"]), len(CLIFF_RAILS[name]))
                world = self.world(name)
                for row in review["districts"]:
                    self.assertTrue(world.clear(row["box"]))
                    for module in row["modules"]:
                        self.assertEqual({p["kind"] for p in module["ports"]}, {"in","out","coal"})
                        for port in module["ports"]:
                            self.assertTrue(world.clear(port["access_tile"]))

    def test_identity_guards(self):
        with self.assertRaisesRegex(ValueError, "different replay"):
            locks(self.world("imported"), self.reviews["user"]["model"])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / MAPS["imported"]
            path.write_bytes((self.root / MAPS["user"]).read_bytes())
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                load_inputs(Path(folder), self.world("imported"))

    def test_station_and_component_guards(self):
        _, evidence, data = load_inputs(self.root, self.world("imported"))
        rail = self.reviews["imported"]["railway"]["audit"]
        plan = data["plan"]
        port = plan["stationPorts"][0]
        service_review(plan, data["preview"], evidence, rail)  # accepted before tampering
        port["facing"] = (port["facing"] + 4) % 16
        with self.assertRaisesRegex(ValueError, "orientation"):
            service_review(plan, data["preview"], evidence, rail)
        port["facing"] = (port["facing"] - 4) % 16
        plan["components"][0]["services"].pop()
        with self.assertRaisesRegex(ValueError, "membership"):
            service_review(plan, data["preview"], evidence, rail)

    def test_feedback_and_partial(self):
        request = Request(900)
        # One tile of pretend railway inside the best ranked iron bank.
        envelope = [-50, -80, -49, -79]
        result = self.run_review("user", request, [envelope])
        attempts = result["search"]["attempts"]
        self.assertGreater(len(attempts), 1)
        self.assertEqual(attempts[0]["conflicts"][0][1], "railway envelope")
        self.assertTrue(all(a["conflicts"] for a in attempts[:-1]))
        self.assertFalse(attempts[-1]["conflicts"])
        self.assertGreater(result["search"]["cache_hits"], 0)
        self.assertEqual(result["model"]["spm"], 900)
        limited = self.run_review("user", request, [envelope], budget=1)
        self.assertEqual(limited["search"]["termination"], "budget exhausted")
        self.assertFalse(limited["validation"]["physically_placeable"])
        self.assertEqual(limited["model"]["spm"], 900)
        self.assertEqual(limited["partial_export"]["owners"], ["copper-ore/0"])
        self.assertFalse(limited["validation"]["deployment_authorized"])

    def test_incremental_ownership(self):
        prior = self.reviews["imported"]["model"]
        result = self.run_review("imported", Request(900, area=(0,0,1,1)), prior=prior)
        self.assertEqual(result["model"]["banks"], prior["banks"])
        self.assertEqual(result["construction"]["new_smelter_entities"], 0)
        self.assertIsNone(result["partial_export"])
        self.assertEqual(result["model"]["reused_modules"], {"iron-ore":2, "copper-ore":1})

    def test_cliff_opt_in(self):
        result = self.run_review("imported", Request(), cliffs=True)
        self.assertTrue(result["validation"]["network_clear"])
        self.assertTrue(result["validation"]["selected_circuits_clear"])
        self.assertTrue(result["policy"]["cliff_explosives"])
        self.assertEqual(len(result["railway"]["audit"]["clearance"]["cliffs"]), 2)
        self.assertEqual(result["model"]["banks"], self.reviews["imported"]["model"]["banks"])
        self.assertIsNone(result["railway"]["measured_capacity_per_min"])


if __name__ == "__main__":
    unittest.main()

"""Physical checks use the original local captures and pinned offline releases."""
import json
import tempfile
import unittest
from pathlib import Path

from .extract import MAPS
from .integrate import ROOT, integrate, load_inputs, service_review
from .model import Request, World, locks
from .transfer import Limits


class PhysicalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reviews = {name: integrate(name, Request()) for name in ("user", "imported")}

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
                self.assertEqual(review["construction"]["new_smelter_entities"], 1044)
                self.assertEqual(review["construction"]["occupied_tiles"], 1485)
                self.assertEqual(review["model"]["machines"], {"gear":8, "pack":80})
                self.assertEqual(review["power"]["inserter_idle_kw"], 115.2)
                self.assertEqual(review["power"]["lamps_if_lit_kw"], 60)
                self.assertEqual(review["reuse"]["existing_rails"], 0)
                self.assertEqual(review["construction"]["removal_penalty"], 0)
                prep = review["construction"]["smelter_preparation"]
                self.assertTrue(prep["tree_cells"])
                self.assertEqual(bool(prep["rocks"]), name == "imported")
                rail = review["railway"]
                self.assertEqual(len(rail["components"]), 2 if name == "user" else 3)
                self.assertTrue(all(s["directed_round_trip"] for s in rail["selected_services"].values()))
                self.assertEqual(len(rail["audit"]["blocked_rails"]), 12 if name == "user" else 8)
                world = World(name)
                for row in review["districts"]:
                    self.assertTrue(world.clear(row["box"]))
                    for module in row["modules"]:
                        self.assertEqual({p["kind"] for p in module["ports"]}, {"in","out","coal"})
                        for port in module["ports"]:
                            self.assertTrue(world.clear(port["access_tile"]))

    def test_identity_guards(self):
        with self.assertRaisesRegex(ValueError, "different replay"):
            locks(World("imported"), self.reviews["user"]["model"])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / MAPS["imported"]
            path.write_bytes((ROOT / MAPS["user"]).read_bytes())
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                load_inputs(Path(folder), World("imported"))

    def test_station_and_component_guards(self):
        _, evidence, data = load_inputs(ROOT, World("imported"))
        rail = self.reviews["imported"]["railway"]["audit"]
        plan = data["plan"]
        port = plan["stationPorts"][0]
        port["facing"] = (port["facing"] + 4) % 16
        with self.assertRaisesRegex(ValueError, "orientation"):
            service_review(plan, data["preview"], evidence, rail)
        port["facing"] = (port["facing"] - 4) % 16
        plan["components"][0]["services"].pop()
        with self.assertRaisesRegex(ValueError, "membership"):
            service_review(plan, data["preview"], evidence, rail)

    def test_feedback_and_partial(self):
        request = Request(900, area=(0,50,90,138))
        result = integrate("user", request)
        attempts = result["search"]["attempts"]
        self.assertEqual(len(attempts), 5)
        self.assertEqual(attempts[0]["conflicts"][0][1], "railway envelope")
        self.assertTrue(all(a["conflicts"] for a in attempts[:-1]))
        self.assertFalse(attempts[-1]["conflicts"])
        self.assertGreater(result["search"]["cache_hits"], 0)
        self.assertEqual(result["model"]["spm"], 900)
        limited = integrate("user", request, budget=1)
        self.assertEqual(limited["search"]["termination"], "budget exhausted")
        self.assertFalse(limited["validation"]["physically_placeable"])
        self.assertEqual(limited["model"]["spm"], 900)
        self.assertEqual(limited["partial_export"]["owners"], ["copper-ore/0"])
        self.assertFalse(limited["validation"]["deployment_authorized"])

    def test_incremental_ownership(self):
        prior = self.reviews["imported"]["model"]
        result = integrate("imported", Request(900, area=(0,0,1,1)), prior=prior)
        self.assertEqual(result["model"]["banks"], prior["banks"])
        self.assertEqual(result["construction"]["new_smelter_entities"], 0)
        self.assertIsNone(result["partial_export"])
        self.assertEqual(result["model"]["reused_modules"], {"iron-ore":2, "copper-ore":1})

    def test_enclosed_station_moves_smelters(self):
        for mixed in (False, True):
            with self.subTest(mixed=mixed):
                result = integrate("imported", Request(900), transfer=Limits(underground=mixed))
                t = result["transfer"]
                self.assertEqual((len(t["routes"]), t["failures"], t["termination"]),
                                 (3, {}, "connected"))
                self.assertEqual(t["conditional_spm"], 900)
                self.assertLess(t["limits"]["expanded"], t["limits"]["states"])
                # The smelter-only plan is unchanged and the plates remain unsolved.
                self.assertEqual(result["model"]["banks"], self.reviews["imported"]["model"]["banks"])
                self.assertEqual(t["plate_outlets_apart"], [
                    ("iron-ore/0", "iron-ore/1"), ("iron-ore/0", "copper-ore/0"),
                    ("iron-ore/1", "copper-ore/0")])
                self.assertIsNone(t["verified_delivery_spm"])
                self.assertEqual(len(t["blocked_services"]), 2)
        limited = integrate("imported", Request(900), transfer=Limits(states=1000))["transfer"]
        self.assertEqual(limited["termination"], "budget exhausted")
        self.assertNotIn("proven", " ".join(limited["failures"].values()))

    def test_cliff_opt_in(self):
        result = integrate("imported", Request(), cliffs=True)
        self.assertTrue(result["validation"]["network_clear"])
        self.assertEqual(len(result["railway"]["audit"]["clearance"]["cliffs"]), 8)
        self.assertEqual(result["model"]["banks"], self.reviews["imported"]["model"]["banks"])
        self.assertIsNone(result["railway"]["measured_capacity_per_min"])


if __name__ == "__main__":
    unittest.main()

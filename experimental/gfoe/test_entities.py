"""Check local geometry independently in both world orientations."""
from collections import Counter
import unittest
from unittest.mock import patch

from .api import integrated_plan
from .engineering.cases import fixture
from .entities import blueprint


def plan(targets, growth=0, **options):
    data = fixture(targets, [], 512, **options)
    req = data["production_request"]
    req["machines"]["smelting"] = "stone-furnace"
    req["headroom"] = growth
    req["raw_limits"] = {"iron-ore": 6000, "copper-ore": 6000}
    return integrated_plan(data)


class EntityTests(unittest.TestCase):
    def geometry(self, result):
        sites = {p["id"]: p for p in result["placements"]}
        for district in result["districts"]["districts"]:
            site = sites[district["id"]]
            layout = site["layout"]
            w, h = site["width"], site["height"]
            occupied = set()
            machines = Counter()
            for r in layout["reserves"]:
                for x in range(r["x"], r["x"] + r["width"]):
                    for y in range(r["y"], r["y"] + r["height"]):
                        occupied.add((x, y))
            for e in layout["entities"]:
                name = e["name"]
                size = 3 if name.startswith("assembling") else 2 if name.endswith("furnace") else 1
                if size > 1:
                    machines[name] += 1
                a, b = (2, 1) if name == "splitter" else (size, size)
                if e["direction"] in (4, 12):
                    a, b = b, a
                left, top = e["x"] - a/2, e["y"] - b/2
                self.assertEqual((left, top), (int(left), int(top)))
                for x in range(int(left), int(left)+a):
                    for y in range(int(top), int(top)+b):
                        self.assertFalse((x, y) in occupied, (x, y, e))
                        occupied.add((x, y))
            for x, y in occupied:
                u, v = (w-1-y, x) if site["orientation"] else (x, y)
                self.assertTrue(4 <= u < w-4 and 4 <= v < h-4, (site["id"], u, v, w, h))
            expected = Counter()
            for m in district["modules"]:
                expected[m["machine"]] += m["machines"]
            self.assertEqual(machines, expected)
        return sites

    def test_schematic_rows_and_reserves(self):
        for targets in [{"electronic-circuit": 600}, {"automation-science-pack": 60, "logistic-science-pack": 60},
                        {"inserter": 60, "transport-belt": 60, "assembling-machine-1": 30}]:
            sites = self.geometry(plan(targets, .5))
            self.assertTrue(any(p["layout"]["reserves"] for p in sites.values()))
            if "inserter" in targets:
                self.assertIn("steel-chest", {e["name"] for e in sites["mall-1"]["layout"]["entities"]})
            if "electronic-circuit" in targets:
                points = {(e["x"], e["y"]): e for e in sites["manufacturing-1"]["layout"]["entities"]}
                self.assertTrue(any(e.get("recipe") == "copper-cable"
                                    and points.get((x, y+2), {}).get("name") == "inserter"
                                    and points.get((x, y+4), {}).get("recipe") == "electronic-circuit"
                                    for (x, y), e in points.items()))

    def test_fallback_motion_and_access(self):
        with patch("experimental.gfoe.entities.blueprint", return_value=None):
            for item, rate in [("iron-plate", 900), ("steel-plate", 180)]:
                layouts = []
                for angle in (0, 90):
                    fixed = {"processing-1": dict(x=angle-100, y=-70, orientation=angle)}
                    site = self.geometry(plan({item: rate}, fixed=fixed))["processing-1"]
                    self.assertEqual(site["layout"]["status"], "schematic")
                    layouts.append(site["layout"])
                self.assertEqual(*layouts)

    def test_local_banks(self):
        if not blueprint(0) or not blueprint(4):
            self.skipTest("Pinned local catalog absent")
        for item, rate, count, status in [("copper-plate", 900, 348, "validated"),
                                          ("iron-plate", 1800, 696, "blueprint-backed"),
                                          ("steel-plate", 180, 557, "blueprint-backed")]:
            site = self.geometry(plan({item: rate}))["processing-1"]
            self.assertEqual(site["layout"]["status"], status)
            self.assertEqual(len(site["layout"]["entities"]), count)
            if status == "validated":
                for port, product, direction in zip(site["layout"]["ports"], ["copper-ore", item], [4, 12], strict=True):
                    self.assertEqual(port["items"], [product])
                    self.assertEqual(port["normal"], [-1, 0])
                    x, y = port["position"]
                    self.assertIn(dict(name="transport-belt", x=x + .5, y=y, direction=direction),
                                  site["layout"]["entities"])

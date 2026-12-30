"""Tile occupancy and connections for the isolated preview catalog."""
from collections import Counter
import json
import unittest

from .api import dispatch
from .production_layouts import CIRCUIT, MALL, PRODUCTS, layout
from .recipes import RECIPES


class LayoutTests(unittest.TestCase):
    def test_inspector_references_are_separate_from_solver_catalog(self):
        status, refs = dispatch("GET", "/api/layout-references", b"")
        self.assertEqual(status, 200)
        self.assertEqual(refs, {item: layout(item) for item in PRODUCTS})
        json.dumps(refs, allow_nan=False)
        _, catalog = dispatch("GET", "/api/catalog", b"")
        self.assertEqual(refs.keys() - catalog["products"].keys(), {"advanced-circuit", "processing-unit"})

    def test_metadata(self):
        self.assertNotIn("processing-unit", RECIPES)
        self.assertNotIn("advanced-circuit", RECIPES)
        ceilings = {"iron-gear-wheel": 540, "copper-cable": 1080, CIRCUIT: 270,
                    "advanced-circuit": 45, "processing-unit": 4.5, "steel-plate": 45,
                    "automation-science-pack": 54, "logistic-science-pack": 45,
                    "transport-belt": 360, "inserter": 180, "assembling-machine-1": 180,
                    "assembling-machine-2": 180}
        self.assertCountEqual(PRODUCTS, ceilings)
        for item, ceiling in ceilings.items():
            p = layout(item)
            self.assertEqual(p["status"], "schematic")
            steps = p["steps"]
            self.assertEqual(steps[item]["craft_ceiling_per_min"], ceiling)
            self.assertEqual(Counter(e["recipe"] for e in p["entities"] if "recipe" in e),
                             {k: v["machines"] for k, v in steps.items()})
            incoming = {i for port in p["ports"] if port["kind"] == "in" for i in port["items"]}
            required = {i for s in steps.values() for i in s["ingredients"]} - steps.keys()
            self.assertEqual(incoming, required | ({"coal"} if item == "steel-plate" else set()))
            outputs = [port["items"] for port in p["ports"] if port["kind"] == "out"]
            self.assertEqual(outputs, [] if item in MALL else [[item]])
            self.assertEqual(sum(e["name"] == "steel-chest" for e in p["entities"]),
                             2 if item in MALL else 0)
        self.assertEqual(layout(CIRCUIT)["steps"]["copper-cable"]["craft_ceiling_per_min"], 540)

    def test_turn(self):
        for item in PRODUCTS:
            a, b = layout(item), layout(item, 90)
            h = a["height"]
            self.assertEqual((b["width"], b["height"]), (h, a["width"]))
            self.assertEqual(a["steps"], b["steps"])
            self.assertEqual(b["repeat_offset"], [0, a["width"] + 2])
            for e, f in zip(a["entities"], b["entities"], strict=True):
                self.assertEqual(f, dict(e, x=h-e["y"], y=e["x"], direction=(e["direction"]+4) % 16))
            for p, q in zip(a["ports"], b["ports"], strict=True):
                x, y = p["position"]
                u, v = p["normal"]
                self.assertEqual(q, dict(p, position=[h-y, x], normal=[-v, u]))
        with self.assertRaises(ValueError):
            layout(CIRCUIT, 180)
        with self.assertRaises(ValueError):
            layout("unknown")

    def test_geometry(self):
        for item in PRODUCTS:
            for angle in (0, 90):
                with self.subTest(item=item, angle=angle):
                    self.check_geometry(layout(item, angle))

    def check_geometry(self, p):
        w, h = p["width"], p["height"]
        occupied = {}
        directions = {0: (0, -1), 4: (1, 0), 8: (0, 1), 12: (-1, 0)}
        for e in p["entities"]:
            size = 2 if e["name"] == "steel-furnace" else 3 if "recipe" in e else 1
            for i in range(size):
                for j in range(size):
                    x, y = e["x"] + i - (size-1)/2, e["y"] + j - (size-1)/2
                    self.assertTrue(0 < x < w and 0 < y < h and x % 1 == y % 1 == .5)
                    self.assertNotIn((x, y), occupied)
                    occupied[x, y] = e
        lanes = {}
        for port in p["ports"]:
            x, y = port["position"]
            dx, dy = port["normal"]
            self.assertIn((dx, dy), directions.values())
            self.assertIn((x*dx + y*dy), (0, w if dx else h))
            edge = occupied[x-dx/2, y-dy/2]
            if port["medium"] == "pipe":
                self.assertEqual(edge["name"], "pipe")
                self.assertEqual(occupied[x-1.5*dx, y-1.5*dy]["name"], "pipe")
                self.assertEqual(occupied[x-2.5*dx, y-2.5*dy]["recipe"], "processing-unit")
            else:
                self.assertEqual(edge["name"], "transport-belt")
                sign = 1 if port["kind"] == "out" else -1
                self.assertEqual(directions[edge["direction"]], (sign*dx, sign*dy))
                for i in range(w if dx else h):
                    point = x-(i+.5)*dx, y-(i+.5)*dy
                    self.assertNotIn(point, lanes)
                    lanes[point] = port
                    belt = occupied[point]
                    self.assertEqual(belt["name"], "transport-belt")
                    self.assertEqual(belt["direction"], edge["direction"])
        self.assertEqual(set(lanes), {k for k, e in occupied.items() if e["name"] == "transport-belt"})
        for e in p["entities"]:
            if not e["name"].endswith("inserter"):
                continue
            dx, dy = directions[e["direction"]]
            reach = 2 if e["name"].startswith("long") else 1
            src, dst = [occupied[e["x"] + k*dx, e["y"] + k*dy] for k in (reach, -reach)]
            if "recipe" in src:
                if "recipe" in dst:
                    self.assertIn(src["recipe"], p["steps"][dst["recipe"]]["ingredients"])
                else:
                    if p["product"] in MALL:
                        self.assertEqual(dst["name"], "steel-chest")
                    else:
                        lane = lanes[dst["x"], dst["y"]]
                        self.assertEqual((lane["kind"], lane["items"]), ("out", [src["recipe"]]))
            else:
                self.assertEqual(src["name"], "transport-belt")
                self.assertIn("recipe", dst)
                lane = lanes[src["x"], src["y"]]
                self.assertEqual(lane["kind"], "in")
                self.assertTrue(set(lane["items"]) & p["steps"][dst["recipe"]]["ingredients"].keys())

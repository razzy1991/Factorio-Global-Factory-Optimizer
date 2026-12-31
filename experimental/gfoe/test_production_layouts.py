"""Tile occupancy and connections for the isolated preview catalog."""
from collections import Counter
import json
import unittest

from .api import dispatch
from .production_layouts import CIRCUIT, MALL, PRODUCTS, chains, layout, repeated, tile
from .recipes import BUILT_IN, RECIPES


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


class ChainTests(unittest.TestCase):
    """Repeated modules hand each lane on across the gap. Physical belts, one port per chain."""

    def lane(self, entities, port, length):
        """Walk from the port through every module. Return the belts passed."""
        belts = {(e["x"], e["y"]): e for e in entities if e["name"] == "transport-belt"}
        self.assertEqual(len(belts), sum(e["name"] == "transport-belt" for e in entities))
        (x, y), (dx, dy) = port["position"], port["normal"]
        flow = {(0, -1): 0, (1, 0): 4, (0, 1): 8, (-1, 0): 12}[(dx, dy) if port["kind"] == "out" else (-dx, -dy)]
        run = [belts[x - (i + .5) * dx, y - (i + .5) * dy] for i in range(length)]
        self.assertEqual({e["direction"] for e in run}, {flow})
        self.assertNotIn((x + dx / 2, y + dy / 2), belts)
        return run

    def test_circuit_chain_in_both_orientations(self):
        for angle in (0, 90):
            with self.subTest(angle=angle):
                bridges, ports, separate = chains(layout(CIRCUIT, angle), 5)
                self.assertEqual((len(bridges), separate), (24, []))
                self.assertTrue(all(e["name"] == "transport-belt" and e["bridge"] for e in bridges))
                self.assertEqual([(p["kind"], p["items"], p["modules"]) for p in ports],
                                 [("in", ["copper-plate"], [4, 3, 2, 1, 0]), ("in", ["iron-plate"], [4, 3, 2, 1, 0]),
                                  ("out", [CIRCUIT], [4, 3, 2, 1, 0])])

    def test_repeated_modules_keep_their_entities_and_gain_continuous_lanes(self):
        plain = layout(CIRCUIT)
        result = repeated(dict(product=CIRCUIT, repeats=5, reserved=0), 4, BUILT_IN)
        self.assertEqual(len(result["entities"]), 5 * len(plain["entities"]) + 24)
        self.assertEqual([p["position"] for p in result["ports"]], [[87, 4.5], [87, 14.5], [4, 15.5]])
        for port in result["ports"]:
            self.assertEqual(sum("bridge" in e for e in self.lane(result["entities"], port, 83)), 8)

    def test_one_module_and_reserved_bays_gain_no_bridge(self):
        one = repeated(dict(product=CIRCUIT, repeats=1, reserved=2), 4, BUILT_IN)
        self.assertFalse(any("bridge" in e for e in one["entities"]))
        self.assertEqual([p["modules"] for p in one["ports"]], [[0]] * 3)
        two = repeated(dict(product=CIRCUIT, repeats=2, reserved=1), 4, BUILT_IN)
        self.assertEqual(sorted({e["x"] for e in two["entities"] if "bridge" in e}), [19.5, 20.5])
        self.assertEqual(two["reserves"][0]["x"], 38)

    def test_every_belt_product_chains_without_overlap(self):
        for item in set(PRODUCTS) - {"processing-unit"}:
            for angle in (0, 90):
                with self.subTest(item=item, angle=angle):
                    spec = layout(item, angle)
                    bridges, ports, separate = chains(spec, 3)
                    self.assertEqual(separate, [])
                    self.assertEqual(len(ports), len(spec["ports"]))
                    self.assertEqual(len(bridges), len(ports) * 4)
                    self.assertEqual(len({(e["x"], e["y"]) for e in bridges}), len(bridges))

    def test_mismatched_lanes_keep_separate_ports_and_say_why(self):
        def broken(change, angle=0):
            spec = layout(CIRCUIT, angle)
            change(spec)
            bridges, ports, separate = chains(spec, 3)
            self.assertEqual(len(ports), 3 + 1 + 1)
            self.assertEqual([p["modules"] for p in ports if p["items"] == ["copper-plate"]], [[0], [1], [2]])
            self.assertEqual([r["items"] for r in separate], [["copper-plate"]])
            self.assertEqual(len(bridges), 8)
            return separate[0]["reason"]

        copper = lambda spec: [e for e in spec["entities"] if e["name"] == "transport-belt" and e["y"] == .5]
        self.assertRegex(broken(lambda s: copper(s)[0].update(direction=4)), "straight")
        self.assertRegex(broken(lambda s: s["entities"].remove(copper(s)[7])), "straight")
        self.assertRegex(broken(lambda s: s["entities"].append(tile("medium-electric-pole", 15, 0))), "blocked")
        self.assertRegex(broken(lambda s: s["entities"].append(tile("medium-electric-pole", -1, 0))), "blocked")
        self.assertRegex(broken(lambda s: s["ports"][0].update(normal=[0, -1])), "along")

    def test_a_row_with_two_ports_is_not_joined(self):
        spec = layout(CIRCUIT)
        spec["ports"].append(dict(kind="out", items=["iron-plate"], position=[0, .5], normal=[-1, 0], medium="belt"))
        _, ports, separate = chains(spec, 2)
        self.assertEqual([r["items"] for r in separate], [["copper-plate"], ["iron-plate"]])
        self.assertRegex(separate[0]["reason"], "different items")

    def test_lanes_across_the_repeat_and_pipes_stay_separate(self):
        bridges, ports, separate = chains(layout("processing-unit"), 2)
        self.assertEqual((bridges, len(ports), len(separate)), ([], 6, 3))

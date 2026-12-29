"""Small, generated replays and Python adapter boundary checks."""
import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from .audit import audit
from .extract import LAYERS, MAPS, extract, occupancy, terrain_layers
from .integrate import Feedback, export_banks, preparation, service_review
from .model import ORES, Bank, Request, World, ceildiv, layouts, locks, overlaps
from .solve import METHODS, solve

IRON, COPPER = ORES


def replay(directory, name, plots, obstacles=None, hubs=((0, 0), (0, 0))):
    radius = 64
    rows = [0] * (2 * radius)
    for x, y, right, bottom in plots:
        for j in range(y, bottom):
            rows[j + radius] |= ((1 << (right - x)) - 1) << (x + radius)
    supply = {}
    for ore, hub in zip(ORES, hubs):
        supply[ore] = {"outputs": [hub] * 4, "patches": [
            {"id": "near", "haul": 3, "stock": 120000},
            {"id": "far", "haul": 9, "stock": 60000}]}
    base = dict(format="gfoe-replay-1", dataset=name, surface="nauvis",
                supply=supply, reference=(0, 0), proposal={"warnings": []},
                window={"radius": radius, "free_hex": [hex(row) for row in rows]})
    layers = dict(dataset=name, free_hex=base["window"]["free_hex"],
                  obstacles=obstacles or {"tree_cells": [], "rocks": [], "cliffs": []})
    for suffix, data in ((".json", base), (".terrain.json", layers)):
        (directory / (name + suffix)).write_text(json.dumps(data))
    return World(name, directory=directory)


class SyntheticTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)
        self.world = replay(self.directory, "user", [(-64, -64, 64, 64)])

    def test_terrain_reconciliation(self):
        # One generated chunk with protected water and a built structure.
        capture = {key: [] for key in LAYERS}
        capture.update(bounds={"left_top": dict(x=0, y=0), "right_bottom": dict(x=32, y=32)},
                       generated_chunks=[dict(x=0, y=0)], cell_size=1,
                       water_runs=[dict(x=0, y=0, n=3)], resources=[], enemy_spawners=[],
                       tree_cells=[dict(x=3, y=0)], rocks=[dict(box=[4, 0, 5, 1])],
                       cliffs=[dict(box=[5, 0, 6, 1])], structures=[dict(box=[8, 0, 9, 1])])
        preview, plan = {"sites": []}, {"entities": []}
        original = occupancy(capture, preview, plan)
        layers = terrain_layers(capture, preview, plan)
        for before, after in zip(original["free_hex"], layers["free_hex"]):
            self.assertEqual(int(before, 16) & int(after, 16), int(before, 16))
        # In the first ten tiles, only the natural obstacles at x=3..5 reopen.
        self.assertEqual(int(original["free_hex"][256], 16) >> 256 & 1023, 0b0001000000)
        self.assertEqual(int(layers["free_hex"][256], 16) >> 256 & 1023, 0b0001111000)

        for name, plots in (("user", [(-8, -8, 8, 8)]), ("imported", [(-64, -64, 64, 64)])):
            obstacles = {"cliffs": [[-1, 0, 2, 2]], "tree_cells": [], "rocks": []}
            world = replay(self.directory, name, plots, obstacles)
            tech = World(name, True, directory=self.directory)
            self.assertFalse(world.clear((-1, 0, 2, 2)))
            self.assertTrue(tech.clear((-1, 0, 2, 2)))
            self.assertFalse(tech.clear((-65, 0, 0, 1)))
            for y, (before, after) in enumerate(zip(world.rows, tech.rows), -64):
                expected = 7 << 63 if y in (0, 1) else 0
                self.assertEqual(after ^ before, expected)
                self.assertEqual(before & after, before)
            if name == "user":
                self.assertFalse(tech.clear((8, 0, 9, 1)))

    def test_cliff_opt_in(self):
        plots = [(-32, -32, -21, 23), (16, -32, 27, 23)]
        obstacles = {"cliffs": [[16, 0, 17, 1]], "rocks": [], "tree_cells": []}
        world = replay(self.directory, "imported", plots, obstacles)
        tech = World("imported", True, directory=self.directory)
        req = Request(450)
        self.assertEqual(solve(world, req)["spm"], 0)
        plan = solve(tech, req)
        self.assertEqual(plan["spm"], 450)
        self.assertEqual(plan["clearance_review"]["cliffs"], obstacles["cliffs"])
        with self.assertRaisesRegex(ValueError, "protected"):
            locks(world, plan)

    def test_removal_has_no_cost(self):
        plots = [(-64, -64, 64, 64)]
        obstacles = {"tree_cells": [[-8, 1, -7, 2]], "rocks": [[-8, -55, -7, -54]], "cliffs": []}
        world = replay(self.directory, "imported", plots, obstacles)
        req = Request(720)
        plan = solve(world, req)
        self.assertEqual(plan["clearance_review"], obstacles)
        clean = solve(self.world, req)
        for key in ("banks", "build_units", "secondary_cost"):
            self.assertEqual(plan[key], clean[key])

    def test_balance(self):
        plan = solve(self.world, Request(720, feed=1000))
        self.assertEqual(plan["machines"], {"gear": 8, "pack": 80})
        self.assertEqual(plan["per_min"]["ore_by_patch"][IRON], {"near": 1000, "far": 440})
        self.assertEqual(solve(self.world, Request(900, minutes=600))["spm"], 150)
        self.assertEqual(solve(self.world, Request(900, coal=27))["spm"], 125)
        self.assertEqual(solve(self.world, Request(0))["build_units"], 0)

    def test_budget_boundary(self):
        req = Request(900, budget=1153)
        affordable = []
        for low in (1, 451):
            options = []
            for ore, ratio in zip(ORES, (2, 1)):
                options.append([(b.box, 348*b.built + sum(self.world.distances(ore, b)))
                                for b, in layouts(self.world, req, locks(self.world), ore, low*ratio)])
            minimum = min(a+b for x,a in options[0] for y,b in options[1] if not overlaps(x,y))
            affordable.extend(q for q in range(low, low+450)
                              if minimum + ceildiv(q, 90) + ceildiv(q, 9) <= req.budget)
        self.assertEqual(max(affordable), 603)
        self.assertEqual(solve(self.world, req, "exact")["spm"], max(affordable))
        self.assertEqual(solve(self.world, Request(budget=0), "exact")["spm"], 0)

    def test_prior(self):
        prior = solve(self.world, Request(360, preference="growth"), "exact")
        req = Request(900, area=(0, 0, 1, 1))
        plan = solve(self.world, req, "exact", prior)
        self.assertEqual(plan["spm"], 750)
        self.assertEqual(plan["reserved_modules"], {IRON: 0, COPPER: 1})
        self.assertEqual(solve(self.world, Request(120, budget=0), "exact", plan)["banks"], plan["banks"])
        other = replay(self.directory, "imported", [(-64, -64, 64, 64)])
        with self.assertRaisesRegex(ValueError, "different replay"):
            locks(other, prior)
        broken = deepcopy(prior)
        broken["banks"][COPPER] = broken["banks"][IRON]
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            locks(self.world, broken)
        plan["build_units"] -= 1
        with self.assertRaisesRegex(ValueError, "Construction budget"):
            audit(self.world, req, plan, prior)

    def test_repair(self):
        world = replay(self.directory, "imported", [(-64, -64, 64, 64)],
                       hubs=((-24, 0), (-32, 0)))
        plans = [solve(world, Request(720, sites=4), m) for m in METHODS]
        self.assertEqual([p["spm"] for p in plans], [0, 720, 720])
        self.assertEqual(solve(world, Request(720, sites=64), "greedy")["spm"], 720)
        world = replay(self.directory, "imported", [(-64, -64, 64, 64)],
                       hubs=((-8, 16), (-16, 16)))
        repair, exact = [solve(world, Request(720, sites=16), m) for m in ("repair", "exact")]
        self.assertEqual(repair["spm"], exact["spm"])
        self.assertGreater(repair["secondary_cost"], exact["secondary_cost"])

    def test_identity_guards(self):
        prior = solve(self.world, Request())
        other = replay(self.directory, "user", [(-64, -64, 64, 64)], hubs=((1, 0), (0, 0)))
        with self.assertRaisesRegex(ValueError, "different replay"):
            locks(other, prior)
        path = self.directory / MAPS["imported"]
        expected = hashlib.sha256(b'{"map": "west"}').hexdigest()
        path.write_text('{"map": "east"}')
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            extract(self.directory, "imported", expected={MAPS["imported"]: expected})

    def test_station_and_component_guards(self):
        # Exercise the service contract with one synthetic route and two stops.
        source, destination = "load:blue", "mill"
        route = dict(id="blue", source=source, destination=destination)
        component = dict(id=1, services=["blue"], routes=[route], stations=[source, destination])
        plan = dict(components=[component], entities=[], stationPorts=[])
        preview = dict(junctionReport={"components": [["blue"]]}, sites=[], routes=[
            dict(id="blue", destinationId=destination, resource=IRON,
                 result={"status": "found", "stationConnections": "connected"})])
        evidence = dict(signals=0, journeys=[
            {"from": source, "to": destination, "arrival": 5, "returned": 10}])
        rail = dict(signal_count=0, geometry_errors=[], station_conflicts=[], signal_conflicts=[],
                    services={"blue": {"blocked_rails": []}}, port_access={})
        for x, station in enumerate((source, destination)):
            stop = dict(position=[x, 0], direction=0)
            plan["entities"].append(dict(id=station, name="train-stop", station=station,
                                         component=1, direction=0, position=dict(x=x, y=0)))
            site = dict(id=station, stop=stop, topology=[], boxes=[], ports=[])
            preview["sites"].append(site)
            for wagon in range(1, 5):
                entity = f"{station}-{wagon}"
                kind = "input" if station == source else "output"
                port = dict(station=station, wagon=wagon, entityId=entity, kind=kind,
                            position=[x, wagon], facing=0)
                plan["stationPorts"].append(port)
                site["ports"].append(port.copy())
                plan["entities"].append(dict(id=entity, name="transport-belt", group=station,
                                             component=1, position=dict(x=x, y=wagon),
                                             direction=8 if kind == "input" else 0))
                rail["port_access"][entity] = dict(box=[x, wagon, x+1, wagon+1], conflicts=[])

        service = service_review(plan, preview, evidence, rail)["blue"]
        self.assertTrue(service["directed_round_trip"])
        self.assertFalse(service["site_conflict"])
        rail["services"]["blue"]["blocked_rails"].append(1)
        self.assertTrue(service_review(plan, preview, evidence, rail)["blue"]["site_conflict"])
        port = plan["stationPorts"][0]
        port["facing"] = 4
        with self.assertRaisesRegex(ValueError, "orientation"):
            service_review(plan, preview, evidence, rail)
        port["facing"] = 0
        component["services"].pop()
        with self.assertRaisesRegex(ValueError, "membership"):
            service_review(plan, preview, evidence, rail)

    def test_feedback_and_partial(self):
        # Scripted boundary responses exercise the coordinator, not the external fitter.
        def query(transform):
            bank = Bank(**transform)
            if bank.x == -32:
                return {"conflict": "railway envelope"}
            ports = [dict(kind=kind, position=position, normal=(0, 1))
                     for kind, position in zip(("in", "out"), bank.ports(0))]
            ports.append(dict(kind="coal", position=(bank.x + 0.5, bank.y), normal=(0, -1)))
            return dict(box=bank.box, modules=[dict(box=bank.box, ports=ports, reserved=False)])

        copper = Bank(16, -32, 0, 1)
        blocked = ((Bank(-32, -32, 0, 1),), (copper,))
        clear = ((Bank(-16, -32, 0, 1),), (copper,))
        key = (-450, 0, 0)
        limited = Feedback(self.world, query, 1)
        self.assertFalse(limited.fit(key, blocked))
        self.assertFalse(limited.fit(key, clear))
        self.assertEqual(len(limited.attempts), 1)
        self.assertFalse(limited.selected)
        self.assertEqual([row["owner"] for row in limited.partial], ["copper-ore/0"])
        feedback = Feedback(self.world, query, 2)
        self.assertFalse(feedback.fit(key, blocked))
        self.assertTrue(feedback.fit(key, clear))
        self.assertEqual(feedback.attempts[0]["conflicts"][0][1], "railway envelope")
        self.assertFalse(feedback.attempts[1]["conflicts"])
        self.assertEqual(feedback.hits, 1)
        self.assertEqual(len(feedback.selected), 2)
        for row in feedback.selected:
            row["installed_modules"] = 0
            ports = row["modules"][0]["ports"]
            self.assertEqual({p["kind"] for p in ports}, {"in", "out", "coal"})
            self.assertTrue(all(self.world.clear(p["access_tile"]) for p in ports))
        self.world.obstacles["rocks"] = [[16, -33, 17, -32]]
        self.assertEqual(preparation(self.world, feedback.selected)["rocks"], [[16, -33, 17, -32]])
        self.world.obstacles["rocks"].clear()
        rejected = Feedback(self.world, lambda bank: {"conflict": "railway envelope"}, 1)
        plan = solve(self.world, Request(), "exact", physical=rejected)
        self.assertEqual(plan["spm"], 720)
        self.assertEqual(len(rejected.attempts), 1)
        self.assertFalse(rejected.selected)

    def test_incremental_ownership(self):
        prior = solve(self.world, Request(), "exact")
        plan = solve(self.world, Request(750, area=(0, 0, 1, 1)), "exact", prior)
        self.assertEqual(plan["banks"], prior["banks"])
        self.assertEqual(plan["reused_modules"], {IRON: 2, COPPER: 1})
        fixed = locks(self.world, prior)
        rows = [dict(ore=ore, owner=ore + "/0", transform=plan["banks"][ore][0])
                for ore in ORES]
        self.assertEqual(export_banks(rows, fixed, self.fail), (None, 0))
        self.assertEqual([row["installed_modules"] for row in rows], [2, 1])

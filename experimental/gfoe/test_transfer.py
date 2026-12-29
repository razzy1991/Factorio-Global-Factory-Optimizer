import unittest
from dataclasses import replace
from types import SimpleNamespace

from .model import ORES
from .probe_v03 import controlled
from .transfer import (Grid, Limits, Port, Snapshot, assignments, check_transfer,
                       quantities, route, wagon_distances)


def port(name, x, y, normal, demand=0, item=ORES[0]):
    return Port(name, name, item, "input" if demand else "output", (x,y),
                normal, 1, (x,y), demand)


def grid():
    g = Grid.__new__(Grid)
    g.radius = 16
    g.revision = "test"
    g.free = [(1 << 32)-1]*32
    g.below = g.free
    g.existing = set()
    g.hard = set()
    g.reserved = {}
    g.belts = set()
    return g


class Transfer(unittest.TestCase):
    def setUp(self):
        self.grid = grid()
        self.a = port("a", -5, -3, 4)
        self.b = port("b", 3, -3, 12, 900)
        self.snapshot = Snapshot(self.grid, [], [self.a, self.b])

    def path(self):
        result, reason = route(self.snapshot, self.a, self.b, set(), Limits())
        self.assertIsNone(reason)
        return result

    def test_wagon_screen_counts_work_and_respects_barriers(self):
        other = port("other", 5, -3, 12)
        self.grid.hard.update((0, y) for y in range(-16, 16))
        outputs = [self.a, other]
        snapshot = Snapshot(self.grid, [], outputs)
        limits = Limits(states=88, expanded=8)
        wagon_distances(snapshot, outputs, limits)
        self.assertEqual(limits.expanded, 18)
        limits = Limits()
        nearest = wagon_distances(snapshot, outputs, limits)
        self.assertEqual(limits.expanded, len(nearest))
        self.assertEqual(nearest[-1, -3], (4, self.a.id))
        self.assertEqual(nearest[1, -3], (4, other.id))
        self.assertNotIn((0, -3), nearest)

    def test_straight_and_bent(self):
        straight = self.path()
        self.assertEqual(straight.tiles, tuple((x,-3,4) for x in range(-5,4)))
        self.grid.hard.add((0,-3))
        bent = self.path()
        self.assertEqual(len(bent.tiles), 11)
        self.assertEqual(len(check_transfer(self.snapshot, [bent])), 11)
        self.grid.hard.update((0,y) for y in range(-16,16))
        self.assertEqual(route(self.snapshot, self.a, self.b, set(), Limits())[1], "no surface walk")

    def test_corruption(self):
        r = self.path()
        for invalid in (replace(r, source="absent"), replace(r, flow=901),
                        replace(r, revision=None), replace(r, tiles=r.tiles[:-1]),
                        replace(r, tiles=((-5,-3,12),)+r.tiles[1:]),
                        replace(r, tiles=r.tiles[:-1]+((3,-3,12),))):
            with self.assertRaises(ValueError):
                check_transfer(self.snapshot, [invalid])
        with self.assertRaises(ValueError):
            check_transfer(self.snapshot, [r,r])
        self.snapshot.belts.add((0,-2))
        with self.assertRaisesRegex(ValueError, "neighboring"):
            check_transfer(self.snapshot, [r])

    def test_three_and_capacity(self):
        ports = [self.a, self.b, port("c",-5,0,4), port("d",3,0,12,540),
                 port("e",-5,5,4,item=ORES[1]), port("f",3,5,12,720,ORES[1])]
        snapshot = Snapshot(self.grid, [], ports)
        choices, _ = assignments(snapshot)
        self.assertEqual(len(choices), 2)
        routes = [route(snapshot,a,b,set(),Limits())[0] for a,b in choices[0]]
        check_transfer(snapshot, routes)
        self.assertEqual(quantities(snapshot, routes, 720)["conditional_spm"], 720)
        ports[0] = replace(self.a, capacity=600)
        choices, _ = assignments(Snapshot(self.grid, [], ports))
        self.assertEqual(len(choices), 1)
        self.assertEqual([a.id for a,b in choices[0] if b.id == "b"], ["c"])
        self.assertEqual([a.id for a,b in choices[0] if b.id == "d"], ["a"])
        self.assertEqual(controlled()["limited_direct"]["feedback"][0], 900)
        for name in ("narrow","reserved_far","limited_direct"):
            case = controlled()[name]
            self.assertEqual(case["feedback"][:3], case["joint"][:3])

    def test_crossing_and_side_join(self):
        for x in (0, 1):
            c, d = port("c",x,-8,8), port("d",x,3,0,900)
            snapshot = Snapshot(self.grid, [], [self.a,self.b,c,d])
            horizontal = route(snapshot,self.a,self.b,set(),Limits())[0]
            vertical = route(snapshot,c,d,set(),Limits())[0]
            with self.assertRaisesRegex(ValueError, "Collision"):
                check_transfer(snapshot, [horizontal,vertical])
            occupied = check_transfer(snapshot, [horizontal])
            detour, error = route(snapshot,c,d,occupied,Limits())
            self.assertIsNone(error)
            check_transfer(snapshot, [horizontal,detour])

    def test_missing_belt_or_blocked_owner(self):
        self.grid.reserved[self.a.access] = {"a"}
        self.grid.hard.add(self.a.access)
        self.assertFalse(self.grid.approach(self.a))
        self.grid.hard.clear()
        missing = replace(self.a, entity=0)
        snapshot = Snapshot(self.grid, [], [missing, self.b])
        self.assertFalse(snapshot.approaches[missing.id])
        self.assertEqual(route(snapshot,missing,self.b,set(),Limits())[1], "blocked approach")

    def test_owner_and_incremental_edit(self):
        self.grid.reserved[self.a.access] = {"a"}
        self.assertEqual(len(self.grid.approach(self.a)), 2)
        self.grid.reserved[self.a.access].add("foreign")
        self.assertFalse(self.grid.approach(self.a))
        self.grid.reserved.clear()
        r = self.path()
        row = dict(owner="spare", box=[0,0,2,2], modules=[], transform={"turn":0})
        changed = Snapshot(self.grid, [row], [self.a,self.b])
        with self.assertRaisesRegex(ValueError, "Stale"):
            check_transfer(changed, [r])
        check_transfer(changed, [replace(r, revision=changed.revision)])
        row["box"] = [0,-3,2,-1]
        changed = Snapshot(self.grid, [row], [self.a,self.b])
        with self.assertRaisesRegex(ValueError, "Collision"):
            check_transfer(changed, [replace(r, revision=changed.revision)])

    def test_terrain(self):
        m = {k: [] for k in ("resources","enemy_spawners","structures","rails",
                             "rail_signals","rail_supports","rolling_stock","train_stops")}
        m.update(bounds={"left_top":{"x":0,"y":0},"right_bottom":{"x":32,"y":32}},
                 generated_chunks=[{"x":0,"y":0}], water_runs=[{"x":1,"y":1,"n":1}],
                 cliffs=[{"box":[2,2,3,3]}], entity_ghosts=[{"box":[6,6,7,7]}],
                 tree_cells=[{"x":10,"y":10}], rocks=[{"box":[11,11,12,12]}])
        data = dict(map=m, preview={"sites":[]}, plan={"entities":[]})
        for enabled in (False, True):
            world = SimpleNamespace(radius=256, digest="test", cliff_explosives=enabled, obstacles={})
            g = Grid(world, data)
            for cell in [(1,1),(6,6),(-1,0)]:
                self.assertFalse(g.clear(cell))
            self.assertEqual(bool(g.clear((2,2))), enabled)
            self.assertTrue(g.clear((10,10)) and g.clear((11,11)))
        m["structures"] = [dict(type="transport-belt", box=[14,14,15,15]),
                           dict(name="underground-belt", type="underground-belt",
                                x=20.5, y=20.5, box=[20,20,21,21])]
        mixed = Snapshot(Grid(world, data, underground=True), [], [])
        self.assertTrue(mixed.tunnel((14,14)))
        self.assertFalse(mixed.grid.clear((14,14)))
        self.assertFalse(mixed.isolated((15,20),4))
        for p in [(1,1),(-1,0),(6,6),(20,20)]:
            self.assertFalse(mixed.tunnel(p))

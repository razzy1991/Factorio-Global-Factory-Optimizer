import unittest
from dataclasses import replace

from .connectors import connector_groups, decode
from .test_transfer import grid, port
from .transfer import Limits, Route, Snapshot, check_transfer, route


class Underground(unittest.TestCase):
    def setUp(self):
        self.a = port("a", -5, -3, 4)
        self.b = port("b", 3, -3, 12, 900)
        self.grid = grid()
        self.snapshot = Snapshot(self.grid, [], [self.a, self.b])
        self.wall = {(0,y) for y in range(-16,16)}

    def crossing(self):
        result, reason = route(self.snapshot, self.a, self.b, self.wall, Limits(underground=True))
        self.assertIsNone(reason)
        return result

    def test_crossing_and_cost(self):
        self.assertIsNone(route(self.snapshot, self.a, self.b, self.wall, Limits())[0])
        r = self.crossing()
        self.assertEqual((r.length, len(r.tiles), r.build), (9, 5, 11))
        self.assertEqual(len(r.pairs), 1)
        self.assertFalse(check_transfer(self.snapshot, [r]) & self.wall)
        self.grid.reserved[(0,-3)] = {"spare"}
        with self.assertRaisesRegex(ValueError, "Protected"):
            check_transfer(self.snapshot, [r])
        self.grid.reserved.clear()
        self.grid.below[13] &= ~(1 << 16)
        with self.assertRaisesRegex(ValueError, "Protected"):
            check_transfer(self.snapshot, [r])

    def test_limits_and_wagon_pocket(self):
        for limits, reason in ((Limits(states=2,underground=True), "state budget exhausted"),
                               (Limits(walk_states=1,underground=True), "walk budget exhausted")):
            self.assertEqual(route(self.snapshot,self.a,self.b,set(),limits)[1], reason)
        self.grid.hard.update([(-6,-3),(-4,-3),(-5,-4),(-5,-2)])
        self.assertEqual(route(self.snapshot,self.a,self.b,set(),Limits(underground=True))[1],
                         "enclosed wagon approach")

    def test_reach_direction_and_pairing(self):
        def path(xs):
            return Route("a", "b", 900, tuple((x,-3,4) for x in xs), self.snapshot.revision)

        r = path([-5,-4,-3,2,3])
        check_transfer(self.snapshot, [r])
        for bad in (path([-5,-4,2,3]), path([-5,-4,-1,2,3]),
                    replace(r, tiles=r.tiles[:3]+((2,-3,8), r.tiles[-1])),
                    replace(r, tiles=r.tiles[:3]+((1,-2,4), (2,-2,4), r.tiles[-1]))):
            with self.assertRaises(ValueError):
                check_transfer(self.snapshot, [bad])
        self.snapshot.existing.add((4,-3))
        with self.assertRaisesRegex(ValueError, "interference"):
            check_transfer(self.snapshot, [r])
        self.snapshot.existing.clear()
        self.grid.hard.add((2,-3))
        with self.assertRaisesRegex(ValueError, "Collision"):
            check_transfer(self.snapshot, [r])

    def test_simultaneous_and_partial_blueprint(self):
        c, d = port("c",0,-10,8), port("d",0,5,0,900)
        snapshot = Snapshot(self.grid, [], [self.a,self.b,c,d])
        vertical = route(snapshot,c,d,set(),Limits())[0]
        occupied = check_transfer(snapshot, [vertical])
        cross = route(snapshot,self.a,self.b,occupied,Limits(underground=True))[0]
        check_transfer(snapshot, [vertical,cross])
        self.assertEqual(len(cross.pairs), 1)

        def plan(x, group):
            return dict(surface="nauvis", seed=1, dataset="fixture", entities=[
                dict(name="transport-belt", position=dict(x=x+.5,y=-2.5),
                     group=group, direction=4, id=1)])

        station = plan(-6,"a")
        export = dict(construction=plan(4,"D1-M1"), owners=["b"],
                      blueprint={"blueprint":{"version":562954249895938}})
        group, = connector_groups(snapshot, [cross], station, export)
        self.assertEqual(group["id"], connector_groups(snapshot,[cross],station,export)[0]["id"])
        bp = decode(group["blueprint_string"])
        construction = group["construction"]
        ax,ay = construction["regions"][0]["anchor"]
        self.assertEqual(bp["label"], group["label"])
        self.assertEqual([e["type"] for e in bp["entities"] if "type" in e], ["input","output"])
        for e, build, (x,y,d) in zip(bp["entities"], construction["entities"], cross.tiles, strict=True):
            self.assertEqual((e["entity_number"],e["name"],e["direction"]),
                             (build["id"],build["name"],d))
            self.assertEqual((e["position"]["x"]+ax,e["position"]["y"]+ay), (x+.5,y+.5))
            self.assertEqual(build["position"], dict(x=x+.5,y=y+.5))
        self.assertEqual([p["owner"] for p in group["dependencies"]], ["a","b"])
        station["entities"][0]["direction"] = 8
        with self.assertRaisesRegex(ValueError, "dependency"):
            connector_groups(snapshot, [cross], station, export)

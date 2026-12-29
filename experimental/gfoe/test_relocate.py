import unittest
from collections import defaultdict
from types import SimpleNamespace
from unittest.mock import patch

from .model import ORES, Bank, Request
from .relocate import feeds, layouts, splits
from .test_transfer import grid, port
from .transfer import PAIR_SEPARATED, SEPARATED, Limits, Regions, Snapshot, assignments, route


class Relocate(unittest.TestCase):
    def setUp(self):
        self.grid = grid()
        self.wall = {(0, y) for y in range(-16, 16)}

    def regions(self, limits=None, walls=()):
        return Regions(self.grid, frozenset(walls), limits or Limits())

    def test_proof_and_reuse(self):
        self.grid.hard.update(self.wall)
        limits = Limits()
        regions = self.regions(limits)
        self.assertTrue(regions.separated((-5, 0), (5, 0)))
        spent = limits.expanded
        self.assertGreater(spent, 0)
        # The closed side answers other inlets without another search.
        self.assertTrue(regions.separated((9, 3), (-7, 7)))
        self.assertEqual(limits.expanded, spent)
        self.assertFalse(regions.separated((9, 3), (2, 7)))

    def test_gap_and_budget(self):
        self.grid.hard.update(self.wall - {(0, 15)})
        self.assertFalse(self.regions().separated((-5, 0), (5, 0)))
        short = Limits(states=3)
        # Running out is never reported as a proof.
        self.assertIsNone(self.regions(short).separated((-5, 0), (5, 0)))
        self.assertEqual(short.expanded, 3)

    def test_long_walk_asks_for_proof_once(self):
        a, b = port("a", -5, -3, 4), port("b", 3, -3, 12, 900)
        self.grid.hard.update(self.wall)
        snapshot = Snapshot(self.grid, [], [a, b])
        with patch("experimental.gfoe.transfer.PROOF_AFTER", 20):
            for verdict, reason in ((True, PAIR_SEPARATED), (False, "no surface walk")):
                asked = []
                error = route(snapshot, a, b, set(), Limits(), lambda: asked.append(1) or verdict)[1]
                self.assertEqual((error, len(asked)), (reason, 1))

    def test_wall_exit_joins_only_its_own_sides(self):
        # A wagon approach is a wall to others but still leads out both ways.
        regions = self.regions(walls=self.wall)
        self.assertTrue(regions.separated((-5, 0), (5, 0)))
        self.assertFalse(regions.separated((0, 0), (5, 0)))
        self.assertFalse(regions.separated((0, 0), (-5, 0)))

    def test_buried_span_is_not_called_separate(self):
        # Capture padding closes the surface, but a buried belt may pass below it.
        self.grid.below = list(self.grid.free)
        self.grid.free = [row & ~(1 << 16) for row in self.grid.free]
        self.assertFalse(self.regions().separated((-5, 0), (5, 0)))

    def test_assignment_keeps_reachable_feeds(self):
        a, b = port("a", -5, -8, 4), port("b", -5, 8, 4)
        c, d = port("c", 5, -8, 12, 900), port("d", 5, 8, 12, 900)
        snapshot = Snapshot(self.grid, [], [a, b, c, d])
        choices, reasons = assignments(snapshot, {("a", "c"), ("b", "c")})
        self.assertEqual(reasons, {"c": SEPARATED})
        self.assertTrue(choices and all(len(pairs) == 1 and pairs[0][1] == d for pairs in choices))

    def test_one_bank_per_pocket(self):
        self.assertEqual(sorted(splits(2, 2)), [(0, 2), (1, 1), (2, 0)])
        self.grid.radius = 128
        self.grid.free = self.grid.below = [(1 << 256)-1]*256
        self.grid.hard.update((0, y) for y in range(-128, 128))
        regions = self.regions()
        for side in (range(-128, 0), range(1, 128)):
            regions.closed.append(frozenset((x, y) for x in side for y in range(-128, 128)))
        exits = ((-20, 0), (20, 0))
        left, right = Bank(-80, 40, 0, 1), Bank(20, 40, 0, 1)
        both = Bank(20, 40, 0, 2)
        self.assertEqual(feeds((both,), exits, regions), 1)
        self.assertEqual(feeds((left, right), exits, regions), 2)
        candidates = defaultdict(list, {(ORES[0], 1, 0): [left, right], (ORES[0], 2, 0): [both]})
        world = SimpleNamespace(candidates=candidates)
        found = set(layouts(world, Request(), ORES[0], 2, exits, regions))
        self.assertEqual({frozenset(banks) for banks in found},
                         {frozenset((left, right)), frozenset((both,))})
        # An assisted search window still limits every new bank.
        self.assertEqual(list(layouts(world, Request(area=(0, 0, 100, 100)), ORES[0], 2, exits, regions)),
                         [(both,)])


if __name__ == "__main__":
    unittest.main()

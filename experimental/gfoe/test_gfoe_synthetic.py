"""test_gfoe.py's checks on the hand-written fixtures in synthetic.py."""
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from . import synthetic
from .audit import audit
from .model import ORES, Request, World, ceildiv, layouts, locks, overlaps
from .solve import METHODS, solve

# A single open rectangle where the best iron spot leaves copper nowhere to go.
YARD = (-56, -56, -8, 16)


class SyntheticResearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        _, cls.data = synthetic.build(Path(folder.name))
        cls.user = cls.world("user")
        cls.other = cls.world("imported")

    @classmethod
    def world(cls, name, cliffs=False):
        return World(name, cliffs, fixtures=cls.data)

    def test_terrain_reconciliation(self):
        for world in (self.user, self.other):
            base = json.loads((self.data / (world.name+".json")).read_bytes())
            original = [int(s, 16) for s in base["window"]["free_hex"]]
            tech = self.world(world.name, True)
            unlocked = 0
            for j, (old, now, enabled) in enumerate(zip(original, world.rows, tech.rows)):
                self.assertEqual(old & now, old)
                self.assertEqual(now & enabled, now)
                diff = enabled ^ now
                while diff:
                    x = (diff & -diff).bit_length()-1-world.radius
                    y = j-world.radius
                    self.assertTrue(any(overlaps((x,y,x+1,y+1), b)
                                        for b in world.obstacles["cliffs"]))
                    unlocked += 1
                    diff &= diff-1
            self.assertEqual(unlocked, 2 * 4 * 4)  # the two 4 x 4 cliffs
            self.assertFalse(tech.clear((-257,0,0,1)))

    def test_removal_has_no_cost(self):
        req = Request(1080)
        p = solve(self.user, req)
        self.assertTrue(p["clearance_review"]["tree_cells"])
        self.assertTrue(p["clearance_review"]["rocks"])
        other = self.world("user")
        other.obstacles = {k: [] for k in other.obstacles}
        clean = solve(other, req)
        for k in ("banks", "build_units", "secondary_cost"):
            self.assertEqual(p[k], clean[k])

    def test_balance(self):
        p = solve(self.user, Request(1080))
        self.assertEqual(p["machines"], {"gear": 12, "pack": 120})
        # 2160 iron/min: the near patch gives its 1800 limit first, the far one the rest.
        self.assertEqual(p["per_min"]["ore_by_patch"]["iron-ore"],
                         {"iron-near": 1800, "iron-far": 360})
        # 4 x 1,200,000 iron over 60,000 min is 80/min, two per pack.
        self.assertEqual(solve(self.other, Request(900, minutes=60000))["spm"], 40)
        self.assertEqual(solve(self.other, Request(900, coal=27))["spm"], 125)  # 27 coal * 125/27
        self.assertEqual(solve(self.user, Request(0))["build_units"], 0)

    def test_budget_boundary(self):
        # Independent integer sweep. Find minimum lane construction at each size.
        req = Request(900, budget=1400)
        affordable = []
        for lo in (1, 451):
            lists = []
            for ore, ratio in zip(ORES, (2, 1)):
                lists.append([(b.box, 348*b.built + sum(self.user.distances(ore, b)))
                              for b, in layouts(self.user, req, locks(self.user), ore, lo*ratio)])
            minimum = min(a+b for x,a in lists[0] for y,b in lists[1] if not overlaps(x,y))
            affordable.extend(q for q in range(lo,lo+450)
                              if minimum+ceildiv(q,90)+ceildiv(q,9) <= req.budget)
        self.assertEqual(max(affordable), 540)
        self.assertEqual(solve(self.user, req, "exact")["spm"], max(affordable))
        self.assertEqual(solve(self.user, Request(budget=0), "exact")["spm"], 0)

    def test_prior(self):
        prior = solve(self.user, Request(360, preference="growth"), "exact")
        req = Request(900, area=(0,0,1,1))
        p = solve(self.user, req, "exact", prior)
        self.assertEqual(p["spm"], 900)
        self.assertEqual(p["reserved_modules"], {"iron-ore":0, "copper-ore":1})
        self.assertEqual(solve(self.user, Request(120, budget=0), "exact", p)["banks"], p["banks"])
        with self.assertRaises(ValueError):
            locks(self.other, prior)
        broken = deepcopy(prior)
        broken["banks"][ORES[1]] = broken["banks"][ORES[0]]
        with self.assertRaises(ValueError):
            locks(self.user, broken)
        p["build_units"] -= 1
        with self.assertRaises(ValueError):
            audit(self.user, req, p, prior)

    def test_prior_from_changed_replay(self):
        prior = solve(self.user, Request(360), "exact")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        _, data = synthetic.build(Path(folder.name))
        path = data / "user.json"
        fixture = json.loads(path.read_bytes())
        fixture["supply"]["iron-ore"]["patches"][0]["stock"] -= 1
        path.write_text(json.dumps(fixture))
        changed = World("user", fixtures=data)
        # Only the contents differ, so nothing but the digest can reject the prior.
        self.assertEqual(changed.dataset, prior["dataset"])
        self.assertNotEqual(changed.digest, prior["fixture_sha256"])
        with self.assertRaisesRegex(ValueError, "different replay"):
            locks(changed, prior)

    def test_repair(self):
        world = self.world("user")
        x, y, right, bottom = (v + world.radius for v in YARD)
        yard = ((1 << (right - x)) - 1) << x
        world.rows = [row & yard if y <= j < bottom else 0 for j, row in enumerate(world.rows)]
        plans = [solve(world, Request(900), m) for m in METHODS]
        self.assertEqual([p["spm"] for p in plans], [0,900,900])
        self.assertGreater(plans[1]["secondary_cost"], plans[2]["secondary_cost"])
        self.assertEqual(solve(world, Request(900, sites=64), "greedy")["spm"], 900)


if __name__ == "__main__":
    unittest.main()

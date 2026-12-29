"""Cross-check estimated sites against raw exports independently of the planner's masks."""
import json
import math
import random
import unittest

from .api import integrated_plan
from .extract import LAYERS, MAPS, Mask
from .integrate import HERE, ROOT
from .preview_map import normalize
from .spatial import cost, fits


def bridge(size=32):
    return dict(format_version=2, bounds=dict(left_top=dict(x=0, y=0), right_bottom=dict(x=size, y=size)),
                generated_chunks=[dict(x=x, y=y) for x in range(size // 32) for y in range(size // 32)],
                water_runs=[], structures={}, rails={}, resources=[])


def request(target="iron-plate"):
    return dict(targets={target: 30}, machines=dict(smelting="steel-furnace", crafting="assembling-machine-2"),
                headroom=0, installed={}, committed={}, raw_limits={"iron-ore": 200, "copper-ore": 200})


def rect(x, y, width=17, height=19):
    return dict(x=x, y=y, width=width, height=height)


PLATES = {"iron-plate": 900, "copper-plate": 900}
SCIENCE = {"automation-science-pack": 60, "logistic-science-pack": 60}
PATCHES = {"iron-ore": [-400, 200], "copper-ore": [-100, 480]}


def ore_plan(patches=PATCHES, targets=PLATES, sizes=None, iron_limit=900, **options):
    raw = bridge(1024)
    raw["bounds"] = dict(left_top=dict(x=-512, y=-512), right_bottom=dict(x=512, y=512))
    for chunk in raw["generated_chunks"]:
        chunk["x"] -= 16
        chunk["y"] -= 16
    for name, centers in patches.items():
        for x in centers:
            half = (sizes or {}).get(x, 30) // 2
            raw["resources"].extend(dict(name=name, x=x + i + 0.5, y=j + 0.5, amount=10)
                                    for i in range(-half, half) for j in range(-half, half))
    production = dict(request(), targets=targets, raw_limits={"iron-ore": iron_limit, "copper-ore": 900})
    return integrated_plan(dict(map=raw, production_request=production, options=options))


def centers(plan):
    return {p["id"]: (p["x"] + p["width"] / 2, p["y"] + p["height"] / 2) for p in plan["placements"]}


def haul(links, sites):
    """Items/min times Euclidean tiles. External output has no location."""
    total = 0
    for link in links:
        if link["to"] == "target":
            continue
        end = sites[link["to"]]
        if link["from"] == "supply":
            distance = min(math.dist((x, 0), end) for x in PATCHES[link["item"]])
        else:
            distance = math.dist(sites[link["from"]], end)
        total += link["rate"] * distance
    return total


class OreTests(unittest.TestCase):
    def test_plate_sites(self):
        for patches in (PATCHES, {"iron-ore": [-350, 350], "copper-ore": [0]}):
            with self.subTest(patches=patches):
                plan = ore_plan(patches)
                self.assertEqual(plan["status"], "complete")
                for link in plan["districts"]["links"]:
                    if link["from"] != "supply":
                        continue
                    point = centers(plan)[link["to"]]
                    own = patches[link["item"]]
                    other = next(xs for name, xs in patches.items() if name != link["item"])
                    self.assertLess(min(math.dist(point, (x, 0)) for x in own),
                                    min(math.dist(point, (x, 0)) for x in other))

    def test_science_haul(self):
        plan = ore_plan(targets=SCIENCE)
        self.assertEqual(plan["status"], "complete")
        links = plan["districts"]["links"]
        # Measured on 5b3ff6a with this request and map.
        baseline = {"science-1": (0, 0), "processing-2": (-51.5, -40.5), "processing-1": (94.5, -0.5)}
        self.assertAlmostEqual(haul(links, baseline), 187466.05142412853)
        self.assertLessEqual(haul(links, centers(plan)), haul(links, baseline))
        self.assertEqual(plan["placements"], ore_plan(targets=SCIENCE)["placements"])
        for site in plan["placements"]:
            self.assertEqual(len(site["reason"].splitlines()), 1)
            if site["id"].startswith("processing"):
                patch = site["assigned_patch"]
                self.assertIn(patch["x"], PATCHES[patch["name"]])
                self.assertEqual(patch["y"], 0)
                self.assertEqual(patch["anchor"], [patch["x"] - 15, -15])
                self.assertEqual(patch["tiles"], 900)
                point = centers(plan)[site["id"]]
                self.assertEqual(math.dist(point, (patch["x"], 0)),
                                 min(math.dist(point, (x, 0)) for x in PATCHES[patch["name"]]))

    def test_small_near_patch_and_insufficient_declared_supply(self):
        targets = {"iron-plate": 900}
        self.assertEqual(ore_plan(targets=targets)["placements"][0]["assigned_patch"]["x"], 200)
        plan = ore_plan(targets=targets, sizes={200: 2}, iron_limit=400)
        self.assertEqual(plan["status"], "infeasible")
        iron = plan["placements"][0]
        self.assertEqual(iron["assigned_patch"]["x"], -400)
        self.assertIn("unverified", iron["reason"])

    def test_later_consumer_changes_patch(self):
        # Only the gear district fits the preferred site. Without its location
        # the larger smelter initially prefers the patch at +200.
        plan = ore_plan(targets={"iron-gear-wheel": 400}, reuse_sites=[rect(-312, -10, 24, 21)])
        smelter, gears = plan["placements"]
        self.assertEqual(gears["x"], -312)
        self.assertEqual(smelter["assigned_patch"]["x"], -400)
        self.assertLess(centers(plan)[smelter["id"]][0], -300)

    def test_all_short_or_missing(self):
        targets = {"iron-plate": 900}
        site = ore_plan(targets=targets, sizes={200: 2, -400: 4})["placements"][0]
        self.assertEqual(site["assigned_patch"]["stock"], 160)
        self.assertIn("below one minute", site["reason"])
        missing = ore_plan({}, targets)["placements"][0]
        self.assertNotIn("assigned_patch", missing)
        self.assertIn("unverified", missing["reason"])


class PreviewTests(unittest.TestCase):
    def checked(self, raw, production=None, **options):
        result = integrated_plan(dict(map=raw, production_request=production or request(), options=options))
        json.dumps(result, allow_nan=False)
        districts = {d["id"]: d["size"] for d in result["districts"]["districts"]}
        chunks = {(p["x"], p["y"]) for p in raw.get("generated_chunks", [])}
        lo, hi = raw["bounds"]["left_top"], raw["bounds"]["right_bottom"]
        occupied = set()
        for site in result["placements"]:
            size = districts.pop(site["id"])
            self.assertEqual(site["footprint_source"], "estimate")
            geometry = [site[k] for k in ("x", "y", "width", "height")]
            if site["status"] != "placed":
                self.assertIn(site["status"], ("unplaced", "blocked"))
                self.assertEqual(geometry, [None] * 4)
                continue
            self.assertTrue(all(type(n) is int for n in geometry))
            x, y, w, h = geometry
            self.assertEqual(size, [w, h])
            self.assertTrue(lo["x"] <= x < x + w <= hi["x"] and lo["y"] <= y < y + h <= hi["y"])
            tiles = {(i, j) for i in range(x, x + w) for j in range(y, y + h)}
            self.assertTrue(tiles.isdisjoint(occupied))
            self.assertTrue(all((i // 32, j // 32) in chunks for i, j in tiles))
            occupied.update(tiles)
        self.assertFalse(districts)

        def clear(box):
            x, y, r, b = box
            for i in range(math.floor(x), max(math.floor(x) + 1, math.ceil(r))):
                for j in range(math.floor(y), max(math.floor(y) + 1, math.ceil(b))):
                    if (i, j) in occupied:
                        self.fail("Proposed footprint overlaps a protected tile")

        for layer in (*LAYERS, "enemy_spawners", "resources", "protected_zones", "zones",
                      "reserved_infrastructure"):
            if layer == "rocks" or (layer == "cliffs" and options.get("allow_cliff_removal")):
                continue
            for row in raw.get(layer, []):
                if isinstance(row, list):
                    clear(row)
                elif "box" in row:
                    clear(row["box"])
                    if row.get("secondary_box"):
                        clear(row["secondary_box"])
                elif (math.floor(row["x"]), math.floor(row["y"])) in occupied:
                    self.fail(f"Overlap with {layer}")
        for run in raw.get("water_runs", []):
            clear([run["x"], run["y"], run["x"] + run["n"], run["y"] + 1])
        if not raw.get("water_runs"):
            for cell in raw.get("water_cells", []):
                x, y = cell["x"], cell["y"]
                clear([x, y, x + raw["cell_size"], y + raw["cell_size"]])
        for area in options.get("reserved", []):
            clear([area["x"], area["y"], area["x"] + area["width"], area["y"] + area["height"]])
        return result

    def test_partial_retains_success_and_nulls(self):
        result = self.checked(bridge(), request("electronic-circuit"))
        self.assertEqual(result["status"], "partial")
        self.assertTrue(result["districts"]["complete"])
        self.assertCountEqual([p["status"] for p in result["placements"]], ["placed", "unplaced", "unplaced"])

    def test_protection_filters_every_candidate_including_preferences(self):
        # Every 17 x 19 footprint in this chunk covers (16,16).
        center = [16, 16, 17, 17]
        for layer, row in [
            ("water_runs", dict(x=16, y=16, n=1)), ("resources", dict(x=16.5, y=16.5, name="iron-ore")),
            ("protected_zones", dict(box=center)), ("reserved_infrastructure", center), ("zones", center),
            ("structures", dict(box=[0, 0, 1, 1], secondary_box=center)),
            ("structures", dict(box=[16, 16, 16, 16])), ("enemy_spawners", dict(x=16, y=16)),
            *((layer, dict(box=center)) for layer in LAYERS if layer != "rocks")
        ]:
            with self.subTest(layer=layer):
                result = self.checked(dict(bridge(), **{layer: [row]}), reuse_sites=[rect(0, 0)])
                self.assertEqual(result["status"], "partial")
        self.assertEqual(self.checked(bridge(), reserved=[rect(16, 16, 1, 1)])["status"], "partial")

    def test_unknown_coarse_water_and_removable_obstacles(self):
        unknown = bridge()
        del unknown["water_runs"]
        for raw in (unknown, dict(bridge(), generated_chunks=[])):
            self.assertEqual(self.checked(raw)["placements"][0]["status"], "blocked")
        coarse = dict(unknown, format_version=1, cell_size=8, water_cells=[dict(x=16, y=16)])
        self.assertEqual(self.checked(coarse)["status"], "partial")
        raw = dict(bridge(), cliffs=[dict(box=[0, 0, 32, 32])], rocks=[dict(box=[0, 0, 32, 32])],
                   cell_size=32, tree_cells=[dict(x=0, y=0)])
        self.assertEqual(self.checked(raw)["status"], "partial")
        self.assertEqual(self.checked(raw, allow_cliff_removal=True)["status"], "complete")

    def test_preferences_and_exclusions(self):
        reuse, expansion = rect(76, 75), rect(44, 40)
        opts = dict(reuse_sites=[reuse], expansion_sites=[expansion])
        for reserved, expected in [([], reuse), ([reuse], expansion), ([reuse, expansion], None)]:
            result = self.checked(bridge(96), **opts, reserved=reserved)
            self.assertEqual(result["status"], "complete")
            if expected:
                self.assertEqual({k: result["placements"][0][k] for k in expected}, expected)
            self.assertEqual(result["districts"]["machines"]["redevelop"], 0)

    def test_negative_fractional_geometry_and_stability(self):
        raw = bridge(96)
        raw["bounds"]["left_top"] = dict(x=-31, y=-32)
        raw["generated_chunks"].append(dict(x=-1, y=-1))
        raw["resources"] = [dict(name="iron-ore", x=-1.5, y=-2.5)]
        raw["rails"] = [dict(name="straight-rail", box=[-5.3, -4.7, -3.1, -2])]
        world = normalize(raw)
        self.assertEqual(world["structures"][0], dict(rect(-6, -5, 3, 3), name="straight-rail", kind="rails"))
        self.assertEqual(world["resources"][0], dict(x=-2, y=-3, name="iron-ore", amount=None))
        data = dict(request(), targets={"iron-gear-wheel": 10, "electronic-circuit": 15})
        first = self.checked(raw, data)
        data["targets"] = dict(reversed(data["targets"].items()))
        self.assertEqual(first, self.checked(raw, data))
        self.assertEqual(first["status"], "complete")
        for site in first["placements"]:
            self.assertRegex(site["id"], r"^[a-z]+-[1-9][0-9]*$")

    def test_bitmask_matches_exhaustive_tile_check(self):
        rng = random.Random(11)
        for _ in range(100):
            rows = [rng.getrandbits(17) for _ in range(12)]
            w, h = rng.randint(1, 8), rng.randint(1, 6)
            expected = [sum(1 << x for x in range(18 - w)
                            if all(rows[j] & (1 << i) for i in range(x, x + w) for j in range(y, y + h)))
                        for y in range(13 - h)]
            self.assertEqual(fits(rows, w, h), expected)

    def test_approved_site_cost_weights(self):
        free, clearing = Mask((0, 0, 60, 80)), Mask((0, 0, 60, 80))
        free.paint(free.bounds, True)
        clearing.paint([10, 10, 15, 20], True)
        # Half the site needs clearing. The map diagonal is 100, with distances 10 and 20.
        score = cost((10, 10), 10, 10, free, clearing, (25, 15), (15, 35))[0]
        self.assertAlmostEqual(score, 0.20 * 0.5 + 0.35 * 0.1 + 0.15 * 0.2)
        free.paint(free.bounds)
        free.paint([10, 10, 20, 20], True)
        confined = cost((10, 10), 10, 10, free, clearing, (25, 15), (15, 35))[0]
        self.assertAlmostEqual(confined - score, 0.30)

    def real_fixture(self, name):
        path = ROOT / MAPS[name]
        if not path.is_file():
            self.skipTest(f"Private {name} map export absent. See TASKS.md for {MAPS[name]}")
        raw = json.loads(path.read_bytes())
        data = json.loads((HERE / "production_request.json").read_bytes())
        data.update(raw_limits={"iron-ore": 500, "copper-ore": 200}, machine_caps={})
        result = self.checked(raw, data)
        self.assertEqual(result["status"], "complete")
        self.assertGreater(len(result["placements"]), 1)

    def test_developed(self):
        self.real_fixture("user")

    def test_lightly_built(self):
        self.real_fixture("imported")

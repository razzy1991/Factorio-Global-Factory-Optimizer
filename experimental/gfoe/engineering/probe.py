"""Run the spatial audit witnesses without modifying placement policy."""
from math import dist

from ..api import integrated_plan
from ..preview_map import masks, normalize
from ..spatial import cost, fits
from .cases import PLATES, SCIENCE, bounds, chambers, fixture, grove


def position(data):
    site, = integrated_plan(data)["placements"]
    return site["x"] + site["width"] / 2, site["y"] + site["height"] / 2


def sampling():
    data = grove(256)
    free, clearing = masks(normalize(data["map"]), {})
    site, = integrated_plan(data)["placements"]
    w, h = site["width"], site["height"]

    def score(x, y):
        return cost((x, y), w, h, free, clearing, (0, 0), (0, 0), [((0, 0), 900)])

    exhaustive = min(score(i - 128, j - 128) for j, row in enumerate(fits(free.rows, w, h))
                     for i in range(256) if row >> i & 1)
    return score(site["x"], site["y"]), exhaustive


def main():
    for trees in (None, 4):
        point = position(grove(spacing=trees))
        print("dense" if trees else "bare", point, dist(point, (0, 0)))
    sparse = grove(512, 10)
    for size in (512, 4096):
        sparse["map"]["bounds"] = bounds(size)
        print("identical generated land, extent", size, position(sparse))
    print("sample vs exhaustive (cost, y, x)", sampling())
    pocket = chambers()
    print("greedy", [(s["id"], s["status"], s["x"], s["y"])
                     for s in integrated_plan(pocket)["placements"]])
    pocket["options"]["reuse_sites"] = [dict(x=-32, y=0, width=37, height=19)]
    print("guided", [(s["id"], s["status"], s["x"], s["y"])
                     for s in integrated_plan(pocket)["placements"]])
    for rate in (900, 1800):
        data = grove()
        request = data["production_request"]
        request["machines"]["smelting"] = "stone-furnace"
        request["targets"]["iron-plate"] = request["raw_limits"]["iron-ore"] = rate
        d, = integrated_plan(data)["districts"]["districts"]
        print("stone", rate, d["core_size"], d["size"])
    for targets in (PLATES, SCIENCE):
        plan = integrated_plan(fixture(targets))
        print(targets, plan["status"], [(s["id"], s["x"], s["y"], s["width"], s["height"])
                                      for s in plan["placements"]])
    data = fixture({"iron-gear-wheel": 400})
    data["production_request"]["installed"] = {"iron-plate": 800}
    for x in (-300, 300):
        data["map"]["structures"] = [dict(name="steel-furnace", box=[x, 0, x + 2, 2])]
        print("declared reuse, furnace at", x, "gear center", position(data))


if __name__ == "__main__":
    main()

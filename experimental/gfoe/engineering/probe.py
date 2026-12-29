"""Run the spatial audit witnesses without modifying placement policy."""
from math import dist

from ..api import integrated_plan
from ..preview_map import masks, normalize
from ..spatial import cost, fits
from .cases import COPPER, IRON, PLATES, SCIENCE, bounds, chambers, fixture, grove


def position(data):
    site, = integrated_plan(data)["placements"]
    return site["x"] + site["width"] / 2, site["y"] + site["height"] / 2


def sampling(size=256):
    """Chosen and best legal start for one bank. The best lies near the only patch, at the origin."""
    data = grove(size)
    free, clearing = masks(normalize(data["map"]), {})
    site, = integrated_plan(data)["placements"]
    w, h, half = site["width"], site["height"], size // 2

    def score(x, y):
        return cost((x, y), w, h, free, clearing, (0, 0), (0, 0), [((0, 0), 900)])

    starts = fits(free.rows, w, h)
    exhaustive = min(score(x, y) for y in range(-100, 81) for x in range(-100, 61)
                     if starts[y + half] >> (x + half) & 1)
    return score(site["x"], site["y"]), exhaustive


def turned():
    """A 25 x 84 space beside ore. The 39 x 19 bank fits only when turned a quarter."""
    data = fixture({"iron-plate": 900}, [], 128)
    data["map"].update(zones=[[-64, -64, -12, 64], [13, -64, 64, 64], [-12, 20, 13, 64]],
                       resources=[dict(name=IRON, x=0, y=30, amount=9000)])
    plan = integrated_plan(data)
    w, h = plan["districts"]["districts"][0]["size"]
    rows = masks(normalize(data["map"]), {})[0].rows
    return plan["placements"][0]["status"], any(fits(rows, w, h)), any(fits(rows, h, w))


def patches():
    """Nearer iron at x = -100 that cannot be used, or barely, against open iron at x = 160."""
    def chosen(**layers):
        data = fixture({"iron-plate": 900}, [(IRON, -100, 0), (IRON, 160, 0)], 512)
        data["map"].update(layers)
        plan = integrated_plan(data)
        return plan["status"], plan["placements"][0]["assigned_patch"]["anchor"], len(plan["warnings"])

    yield "covered by drills", chosen(structures=[
        dict(name="electric-mining-drill", box=[x, y, x + 3, y + 3])
        for x in range(-115, -85, 3) for y in range(-15, 15, 3)])
    yield "ringed by water", chosen(water_runs=[
        dict(x=-125, y=y, n=50) for y in range(-25, 25) if not -15 <= y < 15] + [
        dict(x=x, y=y, n=10) for y in range(-15, 15) for x in (-125, -85)])
    data = fixture({"iron-plate": 900}, [(IRON, 160, 0)], 512)
    for tile in data["map"]["resources"]:
        tile["amount"] = 10000
    data["map"]["resources"] += [dict(name=IRON, x=-60 + i, y=0, amount=91) for i in range(10)]
    patch = integrated_plan(data)["placements"][0]["assigned_patch"]
    yield "one minute of ore", (patch["anchor"], patch["stock"], "units at 900/min")


def main():
    for trees in (None, 4):
        point = position(grove(spacing=trees))
        print("dense" if trees else "bare", point, dist(point, (0, 0)))
    sparse = grove(512, 10)
    for size in (512, 4096):
        sparse["map"]["bounds"] = bounds(size)
        print("identical generated land, extent", size, position(sparse))
        print("no trees, extent", size, position(dict(grove(512), map=dict(grove(512)["map"], bounds=bounds(size)))))
    for size in (256, 1024, 4096):
        got, best = sampling(size)
        print("sample vs exhaustive (cost, y, x), map", size, got, best, f"{got[0] / best[0] - 1:.2%}")
    for shift in (0, 600):
        data = fixture({"electronic-circuit": 300}, [(IRON, -160 + shift, -65), (COPPER, -160 + shift, 65)], 2048)
        print("circuits, mines moved", shift, [(s["id"], s["x"], s["y"]) for s in integrated_plan(data)["placements"]])
    print("tall space (status, fits upright, fits turned)", turned())
    for name, result in patches():
        print("nearer patch", name, *result)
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
    data["production_request"].update(targets={"steel-plate": 180}, raw_limits={IRON: 900})
    d, = integrated_plan(data)["districts"]["districts"]
    print("stone steel 180", d["core_size"], [(m["machines"], m["direct"]) for m in d["modules"]])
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

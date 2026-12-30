"""Check layouts against the pass marks Harry approved on 2026-12-29. Planner behavior is unchanged."""
from copy import deepcopy
from math import dist

from ..api import integrated_plan
from ..extract import Mask
from ..preview_map import extent, masks, normalize
from ..spatial import ore_patches
from .cases import COPPER, IRON, PORTS, RECEIVER, bounds, cases, fixture, grove
from .score import beside, center, changes, eligible, inside, reference_sites, score

HAUL, SLACK, SHIFT, HOURS = 1.25, 10, 8, 10
FIXED = (100, 150)  # receiver for the moving circuit mines, deliberately away from (0,0)
# Lowest haul found by an offline search that keeps six tiles between new districts and ore.
# Same footprints and links as the preview. Replace an entry whenever a better layout is found.
BEST = {
    "separate": {"processing-1": (-120, -40), "processing-2": (-420, -40)},
    "competing": {"processing-1": (-20, -40), "processing-2": (-370, -40)},
    "stock": {"processing-1": (-180, -40)},
    "forest": {"processing-1": (-20, -40)},
    "distributed": {"processing-1": (65, -10), "processing-2": (-105, -10)},
    "central": {"processing-1": (33, -10), "processing-2": (-72, -10)},
    "protected": {"processing-1": (104, -16), "processing-2": (-149, -8), "science-1": (-149, -58)},
    "circuits": {"manufacturing-1": (-173, -10), "processing-1": (-174, 25), "processing-2": (-172, -38)},
    "mall": {"mall-1": (244, -20), "processing-1": (279, -10), "processing-2": (221, -10)},
    "science": {"processing-1": (370, -10), "processing-2": (221, -10), "science-1": (248, -26)},
    "established": {"processing-1": (-170, 66), "processing-2": (-189, -3), "science-1": (-183, 16)},
    "expansion": {"processing-1": (-172, 81), "processing-2": (-212, 21), "science-1": (-185, 16)},
}


def land(world):
    """Label connected land. Water and unseen tiles separate it. Structures and cliffs do not."""
    b = world["bounds"]
    x0, y0 = b["min_x"], b["min_y"]
    mask = Mask((x0, y0, b["max_x"], b["max_y"]))
    for kind in ("generated", "water"):
        for rect in world["terrain"]:
            if rect["kind"] == kind:
                mask.paint(extent(rect), kind == "generated")
    parent, rows = [], []

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i

    for bits in mask.rows:
        runs = []
        while bits:
            start = (bits & -bits).bit_length() - 1
            filled = bits + (1 << start)
            end = (filled & -filled).bit_length() - 1
            bits &= filled
            label = len(parent)
            parent.append(label)
            for left, right, other in rows[-1] if rows else ():
                if left < end and start < right:
                    parent[root(other)] = root(label)
            runs.append((start, end, label))
        rows.append(runs)

    def find(point):
        x, y = int(point[0] // 1) - x0, int(point[1] // 1) - y0
        if 0 <= y < len(rows):
            return next((root(label) for left, right, label in rows[y] if left <= x < right), None)

    return find


def sources(world, item, rate):
    """Patches not fully built over that last HOURS at this rate, else those with a minute of ore."""
    built = Mask([world["bounds"][k] for k in ("min_x", "min_y", "max_x", "max_y")])
    for rect in world["structures"]:
        if rect["kind"] != "reserved":
            built.paint(extent(rect), True)
    x0, y0 = built.bounds[:2]
    ore = {(r["x"], r["y"]) for r in world["resources"] if r["name"] == item}

    def uncovered(patch):
        stack = [tuple(patch["anchor"])]
        seen = set(stack)
        while stack:
            x, y = stack.pop()
            if not built.rows[y - y0] >> (x - x0) & 1:
                return True
            near = {(x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)} & ore - seen
            seen |= near
            stack.extend(near)
        return False

    result = [p for p in ore_patches(world["resources"], {item})[item] if uncovered(p)]
    lasting = [p for p in result if p["stock"] is None or p["stock"] >= rate * 60 * HOURS]
    return lasting or eligible(result, rate)


def arrange(data, plan, spots):
    """Move districts to given top-left tiles and claim the nearest suitable patch."""
    world, result = normalize(data["map"]), deepcopy(plan)
    rates = {l["to"]: (l["item"], l["rate"]) for l in plan["districts"]["links"] if l["from"] == "supply"}
    for site in reference_sites(result):
        site["x"], site["y"] = spots[site["id"]]
        if site["id"] in rates:
            options = sources(world, *rates[site["id"]])
            site["assigned_patch"] = min(options, key=lambda p: dist(center(site), (p["x"], p["y"])))
    return result


def check(data, plan, best=None, ports=None, sinks=None):
    """Return the scores, each pass mark (None if not applicable) and ore-life warnings."""
    ports, sinks = ports or {}, sinks or {}
    world, options = normalize(data["map"]), data.get("options", {})
    row = score(data, plan, ports=ports, sinks=sinks)
    sites = {s["id"]: s for s in plan["placements"] if s["status"] == "placed"}
    links, find = plan["districts"]["links"], land(world)
    marked = [extent(r) for r in options.get("reuse_sites", [])]
    ore, near, route, warnings = [], [], [], []

    def point(key, item, site):
        if key == "supply":
            return site.get("assigned_patch", {}).get("anchor")
        return center(sites[key]) if key in sites else (ports if key == "existing" else sinks).get(item)

    for link in links:
        src, dst, item, rate = (link[k] for k in ("from", "to", "item", "rate"))
        if dst == "target" and item not in sinks:
            continue
        ends = [point(src, item, sites.get(dst, {})), point(dst, item, {})]
        if None not in ends:
            a, b = map(find, ends)
            route.append(a is not None and a == b)
        if src != "supply" or dst not in sites:
            continue
        site, pool = sites[dst], sources(world, item, rate)
        claim = site.get("assigned_patch", {})
        middle = center(site)
        reach = {tuple(p["anchor"]): dist(middle, (p["x"], p["y"])) for p in pool}
        mine = reach.get(tuple(claim.get("anchor", ())))
        ore.append(mine is not None and claim["name"] == item and mine <= min(reach.values()) + 1e-8)
        stock = claim.get("stock")
        if stock is None:
            warnings.append(f"{dst}: ore amount unknown")
        elif stock < rate * 60 * HOURS:
            warnings.append(f"{dst}: ore lasts {stock / rate / 60:.2g} h")
        customers = [l for l in links if l["from"] == dst and (l["to"] != "target" or l["item"] in sinks)]
        if not customers and not any(inside(extent(site), r) for r in marked):
            free, _ = masks(world, options)
            for other in sites.values():
                if other is not site:
                    free.paint(extent(other))
            w, h = site["width"], site["height"]
            spots = [beside(free, dict(width=a, height=b), pool) for a, b in {(w, h), (h, w)}] if pool else []
            if not any(spots):
                near.append(False)
                continue
            closest = min(dist(center(spot), (p["x"], p["y"])) for spot in spots if spot for p in pool)
            near.append(bool(reach) and min(reach.values()) <= closest + SLACK)
    haul = None
    if best is not None:
        limit = score(data, best, ports=ports, sinks=sinks)["total"]
        haul = row["total"] is not None and row["total"] <= HAUL * limit + 1e-6
    marks = dict(placed=row["status"] == "complete" and row["placed"] == row["requested"],
                 protected=not row["protected"] and not row["collisions"],
                 idle=all(row["used"].get(k, 0) >= v for k, v in row["idle"].items()),
                 ore=all(ore), near_ore=all(near) if near else None,
                 land=all(route) if route else None, haul=haul)
    return row, marks, warnings


def failed(marks):
    return [name for name, ok in marks.items() if ok is False]


def suite():
    """Yield each complete case with its plan, best known layout and scorer-only locations."""
    for name, data, reason in cases():
        if name in BEST:
            plan = integrated_plan(data)
            known = dict(ports=PORTS if name in ("established", "expansion") else None,
                         sinks=RECEIVER if name in ("central", "distributed") else None)
            yield name, data, plan, arrange(data, plan, BEST[name]), known


def shift(name):
    """Largest center move when an unbuilt plan is recalculated for 50% more output."""
    data = next(d for n, d, _ in cases() if n == name)
    before = integrated_plan(data)
    request = data["production_request"]
    for key in ("targets", "raw_limits"):
        request[key] = {item: rate * 1.5 for item, rate in request[key].items()}
    after = integrated_plan(data)
    return after["status"], changes(before, after)


def stable():
    """Unseen padding and freely removable trees must not move the smelter."""
    def spot(data):
        site, = integrated_plan(data)["placements"]
        return site["x"], site["y"], site["orientation"], site["assigned_patch"]["anchor"]

    padded = grove(512, 10)
    small = spot(padded)
    padded["map"]["bounds"] = bounds(4096)
    return dict(padding=small == spot(padded), trees=spot(grove()) == spot(grove(spacing=4)))


def translated(dx=0, dy=0, receiver=None):
    """Circuits on open land with both mines moved. The receiver, if any, stays put."""
    data = fixture({"electronic-circuit": 300}, [(IRON, -160 + dx, -65 + dy), (COPPER, -160 + dx, 65 + dy)], 2048)
    if receiver:
        data["options"]["destinations"] = {"electronic-circuit": dict(x=receiver[0], y=receiver[1])}
    plan = integrated_plan(data)
    best = arrange(data, plan, {k: (x + dx, y + dy) for k, (x, y) in BEST["circuits"].items()})
    return data, plan, score(data, plan)["total"], HAUL * score(data, best)["total"]


def marked():
    """Yield the two cases with a declared receiver again, now telling the planner about it."""
    for name in ("distributed", "central"):
        data = next(d for n, d, _ in cases() if n == name)
        data["options"]["destinations"] = {item: dict(x=x, y=y) for item, (x, y) in RECEIVER.items()}
        plan = integrated_plan(data)
        yield name, data, plan, arrange(data, plan, BEST[name]), dict(sinks=RECEIVER)


def examples():
    """Fixed layouts with a known verdict. Yield name, checks that must fail, and check() inputs."""
    circuits = {"electronic-circuit": 300}

    def mines(dx=0):
        return fixture(circuits, [(IRON, -160 + dx, -65), (COPPER, -160 + dx, 65)], 2048)

    best = BEST["circuits"]
    data = mines()
    plan = integrated_plan(data)
    known = arrange(data, plan, best)
    yield "circuits by the ore", [], (data, known, known)
    yield "whole factory in a far corner", ["haul"], (data, arrange(data, plan, {
        "manufacturing-1": (200, 200), "processing-1": (165, 200), "processing-2": (200, 175)}), known)
    data = mines(600)
    plan = integrated_plan(data)
    yield "factory at the origin, mines 600 tiles east", ["haul"], (data, arrange(data, plan, {
        "manufacturing-1": (-12, -18), "processing-1": (205, 10), "processing-2": (207, -34)}),
        arrange(data, plan, {k: (x + 600, y) for k, (x, y) in best.items()}))
    data = mines()
    data["map"]["water_runs"] = [dict(x=-1024, y=y, n=2048) for y in range(45, 49)]
    yield "copper across a lake", ["land"], (data, known, known)

    data = fixture({"iron-plate": 900}, [(IRON, 160, 0)], 512)
    for tile in data["map"]["resources"]:
        tile["amount"] = 10000
    data["map"]["resources"] += [dict(name=IRON, x=-60 + i, y=0, amount=91) for i in range(10)]
    plan = integrated_plan(data)
    good = arrange(data, plan, {"processing-1": (155, 21)})
    yield "beside nine million ore", [], (data, good, good)
    bad = arrange(data, plan, {"processing-1": (-74, 2)})
    bad["placements"][0]["assigned_patch"] = next(
        p for p in ore_patches(normalize(data["map"])["resources"], {IRON})[IRON] if p["stock"] == 910)
    yield "beside one minute of ore", ["ore", "near_ore"], (data, bad, good)

    data = fixture({"iron-plate": 900}, [(IRON, -100, 0), (IRON, 160, 0)], 512)
    data["map"]["structures"] = [dict(name="electric-mining-drill", box=[x, y, x + 3, y + 3])
                                 for x in range(-115, -85, 3) for y in range(-15, 15, 3)]
    plan = integrated_plan(data)
    bad = arrange(data, plan, {"processing-1": (-120, 26)})
    bad["placements"][0]["assigned_patch"] = next(
        p for p in ore_patches(normalize(data["map"])["resources"], {IRON})[IRON] if p["x"] < 0)
    yield "patch already covered by drills", ["ore", "near_ore"], (
        data, bad, arrange(data, plan, {"processing-1": (140, 21)}))

    data = grove(spacing=4)
    strip = arrange(data, integrated_plan(data), BEST["forest"])
    yield "cleared feed strip in a forest", [], (data, strip, strip)
    data = next(d for n, d, _ in cases() if n == "central")
    bank = arrange(data, integrated_plan(data), BEST["central"])
    yield "player-marked central bank", [], (data, bank, bank)


def main():
    def show(name, row, marks, best):
        old = row["baseline"] and f"{row['total'] / row['baseline']:.0%}"
        ratio = best and row["total"] and f"{row['total'] / best:.0%}"
        print(f"{name:45} haul {row['total'] or 0:9,.0f}  of best {ratio or '-':>5}  of beside-ore {old or '-':>5}"
              f"  room {row['room']}/{row['placed']}  {'fails ' + ', '.join(failed(marks)) if failed(marks) else 'passes'}")

    print("Current planner")
    lives = 0
    for name, data, plan, best, known in suite():
        row, marks, warnings = check(data, plan, best, **known)
        lives += bool(warnings)
        show(name, row, marks, score(data, best, **known)["total"])
    print(f"Ore-life warnings on {lives} cases\n\nExamples with a known verdict")
    for name, expected, (data, plan, best) in examples():
        show(name, *check(data, plan, best)[:2], score(data, best)["total"])
    print("\nUnbuilt plan at +50% demand")
    for name in BEST:
        status, moved = shift(name)
        print(f"{name:12} {status:9} resized {moved['resized']}/{moved['matched']}  largest move {moved['max_tiles']:.2f}"
              f"  {'passes' if moved['max_tiles'] <= SHIFT and not moved['removed'] else 'fails'}")
    print("\nUnaffected by", stable())
    print("\nCircuits as the mines move, final leg scored separately")
    for receiver in (None, FIXED):
        for dx, dy in ((0, 0), (600, 0), (0, 300)):
            _, plan, chain, limit = translated(dx, dy, receiver)
            leg = plan["destinations"][0]["haul"]
            print(f"mines +{dx},+{dy}  receiver {receiver or 'unmarked'}  chain {chain:9,.0f}  limit {limit:9,.0f}"
                  f"  {'passes' if chain <= limit else 'fails'}  final leg {'-' if leg is None else format(leg, ',.0f')}  "
                  f"{[(s['id'], s['x'], s['y']) for s in plan['placements']]}")
    print("\nDeclared receiver also marked for the planner")
    for name, data, plan, best, known in marked():
        row, marks, _ = check(data, plan, best, **known)
        show(name, row, marks, score(data, best, **known)["total"])


if __name__ == "__main__":
    main()

"""Deterministic assisted placement of estimated district rectangles."""
from collections import defaultdict
from math import ceil, dist, fsum, inf

from experimental.districts.planner import ACCESS, WEIGHTS

from .entities import bank_mismatch
from .model import overlaps
from .preview_map import extent, masks, protected_box
from .recipes import BUILT_IN, RAW

BUFFER = 8
SAMPLE_ROWS = 96
ORE_SLACK = 10
REFINE_STEPS = 32
REFINE_STARTS = 4


def fits(rows, width, height):
    """One bit per legal top-left tile. Intersect adjacent runs by doubling their span."""
    span = 1
    while span < height:
        delta = min(span, height - span)
        rows = [a & b for a, b in zip(rows, rows[delta:])]
        span += delta
    span = 1
    while span < width:
        delta = min(span, width - span)
        rows = [row & (row >> delta) for row in rows]
        span += delta
    return rows


def legal_starts(free, width, height, options):
    """Try each preference tier across both orientations before falling back to open land."""
    x0, y0, x1, y1 = free.bounds
    shapes = [(width, height)]
    if width != height:
        shapes.append((height, width))
    starts = {shape: fits(free.rows, *shape) for shape in shapes}
    for tier in ("reuse_sites", "expansion_sites", None):
        windows = options.get(tier, []) if tier else [None]
        if not windows:
            continue
        legal = {}
        for (w, h), rows in starts.items():
            allowed = [0] * len(rows)
            for rect in windows:
                x, y, r, b = extent(rect) if rect else free.bounds
                left, top = max(x, x0), max(y, y0)
                right, bottom = min(r, x1) - w, min(b, y1) - h
                if right < left or bottom < top:
                    continue
                band = ((1 << (right - left + 1)) - 1) << (left - x0)
                for j in range(top - y0, bottom - y0 + 1):
                    allowed[j] |= rows[j] & band
            if any(allowed):
                legal[w, h] = allowed
        if legal:
            return legal, tier
    return {}, None


def nearest(rows, aim):
    """Nearest legal starts to a fractional top-left. Only two columns per row can win."""
    a, b = aim
    width = max(map(int.bit_length, rows))
    split = (1 << max(0, min(width, ceil(a)))) - 1
    closest, points = inf, set()
    for y, bits in enumerate(rows):
        if not bits or abs(y - b) > closest:
            continue
        lo, hi = bits & split, bits & ~split
        for bit in (lo, hi & -hi):
            if bit:
                x = bit.bit_length() - 1
                distance = dist((x, y), aim)
                if distance < closest:
                    closest, points = distance, set()
                if distance == closest:
                    points.add((x, y))
    return closest, points


def candidates(rows, aims):
    """Keep sampled room edges and both sides of each anchor, including narrow gaps."""
    valid = [j for j, bits in enumerate(rows) if bits]
    sample = set(valid[::ceil(len(valid) / SAMPLE_ROWS)])
    sample.add(valid[-1])
    for _, y in aims:
        sample.add(min(valid, key=lambda j: abs(j - y)))
    width = max(map(int.bit_length, rows))
    columns = [(1 << max(0, min(width, round(x)))) - 1 for x, _ in aims] or [0]
    found = set()
    for j in sample:
        bits = rows[j]
        inset = bits & (bits >> BUFFER) & (bits << BUFFER)
        if inset:
            found.add(((inset & -inset).bit_length() - 1, j))
            found.add((inset.bit_length() - 1, j))
        for side in (part for c in columns for part in (bits & c, bits & ~c)):
            if side:
                found.add(((side & -side).bit_length() - 1, j))
                found.add((side.bit_length() - 1, j))
    return found


def select_site(free, clearing, size, options, focus, center, links, ore, unmarked):
    """Rank legal seeds, then descend locally without releasing another district."""
    legal, tier = legal_starts(free, *size, options)
    if not legal:
        return None
    x0, y0 = free.bounds[:2]
    seeds_by_shape = {}
    closest = inf
    for (w, h), rows in legal.items():
        def offset(point):
            return point[0] - x0 - w / 2, point[1] - y0 - h / 2

        anchors = [offset(p) for p in ore]
        aims = [offset(p) for p, _ in links]
        if focus:
            aims.append(offset(focus))
        seeds = candidates(rows, aims)
        for aim in anchors:
            distance, points = nearest(rows, aim)
            # An unmarked bank follows the supply cluster already selected by seeds().
            # A smaller patch can be closer solely because its footprint is smaller.
            if aim in aims:
                closest = min(closest, distance)
            seeds.update(points)
        for aim in set(aims):
            if aim not in anchors:
                seeds.update(nearest(rows, aim)[1])
        seeds_by_shape[w, h] = seeds, [a for a in anchors if a in aims]

    best = None
    for (w, h), rows in legal.items():
        seeds, anchors = seeds_by_shape[w, h]
        scores = {}

        def rank(point):
            if point not in scores:
                x, y = point
                if (unmarked and tier != "reuse_sites" and anchors
                        and min(dist(point, a) for a in anchors) > closest + ORE_SLACK):
                    scores[point] = (inf, y, x)
                else:
                    scores[point] = cost((x0 + x, y0 + y), w, h, free, clearing, focus, center, links)
            return scores[point]

        for start in sorted(seeds, key=rank)[:REFINE_STARTS]:
            if rank(start)[0] == inf:
                break
            point = start
            for _ in range(REFINE_STEPS):
                x, y = point
                nearby = [(i, j) for j in range(max(0, y - 1), min(len(rows), y + 2))
                          for i in range(max(0, x - 1), x + 2) if rows[j] >> i & 1]
                step = min(nearby, key=rank)
                if step == point:
                    break
                point = step
            value, y, x = rank(point)
            trial = value, int(w != size[0]), y, x, w, h
            if best is None or trial < best:
                best = trial
    _, rotation, y, x, w, h = best
    return x, y, w, h, rotation * 90


def coverage(mask, box):
    x0, y0, x1, y1 = mask.bounds
    x, y, r, b = box
    left, right = max(x, x0), min(r, x1)
    bits = ((1 << (right - left)) - 1) << (left - x0)
    return sum((row & bits).bit_count() for row in mask.rows[max(y, y0) - y0:min(b, y1) - y0])


def cost(point, width, height, free, clearing, focus, center, targets=()):
    x, y = point
    x0, y0, x1, y1 = free.bounds
    diagonal = dist((x0, y0), (x1, y1))
    middle = (x + width / 2, y + height / 2)
    room = coverage(free, (x - BUFFER, y - BUFFER, x + width + BUFFER, y + height + BUFFER))
    area = width * height
    collar = (width + 2 * BUFFER) * (height + 2 * BUFFER) - area
    rate = sum(rate for _, rate in targets)
    # Score each located leg. Nothing located means no pull, not a pull toward (0,0).
    logistics = haul(middle, targets) / rate if rate else dist(middle, focus) if focus else 0
    penalties = {
        "construction": coverage(clearing, (x, y, x + width, y + height)) / area,
        "logistics": logistics / diagonal,
        "space": dist(middle, center) / diagonal if center else 0,
        "expandability": 1 - (room - area) / collar,
    }
    return sum(weight * penalties[key] for key, weight in WEIGHTS.items()), y, x


def average(points, default):
    total = sum(weight for _, weight in points)
    if not total:
        return default
    return tuple(sum(point[i] * weight for point, weight in points) / total for i in (0, 1))


def haul(point, targets):
    return sum(rate * dist(point, end) for end, rate in targets)


def ore_patches(resources, names):
    """Four-connected components of normalized tiles, with stock independent of area."""
    tiles = defaultdict(dict)
    for row in resources:
        if row["name"] in names and (row["amount"] is None or row["amount"] > 0):
            tiles[row["name"]][row["x"], row["y"]] = row["amount"]
    patches = defaultdict(list)
    for name, remaining in tiles.items():
        while remaining:
            start, amount = remaining.popitem()
            anchor = start
            stack, amounts = [start], [amount]
            sx = sy = 0
            while stack:
                x, y = stack.pop()
                anchor = min(anchor, (x, y))
                sx += x
                sy += y
                for tile in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if tile in remaining:
                        stack.append(tile)
                        amounts.append(remaining.pop(tile))
            n = len(amounts)
            patches[name].append(dict(name=name, x=sx / n + 0.5, y=sy / n + 0.5, tiles=n,
                                      anchor=list(anchor), stock=None if None in amounts else fsum(amounts)))
    return patches


def shortage(patch, rate):
    # Stock can rule out even one minute of demand, but cannot establish mining throughput.
    return max(0, rate - patch["stock"]) if patch["stock"] is not None else 0


def choose_patch(patches, rate, targets, center, site=None):
    # One provisional source per supply link.
    def rank(patch):
        point = patch["x"], patch["y"]
        links = targets + [(point, rate)]
        focus = site or average(links, center)
        return shortage(patch, rate), haul(focus, links), dist(point, center), point, patch["anchor"]

    return min(patches, key=rank)


def marks(options):
    return {item: (p["x"], p["y"]) for item, p in options.get("destinations", {}).items()}


def groups(result):
    """Map each district to the set it is connected to by links, directly or through others."""
    near = {d["id"]: {d["id"]} for d in result["districts"]}
    for link in result["links"]:
        a, b = near.get(link["from"]), near.get(link["to"])
        if a is not None and b is not None and a is not b:
            a |= b
            for key in b:
                near[key] = a
    return near


def seeds(result, sources, destinations):
    """One provisional position per connected group, from located ore and marked destinations only.

    Try each deposit and destination as a hub, feeding the group from the nearest deposit of each ore.
    The rate-weighted center of the cheapest hub's links stands in for districts not yet placed.
    Equal hubs prefer more known stock, then world order.
    """
    points = {}
    for group in {min(g): g for g in groups(result).values()}.values():
        ends, inputs = [], []
        for link in result["links"]:
            if link["from"] in group and link["to"] == "target" and link["item"] in destinations:
                ends.append((destinations[link["item"]], link["rate"]))
            elif link["from"] == "supply" and link["item"] in RAW and link["to"] in group and sources[link["to"]]:
                inputs.append(link)
        best = None
        hubs = {p for p, _ in ends} | {(p["x"], p["y"]) for link in inputs for p in sources[link["to"]]}
        for hub in sorted(hubs):
            chosen = [(min(sources[link["to"]], key=lambda p: (
                shortage(p, link["rate"]), dist((p["x"], p["y"]), hub), p["anchor"])), link["rate"]) for link in inputs]
            fixed = ends + [((p["x"], p["y"]), rate) for p, rate in chosen]
            point = average(fixed, hub)
            rank = round(haul(point, fixed), 6), -sum(p["stock"] or 0 for p, _ in chosen)
            if best is None or rank < best[0]:
                best = rank, point
        if best:
            points.update(dict.fromkeys(group, best[1]))
    return points


def destination_report(result, placements, destinations):
    """Each target's incoming legs, or what its chain was placed by when it has no destination."""
    sites = {p["id"]: p for p in placements if p["status"] == "placed"}
    near, rows = groups(result), {}
    for link in result["links"]:
        if link["to"] == "target":
            rows.setdefault(link["item"], []).append(link)
    report = []
    for item, links in rows.items():
        end, legs = destinations.get(item), []
        for link in links:
            site = sites.get(link["from"])
            tiles = dist(middle_of(site), end) if site and end else None
            legs.append({"from": link["from"], "rate": link["rate"], "tiles": tiles})
        group = set().union(*(near.get(link["from"], ()) for link in links))
        ore = any("assigned_patch" in sites.get(key, {}) for key in group)
        basis = ("marked" if end else "existing" if all(link["from"] == "existing" for link in links)
                 else "supply" if ore else "none")
        known = end and all(leg["tiles"] is not None for leg in legs)
        report.append(dict(item=item, x=end[0] if end else None, y=end[1] if end else None, basis=basis,
                           legs=legs, haul=fsum(leg["rate"] * leg["tiles"] for leg in legs) if known else None))
    return report


def middle_of(site):
    return site["x"] + site["width"] / 2, site["y"] + site["height"] / 2


def located_haul(result, placements, destinations):
    """Total over legs with two known ends. Compare only layouts that place the same districts."""
    sites = {p["id"]: p for p in placements if p["status"] == "placed"}
    total = 0
    for link in result["links"]:
        start, end = sites.get(link["from"]), sites.get(link["to"])
        if link["from"] == "supply" and link["item"] in RAW:
            patch = (end or {}).get("assigned_patch")
            a = patch and (patch["x"], patch["y"])
        else:
            a = start and middle_of(start)
        b = destinations.get(link["item"]) if link["to"] == "target" else end and middle_of(end)
        if a and b:
            total += link["rate"] * dist(a, b)
    return total


def preferred_sites(placements, options):
    """A lower-haul replay must also keep each district's preferred tier."""
    preferred = {}
    for site in placements:
        if site["status"] == "placed":
            x, y, r, b = extent(site)
            for priority, tier in enumerate(("expansion_sites", "reuse_sites"), 1):
                for rect in options.get(tier, []):
                    left, top, right, bottom = extent(rect)
                    if left <= x and top <= y and r <= right and b <= bottom:
                        preferred[site["id"]] = priority
    return preferred


class PlacementError(ValueError):
    """Reject the whole edit so the caller can keep the preceding legal plan."""


def footprint(d, products, game=BUILT_IN):
    """Single in/out banks from the existing catalog audit, long axis horizontal.

    Keep the district calculation intact. Composite or growth layouts remain estimates.
    """
    if "catalog" in d:     # already matched by layouts.py
        return d
    modules = d["modules"]
    if not all(m["machine"] == "stone-furnace" and m["machines"] == 48
               and m["built_modules"] == 1 and not m["reserved_modules"] for m in modules):
        return d
    steps = {step for m in modules for step in m["steps"]}
    if len(modules) == 1 and steps in ({"iron-plate"}, {"copper-plate"}):
        index, depth, product, rate = 0, 11, next(iter(steps)), 900
    elif len(modules) == 2 and steps == {"iron-plate", "steel-plate"}:
        index, depth, product, rate = 4, 18, "steel-plate", 180
    else:
        return d

    # District flows are rounded for display. Check exact production before matching.
    if any(products[step]["operating"] != (180 if step == "steel-plate" else 900) for step in steps) or bank_mismatch(steps, game):
        return d

    def matches(rows, item, amount):
        return (len(rows) == 1 and rows[0]["item"] == item and rows[0]["rate"] == amount
                and rows[0]["medium"] == "belt" and rows[0]["belts"] == 1)

    ore = "copper-ore" if product == "copper-plate" else "iron-ore"
    if not matches(d["inputs"], ore, 900) or not matches(d["outputs"], product, rate):
        return d
    return dict(d, size=[55 + 2 * ACCESS, depth + 2 * ACCESS],
                catalog=dict(index=index, core=[55, depth], access=ACCESS))


def obstruction(world, options, placements, box):
    for site in placements:
        if site.get("status") == "placed" and overlaps(box, extent(site)):
            return f"overlaps {site['id']} or its access space"
    if any(overlaps(box, extent(r)) for r in options.get("reserved", [])):
        return "reserved land"
    for rect in world["structures"]:
        if overlaps(box, protected_box(rect)):
            return f"protected {rect['kind']} or its clearance"
    for rect in world["terrain"]:
        if overlaps(box, extent(rect)):
            if rect["kind"] == "water":
                return "water"
            if rect["kind"] == "cliff" and not options.get("allow_cliff_removal"):
                return "cliff removal needs consent"
    x, y, r, b = box
    if any(x <= p["x"] < r and y <= p["y"] < b for p in world["resources"]):
        return "resource deposit"
    return "unscanned terrain"


def fixed_site(point, d, free, world, options, placements):
    x, y, angle = point["x"], point["y"], point["orientation"]
    w, h = d["size"][::-1] if angle else d["size"]
    box = x, y, x + w, y + h
    left, top, right, bottom = free.bounds
    if not (left <= x and top <= y and x + w <= right and y + h <= bottom):
        raise PlacementError(f"{d['id']}: footprint extends outside map bounds.")
    if coverage(free, box) != w * h:
        raise PlacementError(f"{d['id']}: {obstruction(world, options, placements, box)}.")
    return x, y, w, h, angle


def place(world, result, options, products, game=BUILT_IN):
    districts = [footprint(d, products, game) for d in result["districts"]]
    fixed, ore = options.get("fixed", {}), options.get("ore", {})
    supplies = {link["to"]: link["item"] for link in result["links"]
                if link["from"] == "supply" and link["item"] in RAW}
    patches = ore_patches(world["resources"], set(supplies.values()))
    sources = {key: patches[name] for key, name in supplies.items()}
    missing = (fixed.keys() | ore.keys()) - {d["id"] for d in districts}
    if missing:
        raise PlacementError(f"Unmatched districts: {', '.join(sorted(missing))}.")
    for key, anchor in ore.items():
        sources[key] = [p for p in sources.get(key, []) if p["anchor"] == anchor]
        if not sources[key]:
            raise PlacementError(f"{key}: no matching ore source at {anchor}.")
    destinations = marks(options)
    start = seeds(result, sources, destinations)
    order = sorted(districts, key=lambda d: (-d["size"][0] * d["size"][1], d["id"]))

    def attempt(order, estimates):
        # Fixed sites always consume their full rectangle before automatic work.
        ordered = sorted(order, key=lambda d: d["id"] not in fixed)
        sites = layout(world, result, options, sources, estimates, ordered)
        for site in sites:
            if site["id"] in supplies:
                site["patches"] = patches[supplies[site["id"]]]
        return sites

    placements = attempt(order, start)
    failed = {p["id"] for p in placements if p["status"] != "placed"}
    if failed:
        # At most two other orders. Never trade a legal partial for fewer sites.
        tried = {tuple(d["id"] for d in order)}
        for trial in (sorted(order, key=lambda d: d["id"] not in failed), order[::-1]):
            ids = tuple(d["id"] for d in trial)
            if ids in tried:
                continue
            tried.add(ids)
            candidate = attempt(trial, start)
            lost = {p["id"] for p in candidate if p["status"] != "placed"}
            if len(lost) < len(failed):
                placements, order, failed = candidate, trial, lost
                if not failed:
                    break
    # Linked districts placed later were only estimated. Replay once with their
    # preliminary positions, and keep that only if it loses no site and shortens the haul.
    positions = {p["id"]: middle_of(p) for p in placements if p["status"] == "placed"}
    if len(fixed) < len(districts) and any(
            link["from"] in positions and link["to"] in positions for link in result["links"]):
        revised = attempt(order, {**start, **positions})
        priorities = preferred_sites(revised, options)
        if ({p["id"] for p in revised if p["status"] == "placed"} >= positions.keys()
                and all(priorities.get(key, 0) >= tier for key, tier in preferred_sites(placements, options).items())
                and located_haul(result, revised, destinations)
                < located_haul(result, placements, destinations) - 1e-6):
            return revised
    return placements


def layout(world, result, options, sources, estimates, order):
    free, clearing = masks(world, options)
    x0, y0, x1, y1 = free.bounds
    destinations = marks(options)
    positions, placements = {}, []
    for d in order:
        key, (width, height) = d["id"], d["size"]
        item = dict(id=key, x=None, y=None, width=None, height=None, footprint_source="estimate")
        if "catalog" in d:
            item.update(footprint_source="catalog", catalog=d["catalog"])
        elif "schematic" in d:
            item.update(footprint_source="schematic", schematic=d["schematic"])
        fixed = options.get("fixed", {}).get(key)
        patches = sources.get(key, [])
        placements.append(item)
        if not fixed and (min(width, height) > min(x1 - x0, y1 - y0)
                or max(width, height) > max(x1 - x0, y1 - y0) or not any(free.rows)):
            item.update(status="blocked", reason="No available land or footprint exceeds map bounds.")
            continue
        # Before the first site there is no group to stay close to.
        center = average([(point, 1) for point in positions.values()], None)
        targets, inputs, near = [], [], []
        for link in result["links"]:
            if key in (link["from"], link["to"]):
                other = link["from"] if key == link["to"] else link["to"]
                if other == "supply":
                    if link["item"] in RAW:
                        inputs.append(link)
                    continue
                if other == "target":
                    point, what = destinations.get(link["item"]), f"the marked {link['item']} destination"
                elif other in positions:
                    point, what = positions[other], "linked districts"
                else:
                    point, what = estimates.get(other), "the supply of linked districts"
                if point is not None:
                    targets.append((point, link["rate"]))
                    near.append(what)
        near = sorted(dict.fromkeys(near), key=lambda what: "destination" not in what)
        pull = f"Near {' and '.join(filter(None, (', '.join(near[:-1]), near[-1])))}." if near else ""
        reason = pull or "No located ore or destination. Any open site is equal."
        supplies, ore = [], []
        for link in inputs:
            name, rate = link["item"], link["rate"]
            if not patches:
                reason = "No matching ore patch mapped. Supply unverified."
                continue
            patch = choose_patch(patches, rate, targets, center or estimates[key])
            supplies.append(((patch["x"], patch["y"]), rate))
            ore.extend((p["x"], p["y"]) for p in patches if shortage(p, rate) == shortage(patch, rate))
        links = targets + supplies
        focus = average(links, center)
        site = (fixed_site(fixed, d, free, world, options, placements) if fixed else
                select_site(free, clearing, d["size"], options, focus, center, links, ore, not targets))
        if not site:
            item.update(status="unplaced", reason=f"No clear {width} × {height} site in either orientation "
                        "with current districts and protections.")
            continue
        x, y, width, height, orientation = site
        positions[key] = (x + width / 2, y + height / 2)
        # Recheck at the actual site, since protected land or reuse can move it.
        for link in inputs:
            name, rate = link["item"], link["rate"]
            if patches:
                patch = choose_patch(patches, rate, targets, center or estimates[key], positions[key])
                item["assigned_patch"] = patch
                how = "manually" if key in options.get("ore", {}) else "by stock and rate × distance"
                reason = f"{name} at {patch['anchor']} selected {how}. Mining throughput unverified."
                if pull:
                    reason += " " + pull
                demand = next(row["rate"] for row in d["inputs"] if row["item"] == name)
                if patch["stock"] is None:
                    item["stock_warning"] = "Ore stock unknown."
                elif patch["stock"] < demand:
                    item["stock_warning"] = "Stock below one minute of demand."
                if "stock_warning" in item:
                    reason += " " + item["stock_warning"]
        if fixed:
            reason = "Position held. " + (reason if inputs else "Routes unverified.")
        item.update(status="placed", x=x, y=y, width=width, height=height, orientation=orientation, reason=reason)
        free.paint(extent(item))
    return placements

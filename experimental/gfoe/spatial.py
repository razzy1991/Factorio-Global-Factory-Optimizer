"""Deterministic assisted placement of estimated district rectangles."""
from collections import defaultdict
from math import dist, fsum

from experimental.districts.planner import WEIGHTS

from .preview_map import extent, masks

BUFFER = 8
SAMPLE_ROWS = 96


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


def candidates(free, width, height, options, focus, goals=()):
    """Sample legal starts, always including rows and columns beside the focus and any marked goals."""
    x0, y0, x1, y1 = free.bounds
    starts = fits(free.rows, width, height)
    aims = [aim for aim in (focus, *goals) if aim]
    # Search every eligible row for a fit before sampling sites to score.
    for windows in (options.get("reuse_sites", []), options.get("expansion_sites", []), [None]):
        found = set()
        for rect in windows:
            x, y, r, b = extent(rect) if rect else free.bounds
            left, top = max(x, x0), max(y, y0)
            right, bottom = min(r, x1) - width, min(b, y1) - height
            if right < left or bottom < top:
                continue
            band = ((1 << (right - left + 1)) - 1) << (left - x0)
            valid = [j for j in range(top, bottom + 1) if starts[j - y0] & band]
            if not valid:
                continue
            near = [min(valid, key=lambda j: abs(j + height / 2 - aim[1])) for aim in aims] or valid[:1]
            columns = [(1 << max(0, min(x1 - x0, round(aim[0] - width / 2) - x0))) - 1 for aim in aims] or [0]
            sample = valid[::max(1, (len(valid) + SAMPLE_ROWS - 1) // SAMPLE_ROWS)]
            for j in [*sample, *near, valid[-1]]:
                bits = starts[j - y0] & band
                inset = bits & (bits >> BUFFER) & (bits << BUFFER)
                if inset:
                    found.add((x0 + (inset & -inset).bit_length() - 1, j))
                    found.add((x0 + inset.bit_length() - 1, j))
                for side in (part for c in columns for part in (bits & c, bits & ~c)):
                    if side:
                        found.add((x0 + (side & -side).bit_length() - 1, j))
                        found.add((x0 + side.bit_length() - 1, j))
        if found:
            return found
    return set()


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


def seeds(result, patches, destinations):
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
            elif link["from"] == "supply" and link["to"] in group and patches[link["item"]]:
                inputs.append(link)
        best = None
        hubs = {p for p, _ in ends} | {(p["x"], p["y"]) for link in inputs for p in patches[link["item"]]}
        for hub in sorted(hubs):
            chosen = [(min(patches[link["item"]], key=lambda p: (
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
        if link["from"] == "supply":
            patch = (end or {}).get("assigned_patch")
            a = patch and (patch["x"], patch["y"])
        else:
            a = start and middle_of(start)
        b = destinations.get(link["item"]) if link["to"] == "target" else end and middle_of(end)
        if a and b:
            total += link["rate"] * dist(a, b)
    return total


def place(world, result, options):
    supplies = {link["item"] for link in result["links"] if link["from"] == "supply"}
    patches = ore_patches(world["resources"], supplies)
    destinations = marks(options)
    start = seeds(result, patches, destinations)
    placements = layout(world, result, options, patches, start)
    # Linked districts placed later were only estimated. Replay once with their
    # preliminary positions, and keep that only if it loses no site and shortens the haul.
    positions = {p["id"]: middle_of(p) for p in placements if p["status"] == "placed"}
    if any(link["from"] in positions and link["to"] in positions for link in result["links"]):
        revised = layout(world, result, options, patches, {**start, **positions})
        if ({p["id"] for p in revised if p["status"] == "placed"} >= positions.keys()
                and located_haul(result, revised, destinations)
                < located_haul(result, placements, destinations) - 1e-6):
            return revised
    return placements


def layout(world, result, options, patches, estimates):
    free, clearing = masks(world, options)
    x0, y0, x1, y1 = free.bounds
    destinations = marks(options)
    positions, placements = {}, []
    # Reserve larger estimates first, then give linked districts a nearby logistics target.
    for d in sorted(result["districts"], key=lambda d: (-d["size"][0] * d["size"][1], d["id"])):
        key, (width, height) = d["id"], d["size"]
        item = dict(id=key, x=None, y=None, width=None, height=None, footprint_source="estimate")
        placements.append(item)
        if width > x1 - x0 or height > y1 - y0 or not any(free.rows):
            item.update(status="blocked", reason="No available land or footprint exceeds map bounds.")
            continue
        # Before the first site there is no group to stay close to.
        center = average([(point, 1) for point in positions.values()], None)
        targets, inputs, near, goals = [], [], [], []
        for link in result["links"]:
            if key in (link["from"], link["to"]):
                other = link["from"] if key == link["to"] else link["to"]
                if other == "supply":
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
                    if other == "target":
                        goals.append(point)
        near = sorted(dict.fromkeys(near), key=lambda what: "destination" not in what)
        pull = f"Near {' and '.join(filter(None, (', '.join(near[:-1]), near[-1])))}." if near else ""
        reason = pull or "No located ore or destination. Any open site is equal."
        supplies = []
        for link in inputs:
            name, rate = link["item"], link["rate"]
            if not patches[name]:
                reason = "No matching ore patch mapped. Supply unverified."
                continue
            patch = choose_patch(patches[name], rate, targets, center or estimates[key])
            supplies.append(((patch["x"], patch["y"]), rate))
        links = targets + supplies
        focus = average(links, center)
        sites = candidates(free, width, height, options, focus, goals)
        if not sites:
            item.update(status="unplaced", reason="No eligible footprint found.")
            continue
        x, y = min(sites, key=lambda p: cost(p, width, height, free, clearing, focus, center, links))
        positions[key] = (x + width / 2, y + height / 2)
        # Recheck at the actual site, since protected land or reuse can move it.
        for link in inputs:
            name, rate = link["item"], link["rate"]
            if patches[name]:
                patch = choose_patch(patches[name], rate, targets, center or estimates[key], positions[key])
                item["assigned_patch"] = patch
                reason = f"{name} at {patch['anchor']} selected by stock and rate × distance. Mining throughput unverified."
                if pull:
                    reason += " " + pull
                if patch["stock"] is not None and patch["stock"] < rate:
                    reason += " Stock below one minute of demand."
        item.update(status="placed", x=x, y=y, width=width, height=height, reason=reason)
        free.paint(extent(item))
    return placements

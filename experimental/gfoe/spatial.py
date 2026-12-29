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


def candidates(free, width, height, options, focus):
    x0, y0, x1, y1 = free.bounds
    starts = fits(free.rows, width, height)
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
            near = min(valid, key=lambda j: abs(j + height / 2 - focus[1]))
            columns = (1 << max(0, min(x1 - x0, round(focus[0] - width / 2) - x0))) - 1
            sample = valid[::max(1, (len(valid) + SAMPLE_ROWS - 1) // SAMPLE_ROWS)]
            for j in [*sample, near, valid[-1]]:
                bits = starts[j - y0] & band
                inset = bits & (bits >> BUFFER) & (bits << BUFFER)
                if inset:
                    found.add((x0 + (inset & -inset).bit_length() - 1, j))
                    found.add((x0 + inset.bit_length() - 1, j))
                for side in (bits & columns, bits & ~columns):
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
    logistics = haul(middle, targets) / rate if rate else dist(middle, focus)
    penalties = {
        "construction": coverage(clearing, (x, y, x + width, y + height)) / area,
        "logistics": logistics / diagonal,
        "space": dist(middle, center) / diagonal,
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


def choose_patch(patches, rate, targets, center, site=None):
    # One provisional source per supply link. Stock can rule out even one
    # minute of demand, but cannot establish mining throughput.
    def rank(patch):
        point = patch["x"], patch["y"]
        links = targets + [(point, rate)]
        focus = site or average(links, center)
        shortage = max(0, rate - patch["stock"]) if patch["stock"] is not None else 0
        return shortage, haul(focus, links), dist(point, center), point, patch["anchor"]

    return min(patches, key=rank)


def place(world, result, options):
    supplies = {link["item"] for link in result["links"] if link["from"] == "supply"}
    patches = ore_patches(world["resources"], supplies)
    placements = layout(world, result, options, patches, {})
    # A large smelter can precede its consumer. Use preliminary consumer
    # positions in that case without changing footprint reservation order.
    positions = {p["id"]: (p["x"] + p["width"] / 2, p["y"] + p["height"] / 2)
                 for p in placements if p["status"] == "placed"}
    order = {p["id"]: i for i, p in enumerate(placements)}
    assigned = {p["id"] for p in placements if "assigned_patch" in p}
    if any(link["from"] in assigned and link["to"] in positions
           and order[link["from"]] < order[link["to"]] for link in result["links"]):
        revised = layout(world, result, options, patches, positions)
        if all(p["status"] == "placed" or p["id"] not in positions for p in revised):
            return revised
    return placements


def layout(world, result, options, patches, estimates):
    free, clearing = masks(world, options)
    x0, y0, x1, y1 = free.bounds
    origin = (max(x0, min(x1, 0)), max(y0, min(y1, 0)))
    positions, placements = {}, []
    # Reserve larger estimates first, then give linked districts a nearby logistics target.
    for d in sorted(result["districts"], key=lambda d: (-d["size"][0] * d["size"][1], d["id"])):
        key, (width, height) = d["id"], d["size"]
        item = dict(id=key, x=None, y=None, width=None, height=None, footprint_source="estimate")
        placements.append(item)
        if width > x1 - x0 or height > y1 - y0 or not any(free.rows):
            item.update(status="blocked", reason="No available land or footprint exceeds map bounds.")
            continue
        center = average([(point, 1) for point in positions.values()], origin)
        targets, inputs = [], []
        for link in result["links"]:
            if key in (link["from"], link["to"]):
                other = link["from"] if key == link["to"] else link["to"]
                if other == "supply":
                    inputs.append(link)
                    continue
                point = positions.get(other)
                if point is None and link["from"] == key:
                    point = estimates.get(other)
                if point is not None:
                    targets.append((point, link["rate"]))
        reason = "Near linked districts." if targets else "Near the group center or map origin."
        supplies = []
        for link in inputs:
            name, rate = link["item"], link["rate"]
            if not patches[name]:
                reason = "No matching ore patch mapped. Supply unverified."
                continue
            patch = choose_patch(patches[name], rate, targets, center)
            supplies.append(((patch["x"], patch["y"]), rate))
        links = targets + supplies
        focus = average(links, center)
        sites = candidates(free, width, height, options, focus)
        if not sites:
            item.update(status="unplaced", reason="No eligible footprint found.")
            continue
        x, y = min(sites, key=lambda p: cost(p, width, height, free, clearing, focus, center,
                                             links if supplies else ()))
        positions[key] = (x + width / 2, y + height / 2)
        # Recheck at the actual site, since protected land or reuse can move it.
        for link in inputs:
            name, rate = link["item"], link["rate"]
            if patches[name]:
                patch = choose_patch(patches[name], rate, targets, center, positions[key])
                item["assigned_patch"] = patch
                reason = f"{name} at {patch['anchor']} selected by stock and rate × distance. Mining throughput unverified."
                if patch["stock"] is not None and patch["stock"] < rate:
                    reason += " Stock below one minute of demand."
        item.update(status="placed", x=x, y=y, width=width, height=height, reason=reason)
        free.paint(extent(item))
    return placements

"""Deterministic assisted placement of estimated district rectangles."""
from collections import defaultdict
from math import dist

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


def cost(point, width, height, free, clearing, focus, center):
    x, y = point
    x0, y0, x1, y1 = free.bounds
    diagonal = dist((x0, y0), (x1, y1))
    middle = (x + width / 2, y + height / 2)
    room = coverage(free, (x - BUFFER, y - BUFFER, x + width + BUFFER, y + height + BUFFER))
    area = width * height
    collar = (width + 2 * BUFFER) * (height + 2 * BUFFER) - area
    penalties = {
        "construction": coverage(clearing, (x, y, x + width, y + height)) / area,
        "logistics": dist(middle, focus) / diagonal,
        "space": dist(middle, center) / diagonal,
        "expandability": 1 - (room - area) / collar,
    }
    return sum(weight * penalties[key] for key, weight in WEIGHTS.items()), y, x


def average(points, default):
    total = sum(weight for _, weight in points)
    if not total:
        return default
    return tuple(sum(point[i] * weight for point, weight in points) / total for i in (0, 1))


def place(world, result, options):
    free, clearing = masks(world, options)
    x0, y0, x1, y1 = free.bounds
    origin = (max(x0, min(x1, 0)), max(y0, min(y1, 0)))
    resources = defaultdict(list)
    for row in world["resources"]:
        resources[row["name"]].append(((row["x"], row["y"]), 1))
    deposits = {name: average(points, origin) for name, points in resources.items()}
    positions, placements = {}, []
    # Reserve larger estimates first, then give linked districts a nearby logistics target.
    for d in sorted(result["districts"], key=lambda d: (-d["size"][0] * d["size"][1], d["id"])):
        key, (width, height) = d["id"], d["size"]
        item = dict(id=key, x=None, y=None, width=None, height=None, footprint_source="estimate")
        placements.append(item)
        if width > x1 - x0 or height > y1 - y0 or not any(free.rows):
            item["status"] = "blocked"
            continue
        center = average([(point, 1) for point in positions.values()], origin)
        targets = []
        for link in result["links"]:
            if key in (link["from"], link["to"]):
                other = link["from"] if key == link["to"] else link["to"]
                point = deposits.get(link["item"]) if other == "supply" else positions.get(other)
                if point is not None:
                    targets.append((point, link["rate"]))
        focus = average(targets, center)
        sites = candidates(free, width, height, options, focus)
        if not sites:
            item["status"] = "unplaced"
            continue
        x, y = min(sites, key=lambda p: cost(p, width, height, free, clearing, focus, center))
        item.update(status="placed", x=x, y=y, width=width, height=height)
        free.paint(extent(item))
        positions[key] = (x + width / 2, y + height / 2)
    return placements

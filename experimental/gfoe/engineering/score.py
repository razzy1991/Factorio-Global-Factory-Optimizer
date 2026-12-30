"""Score integrated preview JSON. No call to the placement solver is needed."""
import argparse
import json
from fractions import Fraction
from math import ceil, dist
from pathlib import Path

from ..preview_map import extent, masks, normalize
from ..spatial import fits, ore_patches


def reference_sites(plan):
    """Fixed coordinates were approved with the original, unturned district estimates."""
    sizes = {d["id"]: d["size"] for d in plan["districts"]["districts"]}
    for site in plan["placements"]:
        site["width"], site["height"] = sizes[site["id"]]
        site["orientation"] = 0
        yield site


def center(site):
    return site["x"] + site["width"] / 2, site["y"] + site["height"] / 2


def inside(inner, outer):
    x, y, r, b = inner
    left, top, right, bottom = outer
    return left <= x < r <= right and top <= y < b <= bottom


def clear(mask, box):
    if not inside(box, mask.bounds):
        return False
    x, y, r, b = box
    left, top, _, _ = mask.bounds
    bits = ((1 << (r - x)) - 1) << (x - left)
    return all(mask.rows[j - top] & bits == bits for j in range(y, b))


def room(mask, site):
    x, y, r, b = extent(site)
    w, h = r - x, b - y
    return any(clear(mask, (x + dx, y + dy, r + dx, b + dy))
               for dx, dy in [(w, 0), (-w, 0), (0, h), (0, -h)])


def eligible(patches, rate):
    """Prefer patches that could cover one minute. Unknown amounts remain provisional."""
    def shortage(p):
        return max(0, rate - p["stock"]) if p["stock"] is not None else 0

    best = min(map(shortage, patches), default=None)
    return [p for p in patches if shortage(p) == best]


def beside(mask, site, patches):
    """Exact nearest legal rectangle for this one source, with stable coordinate ties."""
    w, h = site["width"], site["height"]
    x0, y0, right, _ = mask.bounds
    starts = fits(mask.rows, w, h)

    def candidates():
        for p in patches:
            # Only the closest set bit on each side can win in a given row.
            split = max(0, min(right - x0, ceil(p["x"] - w / 2) - x0))
            left = (1 << split) - 1
            for j, bits in enumerate(starts):
                lo, hi = bits & left, bits & ~left
                for bit in (lo, hi & -hi):
                    if bit:
                        x, y = x0 + bit.bit_length() - 1, y0 + j
                        yield dist((x + w / 2, y + h / 2), (p["x"], p["y"])), y, x, p["anchor"]

    best = min(candidates(), default=None)
    if best is None:
        return None
    _, y, x, anchor = best
    return dict(site, x=x, y=y, assigned_patch=dict(name=patches[0]["name"], anchor=anchor))


def baseline(free, sites, links, patches):
    moves = {l["to"]: l for l in links if l["from"] == "supply" and l["to"] in sites}
    result = sites.copy()
    for key, site in sites.items():
        if key not in moves:
            free.paint(extent(site))
    for key, link in sorted(moves.items()):
        options = eligible(patches[link["item"]], link["rate"])
        result[key] = beside(free, sites[key], options)
        if not result[key]:
            return None
        free.paint(extent(result[key]))
    return result


def measure(links, sites, patches, ports, sinks):
    total = ore = 0
    missing = external = correct = assigned = supplies = inferred = short = unknown = 0
    port_rate = port_haul = 0

    def endpoint(key, item):
        if key in sites:
            return center(sites[key])
        if key == "existing":
            return ports.get(item)
        if key == "target":
            return sinks.get(item)

    for link in links:
        src, dst, item, rate = (link[k] for k in ("from", "to", "item", "rate"))
        if dst == "target" and item not in sinks:
            external += 1
            continue
        end = endpoint(dst, item)
        if src == "supply":
            options = eligible(patches[item], rate)
            if dst != "existing":
                supplies += 1
            if not end or not options:
                missing += 1
                continue
            nearest = min(options, key=lambda p: (dist(end, (p["x"], p["y"])), p["anchor"]))
            claim = sites.get(dst, {}).get("assigned_patch")
            if claim:
                assigned += 1
                patch = next((p for p in patches[item] if p["anchor"] == claim.get("anchor")
                              and p["name"] == claim.get("name")), None)
                if patch is None:
                    missing += 1
                    continue
                correct += (patch in options and all(claim.get(k) == patch[k] for k in ("x", "y"))
                            and dist(end, (patch["x"], patch["y"])) <=
                            dist(end, (nearest["x"], nearest["y"])) + 1e-8)
            else:
                patch = nearest
                inferred += 1
            start = patch["x"], patch["y"]
            unknown += patch["stock"] is None
            short += patch["stock"] is not None and patch["stock"] < rate
            ore += rate * dist(start, end)
        else:
            start = endpoint(src, item)
        if start is None or end is None:
            missing += 1
        else:
            total += rate * dist(start, end)
            if src == "existing":
                port_rate += rate
                port_haul += rate * dist(start, end)
    return dict(total=None if missing else total, mapped=total, ore=ore, missing=missing,
                final_links_excluded=external, correct=correct, assigned=assigned,
                new_ore_links=supplies, inferred=inferred, short=short, unknown=unknown,
                reuse_distance=port_haul / port_rate if port_rate else None)


def changes(previous, plan):
    def index(result):
        sites = {s["id"]: s for s in result["placements"] if s["status"] == "placed"}
        return {(d["id"], tuple(sorted(k for m in d["modules"] for k in m["steps"]))): sites[d["id"]]
                for d in result["districts"]["districts"] if d["id"] in sites}

    old, new = index(previous), index(plan)
    common = sorted(old.keys() & new.keys())
    shifts = [dist(center(old[k]), center(new[k])) for k in common]
    return dict(matched=len(common), added=len(new) - len(common), removed=len(old) - len(common),
                changed=sum(extent(old[k]) != extent(new[k]) for k in common),
                resized=sum(any(old[k][a] != new[k][a] for a in ("width", "height")) for k in common),
                moved=sum(d > 0 for d in shifts), max_tiles=max(shifts, default=None))


def score(data, plan, previous=None, ports=None, sinks=None):
    world, options = normalize(data["map"]), data.get("options", {})
    free, _ = masks(world, options)
    sites = {s["id"]: s for s in plan["placements"] if s["status"] == "placed"}
    links = plan["districts"]["links"]
    patches = ore_patches(world["resources"], {l["item"] for l in links if l["from"] == "supply"})
    protected = [key for key, s in sites.items() if not clear(free, extent(s))]
    collisions = []
    for key, site in sites.items():
        if key not in protected and not clear(free, extent(site)):
            collisions.append(key)
        free.paint(extent(site))
    actual = measure(links, sites, patches, ports or {}, sinks or {})
    complete = (plan["status"] == "complete" and plan["production"]["feasible"]
                and len(sites) == len(plan["districts"]["districts"]) and not protected
                and not collisions and not actual["missing"])
    base = None
    if complete and actual["new_ore_links"]:
        moved = baseline(masks(world, options)[0], sites, links, patches)
        if moved:
            base = measure(links, moved, patches, ports or {}, sinks or {})
    eligible_idle = {item: float(min(Fraction(row["required"]), Fraction(row["surplus"])))
                     for item, row in plan["production"]["required"]["products"].items()
                     if Fraction(row["surplus"]) > 0}
    used = {item: float(Fraction(row["output"])) for item, row in plan["districts"]["reused"].items()}
    return dict(status=plan["status"], placed=len(sites), requested=len(plan["districts"]["districts"]),
                protected=protected, collisions=collisions, room=sum(room(free, s) for s in sites.values()),
                preferred=sum(any(inside(extent(s), extent(r)) for r in options.get("reuse_sites", []))
                              for s in sites.values()),
                idle=eligible_idle, used=used, **actual,
                baseline=base["total"] if base else None, excess=actual["total"] - base["total"] if base else None,
                ore_excess=actual["ore"] - base["ore"] if base else None,
                growth=changes(previous, plan) if previous else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--ports", type=Path)
    parser.add_argument("--sinks", type=Path)
    args = parser.parse_args()
    print(json.dumps(score(*(json.loads(path.read_bytes()) if path else None
                             for path in (args.request, args.plan, args.previous, args.ports, args.sinks))), indent=2))


if __name__ == "__main__":
    main()

"""Three searches over the same discrete district alternatives."""
from bisect import bisect_right
from collections import Counter
from dataclasses import asdict, dataclass, replace
from .audit import audit

from .model import (ENTITIES, LINE, ORES, PROFILES, RATIO, SCALE, allocate,
                    ceildiv, check, layouts, limits, locks, overlaps, validate_locks)

METHODS = ("greedy", "repair", "exact")


def machines(q):
    return {"gear": ceildiv(q, 90), "pack": ceildiv(q, 9)}


@dataclass(frozen=True)
class Choice:
    banks: tuple
    new_box: tuple | None
    build: int
    haul: int
    marginal: int
    missing: int


def choices(w, req, fixed, ore, top):
    old = fixed[ore]
    demand = top * RATIO[ore]
    weight, penalty = PROFILES[req.preference]
    result = []
    for banks in layouts(w, req, fixed, ore, demand):
        # Installed lanes first, then new lanes. Only the last used lane is partial.
        existing, new = [], []
        for i, bank in enumerate(banks):
            n = old[i].built if i < len(old) else 0
            lengths = list(w.distances(ore, bank))
            existing.extend(lengths[:n])
            new.extend(lengths[n:])
        lengths = existing + new
        used = ceildiv(demand, LINE)
        marginal = lengths[used - 1]
        haul = LINE * sum(lengths[:used-1]) + marginal * (demand - LINE * (used - 1))
        result.append(Choice(banks, banks[-1].box if len(banks) > len(old) else None,
                             ENTITIES * len(new) + sum(new), haul, marginal,
                             int(not any(b.spare for b in banks))))
    return sorted(result, key=lambda c: (SCALE * (c.build + penalty * c.missing)
                                         + weight * c.haul, c.build, c.banks))


def search(w, req, fixed, installed, top, low, method, stats, ranked=None):
    """One constant module-count interval. Affordability is monotone inside it."""
    lists = [choices(w, req, fixed, ore, top) for ore in ORES]
    stats["alternatives"] += sum(map(len, lists))
    stats["pairs_available"] += len(lists[0]) * len(lists[1])
    weight, penalty = PROFILES[req.preference]
    assembly = [sum(max(0, n - installed[k]) for k, n in machines(q).items())
                for q in range(low, top + 1)]
    best = None
    seen = set()

    def evaluate(i, j):
        nonlocal best
        if method != "exact":
            if (i, j) in seen:
                return
            seen.add((i, j))
        a, b = lists[0][i], lists[1][j]
        stats["pairs_checked"] += 1
        if a.new_box and b.new_box and overlaps(a.new_box, b.new_box):
            stats["overlap_rejections"] += 1
            return
        build = a.build + b.build
        idx = bisect_right(assembly, req.budget - build) - 1
        if idx < 0:
            stats["budget_rejections"] += 1
            return
        q = low + idx
        build += assembly[idx]
        haul = a.haul + b.haul - (top - q) * (2 * a.marginal + b.marginal)
        # Upstream haul depends on q alone. Restore it when reporting the winner.
        score = SCALE * (build + penalty * (a.missing + b.missing)) + weight * haul
        key = (-q, score, build, haul, i, j)
        if ranked is not None:
            ranked.append((key, (a, b)))
        if best is None or key < best[0]:
            best = key, (a, b)

    n, m = map(len, lists)
    if method == "exact":
        for i in range(n):
            for j in range(m):
                evaluate(i, j)
    elif n and m:
        # Freeze iron for the sequential baseline. Repair alternates which
        # district can move, widening the independent ranks on each pass.
        for rank in range(1 if method == "greedy" else min(4, max(n, m))):
            if rank < n:
                for j in range(m):
                    evaluate(rank, j)
            if method == "repair" and rank < m:
                for i in range(n):
                    evaluate(i, rank)
            if best and best[0][-2:] == (0, 0) and -best[0][0] == top:
                break
    return best


def solve(w, req, method="repair", prior=None, physical=None, alternatives=None):
    check(method in METHODS, "Unknown strategy")
    check(physical is None or method == "exact", "Physical feedback requires enumeration")
    fixed = locks(w, prior)
    installed = prior["machines"] if prior else machines(0)
    check(set(installed) == {"gear", "pack"} and
          all(type(n) is int and n >= 0 for n in installed.values()), "Invalid machine locks")
    caps = limits(w, req)
    top = min(caps.values())
    stats = Counter()
    q = build = local = 0
    selected = fixed
    fallback = None
    while top:
        low = (top - 1) // (LINE // 2) * (LINE // 2) + 1
        ranked = [] if physical is not None else None
        best = search(w, req, fixed, installed, top, low, method, stats, ranked)
        if ranked:
            # Keep the mathematical incumbent for partial review if every fit fails.
            fallback = fallback or best
            candidates = iter(sorted(ranked))
            best = next((item for item in candidates if physical(*item)), None)
            if best and alternatives:
                alternatives(best, candidates)
        if not best and low == 1:
            best = fallback
        if best:
            key, pair = best
            q, build, local = -key[0], key[2], key[3]
            selected = dict(zip(ORES, (c.banks for c in pair)))
            break
        top = low - 1

    validate_locks(w, selected)
    flows, reused, spares, additions = {}, {}, {}, {}
    upstream = 0
    boxes = []
    for ore, banks in selected.items():
        old = fixed[ore]
        for i, prev in enumerate(old):
            b = banks[i]
            check(b.box == prev.box and b.turn == prev.turn and b.built >= prev.built,
                  "Prior footprint changed")
        built = sum(b.built for b in banks)
        reused[ore] = min(ceildiv(q * RATIO[ore], LINE), sum(b.built for b in old))
        additions[ore] = built - sum(b.built for b in old)
        spares[ore] = sum(b.spare for b in banks)
        check(built * LINE >= q * RATIO[ore], "Underbuilt district")
        flows[ore], cost = allocate(w, req, ore, q * RATIO[ore])
        upstream += cost
        for i, bank in enumerate(banks):
            start = old[i].built if i < len(old) else 0
            if bank.built > start:
                x, y, r, b = replace(bank, spare=0).box
                offset = 13 * start - 2 if start else 0
                boxes.append((x if bank.turn % 2 else x + offset,
                              y + offset if bank.turn % 2 else y, r, b))
    prep = {k: [box for box in obs if any(overlaps(box, b) for b in boxes)]
            for k, obs in w.obstacles.items()}
    check(w.cliff_explosives or not prep["cliffs"], "Cliff technology unavailable")
    check(build <= req.budget and q <= min(caps.values()), "Budget or supply exceeded")
    needed = machines(q)
    weight, penalty = PROFILES[req.preference]
    missing = sum(v == 0 for v in spares.values()) if q else 0
    haul = upstream + local
    score = (SCALE * (build + penalty * missing) + weight * haul) / (SCALE * ENTITIES)
    result = {
        "format": "gfoe-proposal-1", "dataset": w.dataset, "fixture_sha256": w.digest,
        "strategy": method, "request": asdict(req), "cliff_explosives": w.cliff_explosives,
        "spm": q, "shortfall": req.spm - q, "caps_spm": caps,
        "binding": [k for k, v in caps.items() if v == q] or ["placement, budget or search limit"],
        "per_min": {"packs": q, "gears": q, "iron_plates": 2*q, "copper_plates": q,
                    "coal": 27*q/125, "ore_by_patch": flows},
        "machines": {k: max(n, installed[k]) for k, n in needed.items()},
        "new_assemblers": {k: max(0, n-installed[k]) for k, n in needed.items()},
        "banks": {k: [asdict(b) for b in v] for k, v in selected.items()},
        "new_modules": additions, "reused_modules": reused, "reserved_modules": spares,
        "build_units": build, "estimated_item_tiles_min": haul,
        "normalized_build": build/ENTITIES, "normalized_haul": haul/(LINE*ENTITIES),
        "secondary_cost": score, "violations": [], "search": dict(stats),
        "clearance_review": prep, "transport_capacity": "assumed", "warnings": w.warnings}
    audit(w, req, result, prior)
    return result

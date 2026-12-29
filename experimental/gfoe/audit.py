"""Recompute feasibility from the serialized proposal, independently of pair scoring."""
from .model import ENTITIES, LINE, ORES, RATIO, ceildiv, check, locks, offers


def audit(w, req, result, prior=None):
    before, after = locks(w, prior), locks(w, result)
    q = result["spm"]
    rates = result["per_min"]
    check(0 <= q <= req.spm and rates["gears"] == rates["packs"] == q, "Recipe mismatch")
    check(rates["coal"] == 27*q/125 <= req.coal, "Fuel balance")
    build = haul = 0
    for product, rate in (("pack", 9), ("gear", 90)):
        old = prior["machines"][product] if prior else 0
        count = result["machines"][product]
        check(count == max(old, ceildiv(q, rate)) and
              count-old == result["new_assemblers"][product], "Assembly mismatch")
        build += count-old
    for ore in ORES:
        expected = q * RATIO[ore]
        flow = rates["ore_by_patch"][ore]
        sources = offers(w, req, ore)
        check(set(flow) == {s for _, s, _ in sources} and
              sum(flow.values()) == rates[ore.split("-")[0] + "_plates"] == expected,
              "Ore balance")
        for distance, source, cap in sources:
            check(0 <= flow[source] <= cap, "Patch overdraw")
            haul += distance * flow[source]
        old = before[ore]
        check(len(old) <= len(after[ore]) <= len(old)+1, "District removed or split")
        existing, new = [], []
        for i, b in enumerate(after[ore]):
            n = 0
            if i < len(old):
                prev = old[i]
                n = prev.built
                check(b.box == prev.box and b.turn == prev.turn and b.built >= n,
                      "Prior lock broken")
            elif req.area:
                x, y, r, bottom = req.area
                a, c, d, e = b.box
                check(x <= a and y <= c and r >= d and bottom >= e, "Outside area")
            distances = list(w.distances(ore, b))
            existing.extend(distances[:n])
            new.extend(distances[n:])
        check(len(new) == max(0, ceildiv(expected, LINE)-len(existing)), "Module count")
        build += len(new)*ENTITIES + sum(new)
        for length in existing + new:
            load = min(expected, LINE)
            haul += load*length
            expected -= load
        check(expected == 0, "Unserved flow")
    check(build == result["build_units"] <= req.budget, "Construction budget")
    check(haul == result["estimated_item_tiles_min"], "Haul mismatch")

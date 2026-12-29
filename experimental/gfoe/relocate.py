"""Smelter sites inside the pockets that stranded wagon exits can reach.

The ordinary shortlist ranks one bank per ore by distance. A planned railway can
enclose a station so that none of those sites is reachable. Only after that is
proven, offer the nearest reachable sites and allow one bank per pocket.
"""
from itertools import islice, product
from math import floor

from .model import LANES, ORES, RATIO, overlaps
from .solve import cost, price

FACES = ((0, 1), (-1, 0), (0, -1), (1, 0))  # catalog 0 inlet normal by turn


def access_tile(port):
    """The first external belt tile at a catalog face."""
    x, y = port["position"]
    dx, dy = port["normal"]
    left, top = floor(x + dx/2), floor(y + dy/2)
    return left, top, left + 1, top + 1


def inlet(bank, i):
    return access_tile(dict(position=bank.ports(i)[0], normal=FACES[bank.turn]))[:2]


def feeds(banks, exits, regions):
    return regions.feeds(exits, [inlet(bank, i) for bank in banks for i in range(bank.built)])


def splits(need, pockets):
    """Ways to share the modules between pockets."""
    if pockets == 1:
        yield (need,)
    elif pockets:
        for n in range(need + 1):
            for rest in splits(need - n, pockets - 1):
                yield (n,) + rest


def layouts(world, req, ore, need, exits, regions):
    """Bank tuples whose inlets all lie in pockets closed around a wagon exit."""
    pockets = [r for r in regions.closed if any(regions.within(p, r) for p in exits)]
    for split in splits(need, len(pockets)):
        used = [(r, n) for r, n in zip(pockets, split) if n]
        # Keep the product near one square shortlist for any number of banks.
        width = max(1, int(req.sites ** min(1, 2/len(used))))
        # At most one bank keeps the spare footprint.
        for spare in range(-1, len(used) if need < LANES else 0):
            lists = []
            for i, (region, n) in enumerate(used):
                sites = (bank for bank in world.candidates[ore, n, int(i == spare)]
                         if all(inlet(bank, j) in region for j in range(n)) and
                         (not req.area or req.area[0] <= bank.box[0] and req.area[1] <= bank.box[1]
                          and bank.box[2] <= req.area[2] and bank.box[3] <= req.area[3]))
                lists.append(list(islice(sites, width)))
            for banks in product(*lists):
                if not any(overlaps(a.box, b.box) for i, a in enumerate(banks) for b in banks[:i]):
                    yield banks


def moves(world, req, fixed, best, stranded):
    """Priced pairs at the incumbent rate. Installed banks never move."""
    key, pair = best
    q = -key[0]
    lists = []
    for ore, choice in zip(ORES, pair):
        options = [price(world, fixed[ore], ore, choice.banks, q*RATIO[ore])]
        if ore in stranded and not fixed[ore]:
            exits, regions, connected = stranded[ore]
            need = sum(b.built for b in choice.banks)
            options = sorted((price(world, (), ore, banks, q*RATIO[ore])
                              for banks in layouts(world, req, ore, need, exits, regions)),
                             key=lambda c: (-feeds(c.banks, exits, regions), cost(req, c),
                                            c.build, c.banks))[:req.sites]
        lists.append(options)
    # Assembly depends on the rate alone, so carry the incumbent's share over.
    shared = key[2] - sum(c.build for c in pair)
    ranked = []
    for (i, a), (j, b) in product(*map(enumerate, lists)):
        build = a.build + b.build + shared
        if build > req.budget or any(overlaps(x.box, y.box) for x in a.banks for y in b.banks):
            continue
        ranked.append(((-q, cost(req, a) + cost(req, b), build, a.haul + b.haul,
                        f"moved/{i}", f"moved/{j}"), (a, b)))
    return sorted(ranked, key=lambda item: (item[0][:4], item[1][0].banks, item[1][1].banks))

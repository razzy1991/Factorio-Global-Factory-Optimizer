"""Dedicated ordinary belts between pinned wagon outputs and catalog 0 inlets."""
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from hashlib import sha256
from heapq import heappop, heappush
from itertools import combinations, product, permutations
from math import ceil, floor
from time import perf_counter
from xml.sax.saxutils import escape

from .connectors import connector_groups
from .extract import occupancy, pad
from .model import ENTITIES, LINE, ORES, PROFILES, RATIO, SCALE, check, overlaps, allocate

REACH = 5  # base underground-belt, center to center
PAIR_COST = 8  # planning units, including both mouths
SEPARATED = "proven separated from every wagon exit"
PAIR_SEPARATED = "proven separated from this wagon exit"
PROOF_AFTER = 40000  # states in one walk before testing whether it can succeed
STEPS = ((0, -1), (1, 0), (0, 1), (-1, 0))


def step(p, direction):
    dx, dy = STEPS[direction // 4]
    return p[0] + dx, p[1] + dy


def cells(box):
    x, y, r, b = box
    for i in range(floor(x), ceil(r)):
        for j in range(floor(y), ceil(b)):
            yield i, j


@dataclass(frozen=True)
class Port:
    id: str
    owner: str
    item: str
    kind: str
    anchor: tuple
    normal: int
    entity: int
    access: tuple
    demand: int = 0
    capacity: int = LINE
    service: str = ""
    wagon: int = 0
    installed: bool = False

    @property
    def belt(self):
        return step(self.access, (self.normal + 8) % 16)


def endpoints(rows, services, export, q):
    ports = []
    for key, service in services.items():
        ore = service["resource"]
        owner = "district:" + ore
        if ore not in ORES or owner not in service["stations"]:
            continue
        if any(p.owner == owner for p in ports):
            continue
        for p in service["stations"][owner]["ports"]:
            x, y = p["position"]
            access = tuple(p["access_tile"][:2])
            check(p["kind"] == "output" and x % 1 == y % 1 == .5 and
                  p["facing"] in range(0, 16, 4) and
                  access == step((floor(x), floor(y)), p["facing"]), "Invalid wagon face")
            ports.append(Port(f"{owner}/{p['wagon']}", owner, ore, "output",
                              (x, y), p["facing"], p["entityId"], access,
                              service=key, wagon=p["wagon"]))
    belts = {}
    if export:
        for e in export["construction"]["entities"]:
            if e["name"] == "transport-belt":
                pos = e["position"]
                belts[floor(pos["x"]), floor(pos["y"])] = e
    remaining = {ore: q * RATIO[ore] for ore in ORES}
    for installed in (True, False):
        for row in rows:
            ore = row["ore"]
            for i, module in enumerate(row["modules"]):
                if module["reserved"] or installed != (i < row["installed_modules"]):
                    continue
                demand = min(LINE, remaining[ore])
                if not demand:
                    continue
                remaining[ore] -= demand
                p = next(p for p in module["ports"] if p["kind"] == "in")
                normal = STEPS.index(tuple(p["normal"])) * 4
                access = tuple(p["access_tile"][:2])
                belt = belts.get(step(access, (normal + 8) % 16))
                if not installed:
                    check(belt and belt["direction"] == (normal + 8) % 16,
                          "Missing inlet belt")
                ports.append(Port(f"{row['owner']}/{i}", row["owner"], ore, "input",
                                  tuple(p["position"]), normal, belt["id"] if belt else 0,
                                  access, demand, installed=installed))
    return ports


class Grid:
    """Keep capture exclusions separate from proposal clearances and hard shapes."""
    def __init__(self, world, data, underground=False):
        self.radius = world.radius
        self.revision = (world.digest, world.cliff_explosives)
        self.obstacles = world.obstacles
        m = dict(data["map"], tree_cells=[], rocks=[])
        if world.cliff_explosives:
            m["cliffs"] = []
        mask = occupancy(m, {"sites": []}, {"entities": []})
        self.free = [int(s, 16) for s in mask["free_hex"]]
        self.below = self.free
        self.existing = set()
        if underground:
            # Only relax the capture padding and footprints of surface belts.
            structures = [e for e in m["structures"] if e.get("type") != "transport-belt"]
            below = occupancy(dict(m, structures=structures), {"sites": []}, {"entities": []})
            self.below = [int(s, 16) for s in below["free_hex"]]
            for e in structures + list(m["entity_ghosts"]):
                if e.get("ghost_name", e.get("name")) == "underground-belt":
                    self.existing.add((floor(e["x"]), floor(e["y"])))
        self.hard = set()
        self.reserved = defaultdict(set)
        self.belts = set()
        for site in data["preview"]["sites"]:
            for box in site["boxes"]:
                for p in cells(pad(box, 1)):
                    self.reserved[p].add(site["id"])
        for e in data["plan"]["entities"]:
            pos = e["position"]
            x, y = pos["x"], pos["y"]
            name = e["name"]
            owner = e.get("group")
            if name == "underground-belt":
                self.existing.add((floor(x), floor(y)))
            if "rail" in name or name == "train-stop":
                self.hard.update(cells(pad((x, y, x, y), 6)))
                continue
            w, h = (2, 1) if name == "splitter" else (1, 1)
            if e["direction"] in (4, 12):
                w, h = h, w
            shape = (x-w/2, y-h/2, x+w/2, y+h/2)
            self.hard.update(cells(shape))
            if name in ("transport-belt", "splitter"):
                self.belts.update(cells(shape))
            for p in cells(pad((x, y, x, y), 2)):
                self.reserved[p].add(owner)

    def clear(self, p):
        x, y = p[0] + self.radius, p[1] + self.radius
        return (0 <= x < 2*self.radius and 0 <= y < 2*self.radius and
                bool(self.free[y] >> x & 1) and p not in self.hard)

    def approach(self, port):
        path = [port.access]
        while self.reserved.get(path[-1]) == {port.owner}:
            path.append(step(path[-1], port.normal))
        if any(not self.clear(p) or self.reserved.get(p, set()) - {port.owner}
               for p in path):
            return ()
        return tuple(path)


class Snapshot:
    def __init__(self, grid, rows, ports, export=None):
        self.grid = grid
        self.ports = {p.id: p for p in ports}
        check(len(self.ports) == len(ports), "Duplicate port")
        self.revision = (grid.revision, tuple((r["owner"], tuple(r["box"]),
                         tuple(sorted(r["transform"].items()))) for r in rows), tuple(ports))
        self.existing = set(grid.existing)
        if export:
            for e in export["construction"]["entities"]:
                if e["name"] == "underground-belt":
                    self.existing.add(tuple(floor(e["position"][k]) for k in ("x", "y")))
        self.locked = set()
        self.belts = set(grid.belts)
        for row in rows:
            self.locked.update(cells(row["box"]))
            for module in row["modules"]:
                for p in module["ports"]:
                    self.locked.add(tuple(p["access_tile"][:2]))
                    if p["kind"] != "coal":
                        self.belts.add(step(tuple(p["access_tile"][:2]),
                                            (STEPS.index(tuple(p["normal"])) * 4 + 8) % 16))
        self.approaches = {}
        for p in ports:
            path = grid.approach(p)
            if not p.entity or any(c in self.locked for c in path[1:]):
                path = ()
            self.approaches[p.id] = path
            self.locked.update(path)

    def tunnel(self, p):
        g = self.grid
        x, y = p[0]+g.radius, p[1]+g.radius
        return (0 <= x < 2*g.radius and 0 <= y < 2*g.radius and
                g.below[y] >> x & 1 and p not in g.hard and
                p not in g.reserved and p not in self.locked)

    def isolated(self, p, d):
        dx, dy = STEPS[d//4]
        return all((p[0]+dx*i, p[1]+dy*i) not in self.existing
                   for i in range(-REACH, REACH+1))

    def available(self, cell, allowed, occupied, seams=()):
        if cell in occupied or not self.grid.clear(cell):
            return False
        if cell not in allowed and (cell in self.locked or cell in self.grid.reserved):
            return False
        return all((step(cell, d) not in self.belts or step(cell, d) in seams)
                   and step(cell, d) not in occupied
                   for d in range(0, 16, 4))


@dataclass(frozen=True)
class Route:
    source: str
    sink: str
    flow: int
    tiles: tuple
    revision: tuple

    @property
    def pairs(self):
        return [i for i, (a,b) in enumerate(zip(self.tiles, self.tiles[1:]))
                if distance(a,b) > 1]

    @property
    def length(self):
        return 1 + sum(distance(a,b) for a,b in zip(self.tiles, self.tiles[1:]))

    @property
    def build(self):
        return len(self.tiles) + (PAIR_COST-2)*len(self.pairs)


def check_transfer(snapshot, routes):
    """Replay stored directions, including both seams, independently of A*."""
    tunnels = set()
    used = set()
    occupied = set()
    for route in routes:
        check(route.revision == snapshot.revision, "Stale route")
        a, b = snapshot.ports.get(route.source), snapshot.ports.get(route.sink)
        check(a and b and a.kind == "output" and b.kind == "input" and
              a.item == b.item and a.id not in used and b.id not in used,
              "Invalid or reused port")
        check(0 < route.flow == b.demand <= min(a.capacity, b.capacity, LINE), "Invalid flow")
        used.update((a.id, b.id))
        start, end = snapshot.approaches[a.id], snapshot.approaches[b.id]
        path = tuple(t[:2] for t in route.tiles)
        check(start and end and path[:len(start)] == start and path[-len(end):] == end[::-1]
              and route.tiles[0][2] == a.normal and len(path) >= 2
              and route.tiles[-2][2] == (b.normal+8)%16,
              "Missing approach")
        check(len(set(path)) == len(path), "Repeated cell")
        allowed = set(start + end)
        check(all(snapshot.grid.approach(p) == snapshot.approaches[p.id] for p in (a,b)),
              "Invalid owner grant")
        indices = {cell: i for i, cell in enumerate(path)}
        for i, (x, y, d) in enumerate(route.tiles):
            p = (x, y)
            target = path[i+1] if i+1 < len(path) else b.belt
            check(d in range(0, 16, 4), "Invalid belt direction")
            span = distance(p, target)
            if span > 1:
                check(2 <= span <= REACH and 0 < i < len(path)-2 and
                      route.tiles[i-1][2] == route.tiles[i+1][2] == d and
                      step(path[i-1], d) == p and step(target, d) == path[i+2],
                      "Invalid underground reach or direction")
                check(snapshot.isolated(p,d) and snapshot.isolated(target,d),
                      "Existing underground interference")
                for j in range(span+1):
                    key = (p, d%8)
                    check(key not in tunnels, "Overlapping underground pairs")
                    tunnels.add(key)
                    if 0 < j < span:
                        check(snapshot.tunnel(p), "Protected underground span")
                    if j < span:
                        p = step(p,d)
                check(p == target, "Misaligned underground pair")
                p = (x,y)
            else:
                check(step(p,d) == target, "Invalid belt direction")
            check(snapshot.available(p, allowed, occupied, (a.belt, b.belt)),
                  "Collision or neighboring feed")
            for direction in range(0, 16, 4):
                neighbor = step(p, direction)
                if neighbor in (a.belt, b.belt):
                    check((neighbor == a.belt and i == 0) or
                          (neighbor == b.belt and i == len(path)-1), "Side join")
                elif neighbor in indices:
                    check(abs(indices[neighbor]-i) == 1, "Self join")
        occupied.update(path)
    return occupied


def distance(a, b):
    return abs(a[0]-b[0]) + abs(a[1]-b[1])


def route(snapshot, a, b, occupied, limits, separated=None):
    start, end = snapshot.approaches[a.id], snapshot.approaches[b.id]
    if not start or not end:
        return None, "blocked approach"
    allowed = set(start + end)
    if not all(snapshot.available(p, allowed, occupied, (a.belt, b.belt)) for p in allowed):
        return None, "approach collision"
    # Search backwards from the usually tighter bank entrance.
    src, dst = end[-1], start[-1]
    if src == dst or set(start) & set(end):
        return None, "overlapping approaches"
    mixed = limits.underground
    walk_start = limits.expanded
    if mixed:
        # An enclosed wagon pocket cannot reach even the inlet's outer
        # neighbor. Relax direction, reach and belt occupancy for this test.
        pocket = {dst}
        stack = [dst]
        while stack and len(pocket) <= 32:
            if limits.expanded >= limits.states:
                return None, "state budget exhausted"
            if limits.expanded - walk_start >= limits.walk_states:
                return None, "walk budget exhausted"
            limits.expanded += 1
            u = stack.pop()
            if distance(u,src) <= 1:
                break
            for d in range(0,16,4):
                c = step(u,d)
                if c not in pocket and snapshot.tunnel(c):
                    pocket.add(c)
                    stack.append(c)
        else:
            if not stack:
                return None, "enclosed wagon approach"
    first = (src, b.normal, False)
    settled = set()
    available = {}

    def open_cell(c):
        if c not in available:
            available[c] = snapshot.available(c, (), occupied)
        return available[c]

    queue = [(distance(src, dst), 0, first)]
    costs = {first: 0}
    parent = {}
    while queue:
        _, negative, state = heappop(queue)
        p, heading, straight = state
        n = -negative
        if costs[state] != n:
            continue
        # Keep the cheapest surface arrival and separate forced tunnel
        # arrivals. A different heading might expose another jump.
        if mixed and not straight:
            if p in settled:
                continue
            settled.add(p)
        if limits.expanded >= limits.states:
            return None, "state budget exhausted"
        if mixed and limits.expanded - walk_start >= limits.walk_states:
            return None, "walk budget exhausted"
        if separated and limits.expanded - walk_start >= PROOF_AFTER:
            before = limits.expanded
            if separated():
                return None, PAIR_SEPARATED
            separated = None
            walk_start += limits.expanded - before
            if limits.expanded >= limits.states:
                return None, "state budget exhausted"
        limits.expanded += 1
        if p == dst:
            path = []
            while state != first:
                cell, direction, _ = state
                path.append((*cell, (direction+8)%16))
                state = parent[state]
            tiles = (tuple((*c, a.normal) for c in start[:-1]) +
                     tuple(path) +
                     tuple((*c, (b.normal+8)%16) for c in reversed(end)))
            result = Route(a.id, b.id, b.demand, tiles, snapshot.revision)
            try:
                check_transfer(snapshot, [result])
            except ValueError as error:
                return None, str(error)
            return result, None
        if mixed and not straight and state != first and p not in allowed:
            # Backwards: p is the exit. Jump only across an obstruction.
            cell = p
            blocked = False
            for span in range(1, REACH+1):
                cell = step(cell, heading)
                if not snapshot.tunnel(cell):
                    break
                if not open_cell(cell):
                    blocked = True
                elif blocked and snapshot.isolated(p, heading) and snapshot.isolated(cell, heading):
                    nxt = cell, heading, True
                    cost = n + span + PAIR_COST - (span+1)
                    if cost < costs.get(nxt, float("inf")):
                        costs[nxt] = cost
                        parent[nxt] = state
                        heappush(queue, (cost+distance(cell,dst), -cost, nxt))
        turns = (heading,) if straight or state == first and len(end) == 1 else (
            heading, (heading+4)%16, (heading-4)%16)
        for d in turns:
            cell = step(p, d)
            if cell == dst and (d == a.normal or len(start) == 1 and d != (a.normal+8)%16):
                continue
            if cell != dst and (cell in settled or not open_cell(cell)):
                continue
            nxt = cell, d, False
            if costs.get(nxt, n+2) <= n+1:
                continue
            costs[nxt] = n+1
            parent[nxt] = state
            heappush(queue, (n+1+distance(cell, dst), -n-1, nxt))
    return None, "no mixed walk" if mixed else "no surface walk"


class Regions:
    """Relaxed station pockets that stay valid when smelters move.

    A pocket crosses every tile that an ordinary or buried belt could ever use.
    Row footprints, headings, reach and belt spacing are ignored, so an inlet
    outside a closed pocket is proven unreachable, not merely unfound.
    Every visited tile spends one search state.
    """
    def __init__(self, grid, walls, limits):
        self.grid = grid
        self.walls = walls
        self.limits = limits
        self.closed = []
        self.joined = {}

    def passable(self, p):
        g = self.grid
        x, y = p[0]+g.radius, p[1]+g.radius
        return (0 <= x < 2*g.radius and 0 <= y < 2*g.radius and
                bool(g.below[y] >> x & 1) and p not in g.hard and
                p not in g.reserved and p not in self.walls)

    def touches(self, p, region):
        return p in region or any(step(p, d) in region for d in range(0, 16, 4))

    def within(self, p, region):
        """The closed region holds everything reachable from p, even if p is a wall."""
        return p in region or all(step(p, d) in region for d in range(0, 16, 4)
                                  if self.passable(step(p, d)))

    def known(self, a, b):
        """Answer from closed regions and earlier joins alone, spending no states."""
        if a == b or a in self.joined and self.joined[a] is self.joined.get(b):
            return False
        for region in self.closed:
            for p, other in ((a, b), (b, a)):
                if self.within(p, region) and not self.touches(other, region):
                    return True
        return None

    def join(self, a, b):
        group = self.joined.get(a, {a}) | self.joined.get(b, {b})
        self.joined.update((p, group) for p in group)

    def feeds(self, exits, sinks):
        """Upper bound on inlets that distinct exits could feed, from proven gaps only."""
        owner = {}

        def assign(sink, seen):
            for i, end in enumerate(exits):
                if i not in seen and not self.known(end, sink):
                    seen.add(i)
                    if i not in owner or assign(owner[i], seen):
                        owner[i] = sink
                        return True
            return False

        return sum(assign(sink, set()) for sink in sinks)

    def separated(self, a, b):
        """True when proven apart, False when joined, None without the budget to tell."""
        answer = self.known(a, b)
        if answer is not None:
            return answer
        sides = []
        for start, goal in ((a, b), (b, a)):
            sides.append(({start}, [(distance(start, goal), start)], goal))
        while True:
            for (seen, queue, goal), (other, _, _) in (sides, sides[::-1]):
                if not queue:
                    self.closed.append(frozenset(seen))
                    return True
                if self.limits.expanded >= self.limits.states:
                    return None
                self.limits.expanded += 1
                _, p = heappop(queue)
                for d in range(0, 16, 4):
                    c = step(p, d)
                    if c in other:
                        self.join(a, b)
                        return False
                    if c not in seen and self.passable(c):
                        seen.add(c)
                        heappush(queue, (distance(c, goal), c))


@dataclass
class Limits:
    trials: int = 64
    states: int = 250000
    expanded: int = 0
    attempted: int = 0
    underground: bool = False
    walk_states: int = 45000

    def __post_init__(self):
        check(self.trials >= 0 and self.states >= 0 and self.walk_states >= 0, "Negative transfer budget")


def assignments(snapshot, apart=()):
    inputs = [p for p in snapshot.ports.values() if p.kind == "input"]
    outputs = [p for p in snapshot.ports.values() if p.kind == "output"]
    options = {}
    reasons = {}
    for b in inputs:
        matching = [a for a in outputs if a.item == b.item and
                    snapshot.approaches[a.id] and a.capacity >= b.demand]
        joined = [a for a in matching if (a.id, b.id) not in apart]
        if not snapshot.approaches[b.id]:
            reasons[b.id] = "blocked inlet approach"
        elif not matching:
            reasons[b.id] = "no eligible wagon approach or capacity"
        elif not joined:
            reasons[b.id] = SEPARATED
        else:
            options[b] = joined
    sinks = sorted(options, key=lambda b: (len(options[b]), b.id))
    choices = []
    for sources in product(*(options[b] for b in sinks)):
        if len(set(sources)) == len(sources):
            choices.append(tuple(zip(sources, sinks)))
    if not choices:
        # A shared shortage can leave a useful injective subset.
        for sources in product(*(options[b] + [None] for b in sinks)):
            used = [a for a in sources if a]
            if len(set(used)) == len(used):
                choices.append(tuple((a,b) for a,b in zip(sources, sinks) if a))
    choices.sort(key=lambda pairs: (-len(pairs), sum(distance(a.access, b.access) for a, b in pairs)))
    return choices, reasons


def quantities(snapshot, routes, q):
    flows = Counter()
    for r in routes:
        flows[snapshot.ports[r.sink].item] += r.flow
    missing = {ore: q*RATIO[ore] - flows[ore] for ore in ORES}
    return dict(connected_per_min={ore: flows[ore] for ore in ORES},
                missing_per_min=missing, conditional_spm=min(q, flows[ORES[0]]//2, flows[ORES[1]]))


def costs(world, request, key, rows, snapshot, routes):
    q = -key[0]
    build, haul = key[2:4]
    haul += sum(allocate(world, request, ore, q*RATIO[ore])[1] for ore in ORES)
    old = dict(build_units=build, item_tiles_min=haul)
    for r in routes:
        b = snapshot.ports[r.sink]
        estimated = ceil(distance(world.hubs[b.item], b.anchor))
        build += r.build - (0 if b.installed else estimated)
        haul += (r.length-estimated)*r.flow
    weight, penalty = PROFILES[request.preference]
    missing = sum(not any(row["transform"]["spare"] for row in rows if row["ore"] == ore)
                  for ore in ORES)
    score = SCALE*(build + penalty*missing) + weight*haul
    return old, dict(build_units=build, item_tiles_min=haul, score=score/(SCALE*ENTITIES),
                     within_budget=build <= request.budget)


def describe(snapshot, route):
    a, b = snapshot.ports[route.source], snapshot.ports[route.sink]
    boxes = [(x,y,x+1,y+1) for x,y,d in route.tiles]
    prep = {k: [box for box in obs if any(overlaps(box, cell) for cell in boxes)]
            for k, obs in snapshot.grid.obstacles.items()}
    return dict(source=a.id, sink=b.id, item=b.item, service=a.service,
                status="checked local geometry", nominal_per_min=min(a.capacity, b.capacity),
                dependencies=[a.owner, b.owner], flow_per_min=route.flow,
                prototype="transport-belt", tiles=route.tiles, length=route.length,
                surface=len(route.tiles)-2*len(route.pairs), pair_indices=route.pairs,
                build_units=route.build,
                grants={p.id: snapshot.approaches[p.id] for p in (a,b)}, preparation=prep)


class Coordinator:
    def __init__(self, world, data, services, request, limits):
        self.world = world
        start = perf_counter()
        self.grid = Grid(world, data, limits.underground)
        self.index_ms = round((perf_counter()-start)*1000, 1)
        self.routing_ms = 0
        self.station = data["plan"]
        self.services = services
        self.request = request
        self.limits = limits
        self.best = None
        self.rank = None
        self.log = []
        self.cache = {}
        self.hits = 0
        self.skipped = 0
        self.skipped_fits = 0
        self.regions = {}
        self.relocated = 0
        self.suspect = set()

    def exits(self, snapshot):
        """Usable wagon exits by ore, with the regions bounded by their approaches."""
        ends = {ore: {p.id: snapshot.approaches[p.id][-1] for p in snapshot.ports.values()
                      if p.kind == "output" and p.item == ore and snapshot.approaches[p.id]}
                for ore in ORES}
        walls = frozenset(c for group in ends.values() for p in group
                          for c in snapshot.approaches[p])
        if walls not in self.regions:
            self.regions[walls] = Regions(self.grid, walls, self.limits)
        return ends, self.regions[walls]

    def separated(self, snapshot):
        """Wagon and inlet pairs that no permitted belt could join, for suspect ores."""
        ends, regions = self.exits(snapshot)
        return {(a, b.id) for b in snapshot.ports.values()
                if b.kind == "input" and b.item in self.suspect and snapshot.approaches[b.id]
                for a, end in ends[b.item].items()
                if regions.separated(end, snapshot.approaches[b.id][-1])}

    def stranded(self):
        """Exits, regions and connected feeds for ores whose best layout has a proven gap."""
        snapshot, routes = self.best[0], self.best[3]
        ends, regions = self.exits(snapshot)
        count = Counter(snapshot.ports[r.sink].item for r in routes)
        result = {}
        for ore in ORES:
            sinks = [p.access for p in snapshot.ports.values() if p.kind == "input" and p.item == ore]
            exits = tuple(ends[ore].values())
            if ore in self.suspect and regions.feeds(exits, sinks) <= count[ore] < len(sinks):
                result[ore] = exits, regions, count[ore]
        return result

    def plates_apart(self, snapshot, rows):
        """Bank pairs whose plate outlets no permitted belt could bring together."""
        _, regions = self.exits(snapshot)
        outlets = {row["owner"]: [tuple(p["access_tile"][:2]) for module in row["modules"]
                                  if not module["reserved"] for p in module["ports"]
                                  if p["kind"] == "out"] for row in rows}
        return [pair for pair in combinations(outlets, 2)
                if any(regions.known(a, b) for a, b in product(*(outlets[o] for o in pair)))]

    def evaluate(self, key, rows, export):
        start = perf_counter()
        q = -key[0]
        selected = {service: self.services[service] for ore in ORES
                    for service, rate in allocate(self.world, self.request, ore, q*RATIO[ore])[0].items()
                    if rate}
        ports = endpoints(rows, selected, export, q)
        snapshot = Snapshot(self.grid, rows, ports, export)
        ends, regions = self.exits(snapshot)
        choices, reasons = assignments(snapshot, self.separated(snapshot))
        demands = {p.id for p in ports if p.kind == "input"}
        if self.best is None:
            amounts = quantities(snapshot, [], q)
            old, revised = costs(self.world, self.request, key, rows, snapshot, [])
            errors = {p: reasons.get(p, "budget exhausted") for p in sorted(demands)}
            self.best = (snapshot, rows, export, [], amounts, old, revised, errors)
        failed = set()
        tried = set()
        timeouts = set()
        for choice in choices:
            if self.exhausted():
                break
            for order in (choice, choice[::-1]):
                if order in tried or self.exhausted():
                    continue
                tried.add(order)
                if any(pair in failed for pair in order):
                    self.skipped += 1
                    continue
                self.limits.attempted += 1
                suspect = set(self.suspect)
                routes = []
                occupied = set()
                errors = {p: reasons.get(p, "distinct wagon shortage")
                          for p in sorted(demands - {b.id for a,b in order})}
                for a, b in order:
                    cached = self.cache.get((a, b))
                    if cached:
                        candidate = Route(a.id, b.id, b.demand, cached, snapshot.revision)
                        try:
                            check_transfer(snapshot, routes + [candidate])
                        except ValueError:
                            cached = None
                        else:
                            self.hits += 1
                    if not cached:
                        # An identical bounded search is deterministic. Never
                        # carry a timeout to a new layout or reservation set.
                        scope = a.id, b.id, tuple(r.tiles for r in routes)
                        if scope in timeouts:
                            errors[b.id] = "walk budget exhausted (same reservations)"
                            continue
                        def separated(a=a, b=b):
                            return regions.separated(ends[a.item][a.id], snapshot.approaches[b.id][-1])

                        # One proven gap makes the ore suspect. Test its other pairs first.
                        if b.item in self.suspect and separated():
                            candidate, error = None, PAIR_SEPARATED
                        else:
                            candidate, error = route(snapshot, a, b, occupied, self.limits, separated)
                        if error:
                            if error == PAIR_SEPARATED:
                                self.suspect.add(b.item)
                                failed.add((a,b))
                            errors[b.id] = error
                            if error == "walk budget exhausted":
                                timeouts.add(scope)
                            if error == "enclosed wagon approach":
                                failed.add((a,b))
                            if not occupied and error in ("no surface walk", "no mixed walk", "approach collision"):
                                failed.add((a,b))
                            continue
                        self.cache[a,b] = candidate.tiles
                    try:
                        occupied = check_transfer(snapshot, routes + [candidate])
                    except ValueError as error:
                        errors[b.id] = str(error)
                        continue
                    routes.append(candidate)
                self.log.append(dict(ranks=key[-2:], assignment=[(a.id,b.id) for a,b in order],
                                     failures=errors, expanded=self.limits.expanded))
                amounts = quantities(snapshot, routes, q)
                old, revised = costs(self.world, self.request, key, rows, snapshot, routes)
                if not revised["within_budget"]:
                    self.log[-1]["budget_rejected"] = True
                    continue
                rank = (-amounts["conditional_spm"], sum(amounts["missing_per_min"].values()),
                        revised["score"])
                if self.rank is None or rank < self.rank:
                    self.rank = rank
                    self.best = (snapshot, rows, export, routes, amounts, old, revised, errors)
                if not any(amounts["missing_per_min"].values()):
                    self.routing_ms += (perf_counter()-start)*1000
                    return
                if self.suspect != suspect:
                    # Rebuild the assignments without the pairs now known to fail.
                    self.routing_ms += (perf_counter()-start)*1000
                    return self.evaluate(key, rows, export)
        self.routing_ms += (perf_counter()-start)*1000

    def exhausted(self):
        return self.limits.attempted >= self.limits.trials or self.limits.expanded >= self.limits.states

    def review(self):
        result = dict(format="gfoe-transfer-0.3.1", connector_groups=[], limits=asdict(self.limits),
                      runtime_ms=dict(index=self.index_ms, routing=round(self.routing_ms, 1)),
                      cache_hits=self.hits, skipped=self.skipped, skipped_fits=self.skipped_fits,
                      relocated_fits=self.relocated,
                      attempts=self.log,
                      termination="budget exhausted" if self.exhausted() else "shortlist exhausted",
                      routes=[], conditional_spm=0, verified_delivery_spm=None, sustained_spm=None)
        if self.best:
            snapshot, rows, export, routes, amounts, old, revised, errors = self.best
            ends, regions = self.exits(snapshot)
            errors = {p: SEPARATED if snapshot.approaches[p] and ends[snapshot.ports[p].item] and
                      all(regions.known(end, snapshot.approaches[p][-1])
                          for end in ends[snapshot.ports[p].item].values()) else error
                      for p, error in errors.items()}
            result["connector_groups"] = connector_groups(snapshot, routes, self.station, export)
            result.update(amounts, districts=rows, partial_export=export,
                          missing_legs_cost="retain v0.2 estimates",
                          revision=sha256(repr(snapshot.revision).encode()).hexdigest(),
                          ports=[asdict(p) for p in snapshot.ports.values()],
                          routes=[describe(snapshot, r) for r in routes],
                          failures=errors, estimated=old, revised=revised,
                          plate_outlets_apart=self.plates_apart(snapshot, rows))
            if not any(amounts["missing_per_min"].values()):
                result["termination"] = "connected"
        return result


def overlay(review):
    """Local, zoomable world-tile view of the selected transfer incumbent."""
    t = review["transfer"]
    colors = {"iron-ore": "#73cdf8", "copper-ore": "#ffac69"}
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="-260 -280 520 558" width="1560" height="1674">',
             '<rect x="-260" y="-280" width="520" height="558" fill="#101c2c"/>',
             '<g font-family="sans-serif" font-size="4" fill="white">']
    title = f"{review['map']} · {t['modeled_spm']} modeled SPM · {len(t['routes'])} checked belts"
    parts.append(f'<text x="-250" y="-268" font-size="7">{title}</text>')
    warning = "Blocked services " + ", ".join(t["blocked_services"]) if t["blocked_services"] else "Selected circuits clear"
    parts.append(f'<text x="-250" y="-260">{warning} · {t["termination"]}</text>')
    for row in t.get("districts", review["districts"]):
        x, y, r, b = row["box"]
        parts.append(f'<rect x="{x}" y="{y}" width="{r-x}" height="{b-y}" fill="#37465a"/>')
        parts.append(f'<text x="{x}" y="{y-2}">{row["owner"]}</text>')
    for route in t["routes"]:
        color = colors[route["item"]]
        label = f"{route['source']} to {route['sink']} · {route['length']} tiles"
        parts.append(f'<g stroke="{color}" stroke-width=".2"><title>{label}</title>')
        for i in route["pair_indices"]:
            x,y,_ = route["tiles"][i]
            u,v,_ = route["tiles"][i+1]
            parts.append(f'<path d="M{x+.5} {y+.5}L{u+.5} {v+.5}" stroke="white" '
                         'stroke-width=".7" stroke-dasharray=".6 .4"/>')
        for x, y, d in route["tiles"]:
            parts.append(f'<rect x="{x}" y="{y}" width="1" height="1" fill="{color}"/>')
            parts.append(f'<path transform="translate({x+.5} {y+.5}) rotate({d*22.5})" '
                         'd="M0 .35V-.35M-.25 -.1L0 -.35 .25 -.1" stroke="#101c2c" fill="none"/>')
        parts.append('</g>')
    for p in t.get("ports", []):
        x, y = p["access"]
        label = p["id"]
        error = t.get("failures", {}).get(label)
        color = "#ff6879" if error else colors[p["item"]]
        parts.append(f'<circle cx="{x+.5}" cy="{y+.5}" r="1" fill="{color}"><title>'
                     f'{escape(label)} {escape(error or "")}</title></circle>')
        if p["kind"] == "input" or p["wagon"] == 1:
            parts.append(f'<text x="{x+2}" y="{y-2}" fill="{color}">{escape(label)}</text>')
    for i, (name, reason) in enumerate(t.get("failures", {}).items()):
        parts.append(f'<text x="-250" y="{262+i*5}">{escape(name)} · {escape(reason)}</text>')
    return "\n".join(parts + ["</g></svg>"])

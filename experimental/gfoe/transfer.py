"""Review-only ordinary belts between pinned wagon outputs and catalog 0 inlets."""
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from hashlib import sha256
from heapq import heappop, heappush
from itertools import product, permutations
from math import ceil, floor
from time import perf_counter
from xml.sax.saxutils import escape

from .extract import occupancy, pad
from .model import ENTITIES, LINE, ORES, PROFILES, RATIO, SCALE, check, overlaps, allocate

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
    def __init__(self, world, data):
        self.radius = world.radius
        self.revision = (world.digest, world.cliff_explosives)
        self.obstacles = world.obstacles
        m = dict(data["map"], tree_cells=[], rocks=[])
        if world.cliff_explosives:
            m["cliffs"] = []
        mask = occupancy(m, {"sites": []}, {"entities": []})
        self.free = [int(s, 16) for s in mask["free_hex"]]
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
    def __init__(self, grid, rows, ports):
        self.grid = grid
        self.ports = {p.id: p for p in ports}
        check(len(self.ports) == len(ports), "Duplicate port")
        self.revision = (grid.revision, tuple((r["owner"], tuple(r["box"]),
                         tuple(sorted(r["transform"].items()))) for r in rows), tuple(ports))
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


def check_transfer(snapshot, routes):
    """Replay stored directions, including both seams, independently of A*."""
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
            check(d in range(0, 16, 4) and step(p, d) ==
                  (path[i+1] if i+1 < len(path) else b.belt), "Invalid belt direction")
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


def route(snapshot, a, b, occupied, limits):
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
    first = (src, b.normal)
    queue = [(distance(src, dst), 0, first)]
    costs = {first: 0}
    parent = {}
    while queue:
        _, negative, state = heappop(queue)
        p, heading = state
        n = -negative
        if costs[state] != n:
            continue
        if limits.expanded >= limits.states:
            return None, "state budget exhausted"
        limits.expanded += 1
        if p == dst:
            path = []
            while state != first:
                cell, direction = state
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
        turns = (heading,) if state == first and len(end) == 1 else (
            heading, (heading+4)%16, (heading-4)%16)
        for d in turns:
            cell = step(p, d)
            if cell == dst and (d == a.normal or len(start) == 1 and d != (a.normal+8)%16):
                continue
            if cell != dst and not snapshot.available(cell, set(), occupied):
                continue
            nxt = cell, d
            if costs.get(nxt, n+2) <= n+1:
                continue
            costs[nxt] = n+1
            parent[nxt] = state
            heappush(queue, (n+1+distance(cell, dst), -n-1, nxt))
    return None, "no surface walk"


@dataclass
class Limits:
    trials: int = 64
    states: int = 250000
    expanded: int = 0
    attempted: int = 0

    def __post_init__(self):
        check(self.trials >= 0 and self.states >= 0, "Negative transfer budget")


def assignments(snapshot):
    inputs = [p for p in snapshot.ports.values() if p.kind == "input"]
    outputs = [p for p in snapshot.ports.values() if p.kind == "output"]
    options = {}
    reasons = {}
    for b in inputs:
        matching = [a for a in outputs if a.item == b.item and
                    snapshot.approaches[a.id] and a.capacity >= b.demand]
        if not snapshot.approaches[b.id]:
            reasons[b.id] = "blocked inlet approach"
        elif not matching:
            reasons[b.id] = "no eligible wagon approach or capacity"
        else:
            options[b] = matching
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
        build += len(r.tiles) - (0 if b.installed else estimated)
        haul += (len(r.tiles)-estimated)*r.flow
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
                prototype="transport-belt", tiles=route.tiles, length=len(route.tiles),
                grants={p.id: snapshot.approaches[p.id] for p in (a,b)}, preparation=prep)


class Coordinator:
    def __init__(self, world, data, services, request, limits):
        self.world = world
        start = perf_counter()
        self.grid = Grid(world, data)
        self.index_ms = round((perf_counter()-start)*1000, 1)
        self.routing_ms = 0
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

    def evaluate(self, key, rows, export):
        start = perf_counter()
        q = -key[0]
        selected = {service: self.services[service] for ore in ORES
                    for service, rate in allocate(self.world, self.request, ore, q*RATIO[ore])[0].items()
                    if rate}
        ports = endpoints(rows, selected, export, q)
        snapshot = Snapshot(self.grid, rows, ports)
        choices, reasons = assignments(snapshot)
        demands = {p.id for p in ports if p.kind == "input"}
        if self.best is None:
            amounts = quantities(snapshot, [], q)
            old, revised = costs(self.world, self.request, key, rows, snapshot, [])
            errors = {p: reasons.get(p, "budget exhausted") for p in sorted(demands)}
            self.best = (snapshot, rows, export, [], amounts, old, revised, errors)
        failed = set()
        tried = set()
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
                        candidate, error = route(snapshot, a, b, occupied, self.limits)
                        if error:
                            errors[b.id] = error
                            if not occupied and error in ("no surface walk", "approach collision"):
                                failed.add((a,b))
                            continue
                        self.cache[a,b] = candidate.tiles
                    routes.append(candidate)
                    occupied = check_transfer(snapshot, routes)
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
        self.routing_ms += (perf_counter()-start)*1000

    def exhausted(self):
        return self.limits.attempted >= self.limits.trials or self.limits.expanded >= self.limits.states

    def review(self):
        result = dict(format="gfoe-transfer-0.3", limits=asdict(self.limits),
                      runtime_ms=dict(index=self.index_ms, routing=round(self.routing_ms, 1)),
                      cache_hits=self.hits, skipped=self.skipped, skipped_fits=self.skipped_fits,
                      attempts=self.log,
                      termination="budget exhausted" if self.exhausted() else "shortlist exhausted",
                      routes=[], conditional_spm=0, verified_delivery_spm=None, sustained_spm=None)
        if self.best:
            snapshot, rows, export, routes, amounts, old, revised, errors = self.best
            check_transfer(snapshot, routes)
            result.update(amounts, districts=rows, partial_export=export,
                          missing_legs_cost="retain v0.2 estimates",
                          revision=sha256(repr(snapshot.revision).encode()).hexdigest(),
                          ports=[asdict(p) for p in snapshot.ports.values()],
                          routes=[describe(snapshot, r) for r in routes],
                          failures=errors, estimated=old, revised=revised)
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

"""Belts, inserters and the places where materials may enter or leave. Geometry only, no simulation."""
from collections import Counter, defaultdict
from fractions import Fraction
from math import floor

from ..engine import BURNER_KW
from ..rates import module_capacity
from .production import total

BELTS = {"transport-belt", "underground-belt", "splitter"}
RAILS = {"straight-rail", "legacy-straight-rail"}
CHESTS = {"container", "logistic-container"}
REQUESTERS = {"requester-chest", "buffer-chest"}
PIPES = {"pipe", "pipe-to-ground"}
MARKERS = {"constant-combinator", "display-panel"}      # placed in belt mouths to label a lane
# Where a drill facing north drops, from its center. Factorio 2.1.23 vector_to_place_result.
DRILLS = {"electric-mining-drill": (0, -1.85), "burner-mining-drill": (-.35, -1.3), "big-mining-drill": (0, -2.85)}
RANK = {"high": 0, "medium": 1, "low": 2}


def back(step):
    return -step[0], -step[1]


def move(tile, step, n=1):
    return tile[0] + step[0] * n, tile[1] + step[1] * n


def named(rows):
    """Item names from filter rows, whatever the blueprint version."""
    if isinstance(rows, dict):
        rows = [f for s in rows.get("sections", ()) for f in s.get("filters", ())]
    return {r["name"] for r in rows or () if isinstance(r, dict) and r.get("name")}


def switched(entity):
    """Circuit or logistic conditions that can stop an entity."""
    control = entity.raw.get("control_behavior") or {}
    return any(control.get(k) for k in ("circuit_enabled", "circuit_enable_disable", "connect_to_logistic_network",
                                        "circuit_set_recipe", "set_recipe", "circuit_set_filters"))


class Groups:
    """Union-find."""

    def __init__(self):
        self.parent = {}

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def join(self, a, b):
        self.parent[self.find(a)] = self.find(b)


class Site:
    """One blueprint as connected parts."""

    def __init__(self, blueprint, units, game, notes):
        self.blueprint, self.game, self.notes = blueprint, game, notes
        self.units = {u.entity.id: u for u in units}
        self.at, self.rails = {}, {}
        for e in blueprint.entities:
            if e.kind in RAILS and e.direction % 4 == 0:
                self.rails.update(dict.fromkeys(e.tiles, e))
            elif e.kind and "rail" in e.kind or e.kind in ("cargo-wagon", "fluid-wagon", "locomotive", "artillery-wagon"):
                continue
            else:
                for t in e.tiles:
                    if t in self.at:
                        notes.add("overlap", "Entities share a tile. The first one is used.", e.name)
                    self.at.setdefault(t, e)
        self.belts()
        self.inserters()
        self.contents()

    # Belts

    def belts(self):
        self.next, self.previous = defaultdict(set), defaultdict(set)
        self.pairs, self.lines = {}, Groups()
        pieces = [e for e in self.blueprint.entities if e.kind in BELTS]
        for e in pieces:
            self.lines.find(e.id)
            if not e.step:
                self.notes.add("belt-direction", "A belt piece is not facing north, east, south or west.", e.name)
        for e in pieces:
            if e.kind == "underground-belt" and e.raw.get("type") == "input" and e.step:
                for n in range(1, self.game.reach(e.name) + 1):
                    other = self.at.get(move(e.tiles[0], e.step, n))
                    if other and other.name == e.name and other.direction == e.direction:
                        if other.raw.get("type") == "output":
                            self.pairs[e.id] = other
                            self.pairs[other.id] = e
                            self.link(e, other)
                        break
        for e in pieces:
            if e.step and not (e.kind == "underground-belt" and e.raw.get("type") == "input"):
                for tile in e.tiles:
                    other = self.at.get(move(tile, e.step))
                    if other and other.kind in BELTS and other.step and self.accepts(other, e.step):
                        self.link(e, other)
        self.pieces = {e.id: e for e in pieces}
        self.members = defaultdict(list)
        for e in pieces:
            self.members[self.lines.find(e.id)].append(e)

    def link(self, a, b):
        self.next[a.id].add(b.id)
        self.previous[b.id].add(a.id)
        self.lines.join(a.id, b.id)

    @staticmethod
    def accepts(piece, step):
        """Can a belt moving by `step` run into this piece?"""
        if piece.kind == "splitter":
            return step == piece.step
        if piece.raw.get("type") == "output":
            return step not in (piece.step, back(piece.step))
        return step != back(piece.step)

    def reach(self, start, links):
        seen, stack = {start}, [start]
        while stack:
            for n in links[stack.pop()]:
                if n not in seen:
                    seen.add(n)
                    stack.append(n)
        return seen

    # Inserters

    def node(self, tile):
        """What an inserter touches: ("unit" | "belt" | "chest" | "rail" | "other" | "none", key)."""
        e = self.at.get(tile)
        if e is None:
            return ("rail", tile) if tile in self.rails else ("none", tile)
        if e.id in self.units:
            return "unit", e.id
        if e.kind in BELTS:
            return "belt", e.id
        return ("chest" if e.kind in CHESTS else "other"), e.id

    def inserters(self):
        self.moves = []                 # (inserter, from node, to node)
        for e in self.blueprint.entities:
            if e.kind != "inserter":
                continue
            if not e.step or "pickup_position" in e.raw or "drop_position" in e.raw:
                self.notes.add("inserter-reach", "A turned or adjusted inserter is not followed.", e.name)
                continue
            n = 2 if e.name == "long-handed-inserter" else 1
            # An inserter faces its pickup tile.
            self.moves.append((e, self.node(move(e.tiles[0], e.step, n)), self.node(move(e.tiles[0], back(e.step), n))))
        self.drills = 0
        for e in self.blueprint.entities:
            if e.name in DRILLS and e.step:
                (dx, dy), (sx, sy) = DRILLS[e.name], e.step
                target = self.node((floor(e.x - dx * sy - dy * sx), floor(e.y + dx * sx - dy * sy)))
                if target[0] in ("belt", "chest", "unit"):
                    self.drills += 1
                    self.moves.append((e, ("mine", e.id), target))
        self.into, self.out = defaultdict(list), defaultdict(list)
        for m in self.moves:
            self.out[m[1]].append(m)
            self.into[m[2]].append(m)

    def filtered(self, inserter):
        if inserter.raw.get("filter_mode") == "blacklist" or inserter.raw.get("use_filters") is False:
            return set()
        return named(inserter.raw.get("filters"))

    def key(self, node):
        """Belt pieces of one connected line share their contents."""
        return ("line", self.lines.find(node[1])) if node[0] == "belt" else node

    # Materials

    def stored(self, chest):
        """Everything machines put into a chest."""
        return {i for m in self.into[chest] for i in self.units[m[1][1]].solids_out}

    def closed(self, chest):
        """A plain chest that only machines with known recipes fill holds nothing else."""
        return bool(self.into[chest]) and self.at_id(chest[1]).kind == "container" and all(
            m[1][0] == "unit" and self.units[m[1][1]].recipe for m in self.into[chest])

    def contents(self):
        """Items known to be dropped on, or needed from, each line and chest. Unproven items stay out."""
        self.drops, self.unclear = defaultdict(set), set()
        for e, source, target in self.moves:
            place = self.key(target)
            if place[0] not in ("line", "chest"):
                continue
            unit, chosen = self.units.get(source[1]) if source[0] == "unit" else None, self.filtered(e)
            if unit and unit.recipe:
                self.drops[place] |= unit.solids_out & chosen if chosen else unit.solids_out
            elif source[0] == "chest" and self.closed(source):
                self.drops[place] |= self.stored(source)
            elif chosen:
                self.drops[place] |= chosen
            else:
                self.unclear.add(place)
        for e in self.blueprint.entities:
            if e.kind == "logistic-container" and e.name in REQUESTERS:
                self.drops["chest", e.id] |= named(e.raw.get("request_filters"))

        self.needs, self.open = defaultdict(set), defaultdict(set)
        for id_, unit in self.units.items():
            feeds = self.into["unit", id_]
            places = {}
            for e, source, _ in feeds:
                places.setdefault(self.key(source), set()).update(self.filtered(e))
            lines = [p for p in places if p[0] in ("line", "chest")]
            if not unit.recipe:
                for p in lines:
                    self.open[p].add(None)
                continue
            missing, unsolved = set(unit.solids_in), []
            for p in places:
                if p[0] == "unit":
                    missing -= self.units[p[1]].solids_out
                elif p[0] == "chest" and self.closed(p):
                    missing -= self.stored(p)
                elif places[p]:
                    self.needs[p] |= places[p] & unit.solids_in
                    missing -= places[p]
                else:
                    unsolved.append(p)
            # Items dropped on one of these lines inside the blueprint need no other source.
            for p in unsolved:
                here = missing & self.drops[p]
                self.needs[p] |= here
            missing -= set().union(*(self.drops[p] for p in unsolved)) if unsolved else set()
            if unit.entity.name in BURNER_KW:
                for p in unsolved:      # fuel shares one of these, so no list of items is complete
                    self.open[p] |= missing | {None}
            elif missing and len(unsolved) == 1 and unsolved[0][0] in ("line", "chest"):
                self.needs[unsolved[0]] |= missing
            elif missing:
                for p in unsolved:
                    self.open[p] |= missing

    # Interfaces

    def clear(self, tile, step):
        """(edge, open): nothing beyond this tile, and nothing but markers in the blueprint on the way out."""
        path = list(self.path(tile, step))
        return not path, all(e.kind in MARKERS for e in path if e)

    def path(self, tile, step):
        """What stands on each tile from here to the edge, None for an empty tile."""
        b, t = self.blueprint.box, move(tile, step)
        while b.left <= t[0] < b.right and b.top <= t[1] < b.bottom:
            yield self.at.get(t) or self.rails.get(t)
            t = move(t, step)

    def way(self, piece, tile, step, tunnel):
        """How a belt mouth reaches the outside, or None, and the items shown by a marker standing in it."""
        edge, open_ = self.clear(tile, step)
        marks = set()
        if open_:
            for marker in filter(None, self.path(tile, step)):
                control = marker.raw.get("control_behavior") or {}
                marks |= named(control.get("sections") or control.get("filters")) | {
                    f["signal"]["name"] for f in control.get("filters") or () if f.get("signal", {}).get("name")}
        if tunnel and piece.id not in self.pairs and (tunnel == "input") == (step == piece.step):
            far, b = move(tile, step, self.game.reach(piece.name)), self.blueprint.box
            beyond = not (b.left <= far[0] < b.right and b.top <= far[1] < b.bottom)
            return ("tunnels towards a partner outside" if beyond else None), marks
        return ("at the edge" if edge else "with a clear way out" if open_ else None), marks

    def port(self, kind, medium, tile, step, confidence, evidence, **more):
        half = step or (0, 0)
        return dict(dict(kind=kind, medium=medium, status="candidate",
                         position=[tile[0] + .5 + half[0] / 2, tile[1] + .5 + half[1] / 2],
                         normal=list(step) if step else None, items=None, possible_items=[], transport=None,
                         capacity_per_min=None, confidence=confidence, evidence=evidence), **more)

    def touching(self, pieces):
        """Inserter drops onto and pickups from these pieces, and the machines behind them."""
        drops = [m for p in pieces for m in self.into["belt", p]]
        takes = [m for p in pieces for m in self.out["belt", p]]
        return drops, takes, ({m[1][1] for m in drops if m[1][0] == "unit"} | {m[2][1] for m in takes if m[2][0] == "unit"})

    def belt_ports(self):
        ports = []
        self.blind = []                 # undergrounds without a partner here or beside the blueprint
        self.stray = []                 # line starts inside the blueprint that something draws from
        for e in self.pieces.values():
            if not e.step:
                continue
            tunnel = e.raw.get("type") if e.kind == "underground-belt" else None
            for kind, step, links in (("in", back(e.step), self.previous), ("out", e.step, self.next)):
                entrance = kind == "in"
                if tunnel == ("output" if entrance else "input") and e.id in self.pairs:
                    continue
                if e.kind != "splitter" and links[e.id]:
                    continue
                direction = self.next if entrance else self.previous
                drops, takes, machines = self.touching(self.reach(e.id, direction))
                for tile in e.tiles:
                    beyond = self.at.get(move(tile, step))
                    if beyond and beyond.id in links[e.id]:
                        continue
                    way, marks = self.way(e, tile, step, tunnel)
                    if not way:
                        if entrance and takes and not drops and e.kind != "splitter":
                            self.stray.append(e)
                        elif tunnel:
                            self.blind.append(e)
                        continue
                    used, wrong = (takes, drops) if entrance else (drops, takes)
                    if used or not wrong:
                        level = "high" if way == "at the edge" and e.kind != "splitter" and not tunnel else "medium"
                        reason = ("Inserters pick up downstream." if entrance else "Inserters drop upstream.") \
                            if used else "The line only transports."
                    else:
                        level = "low"
                        reason = ("Nothing downstream picks up from it. It may continue a line from another copy."
                                  if entrance else "Nothing upstream drops onto it. It may pass supply to another copy.")
                    if level == "high" and self.mixed_use(e):
                        level = "medium"
                    if marks:
                        reason += f" A marker in the mouth shows {', '.join(sorted(marks))}."
                    rate = self.game.belt_rate(e.name)
                    ports.append(self.port(
                        kind, "belt", tile, step, level,
                        f"Belt {'start' if entrance else 'end'} {way}. {reason}", transport=e.name,
                        capacity_per_min=None if rate is None else str(rate), machines=len(machines),
                        connected_to_production=bool(machines), marks=marks, line=self.lines.find(e.id)))
        real = defaultdict(set)
        for p in ports:
            if p["confidence"] != "low":
                real[p["line"]].add(p["kind"])
        for p in ports:
            place = ("line", p["line"])
            made, need, unsure = self.drops[place], self.needs[place], self.open[place]
            if p["kind"] == "in":
                found = need - made
                sure = found and not unsure and place not in self.unclear
                possible = found | (unsure - {None})
            else:
                found = made
                sure = found and "in" not in real[p["line"]] and place not in self.unclear
                possible = made | (need if "in" in real[p["line"]] else set())
            if sure and p["confidence"] != "low":
                p["items"] = sorted(found)
            else:
                p["possible_items"] = sorted(possible | p["marks"])
            del p["marks"]
        return ports

    def mixed_use(self, piece):
        """Machines both fill and draw from this line, so what crosses the edge is less certain."""
        line = {e.id for e in self.members[self.lines.find(piece.id)]}
        drops, takes, _ = self.touching(line)
        return bool(drops) and bool(takes)

    def grouped(self, rows):
        """One interface per kind, medium and material, with every position."""
        groups = {}
        for row in rows:
            key = (row["kind"], row["medium"], row["transport"], tuple(row["items"] or ()), row["confidence"])
            if key in groups:
                groups[key]["positions"].append(row["position"])
            else:
                groups[key] = dict(row, positions=[row["position"]])
        return list(groups.values())

    def solids(self, node, fallback=()):
        """Materials an inserter takes from a node, or None."""
        unit = self.units.get(node[1]) if node[0] == "unit" else None
        found = unit.solids_out if unit else self.drops.get(self.key(node), set()) if self.key(node) not in self.unclear else ()
        return sorted(found or fallback) or None

    def other_ports(self):
        rows = []
        for e, source, target in self.moves:
            tile, chosen = e.tiles[0], sorted(self.filtered(e)) or None
            for node, other, kind in ((source, target, "in"), (target, source, "out")):
                if node[0] == "rail":
                    items = chosen or (self.solids(other) if kind == "out" else None)
                    rows.append(self.port(kind, "train", tile, None, "high", "Inserter between a wagon position and "
                                          f"{'the factory' if kind == 'in' else 'the train'}.", items=items, transport=e.name))
                elif node[0] == "none" and other[0] != "none":
                    outside = self.clear(tile, e.step if kind == "in" else back(e.step))[1]
                    unit = self.units.get(other[1]) if other[0] == "unit" else None
                    items = chosen or (self.solids(other) if kind == "out" else None)
                    possible = sorted(unit.solids_in) if unit and kind == "in" and not items else []
                    rows.append(self.port(kind, "inserter", tile, None, "medium" if outside else "low",
                                          f"Inserter {'picks up from' if kind == 'in' else 'drops on'} an empty tile"
                                          f"{'' if outside else ' inside the blueprint'}.",
                                          items=items, possible_items=possible, transport=e.name))
        for e in self.blueprint.entities:
            if e.kind in CHESTS:
                place = ("chest", e.id)
                drops, takes = self.into[place], self.out[place]
                logistic = e.kind == "logistic-container"
                made = sorted(self.drops[place]) if place not in self.unclear else []
                if logistic and e.name in REQUESTERS:
                    asked = sorted(named(e.raw.get("request_filters")))
                    rows.append(self.port("in", "logistic", e.tiles[0], None, "high" if takes else "medium",
                                          "Chest requests items from robots.", items=asked or None, transport=e.name))
                elif logistic:
                    sends = e.name != "storage-chest"
                    rows.append(self.port("out" if sends else "bidirectional", "logistic", e.tiles[0], None,
                                          "high" if drops and sends else "medium", "Chest offers items to robots.",
                                          items=made or None, transport=e.name))
                elif bool(drops) != bool(takes):
                    kind, need = ("out", made) if drops else ("in", sorted(self.needs[place] if not self.open[place] else ()))
                    rows.append(self.port(kind, "chest", e.tiles[0], None, "medium",
                                          "Chest is filled and never emptied here." if drops else
                                          "Chest is emptied and never filled here.", items=need or None, transport=e.name))
        for e in self.blueprint.entities:
            if e.kind == "pump" and e.step:
                front = max(e.tiles, key=lambda t: t[0] * e.step[0] + t[1] * e.step[1])
                rear = min(e.tiles, key=lambda t: t[0] * e.step[0] + t[1] * e.step[1])
                for kind, tile in (("out", move(front, e.step)), ("in", move(rear, back(e.step)))):
                    if tile in self.rails:
                        rows.append(self.port(kind, "train", front, None, "medium", "Pump next to a rail.", transport=e.name))
        return self.grouped(rows)

    def pipe_ports(self):
        """Open pipe ends. A fluid is named only when the whole blueprint handles exactly one."""
        links, groups = defaultdict(set), Groups()
        pipes = [e for e in self.blueprint.entities if e.kind in PIPES]
        for e in pipes:
            groups.find(e.id)

        def opens(e, step):
            return e.kind == "pipe" or e.step == step

        tunnels = set()
        for e in pipes:
            if e.kind == "pipe-to-ground" and e.step:
                for n in range(1, self.game.reach(e.name) + 1):
                    other = self.at.get(move(e.tiles[0], back(e.step), n))
                    if other and other.name == e.name and other.step in (e.step, back(e.step)):
                        if other.step == back(e.step):
                            links[e.id].add(other.id)
                            tunnels.add(e.id)
                            groups.join(e.id, other.id)
                        break
            for step in ((0, -1), (1, 0), (0, 1), (-1, 0)):
                other = self.at.get(move(e.tiles[0], step))
                if other and other.kind in PIPES and opens(e, step) and opens(other, back(step)):
                    links[e.id].add(other.id)
                    groups.join(e.id, other.id)
        rated = [u for u in self.units.values() if u.recipe]
        used = {i for u in rated for i in u.recipe.fluids}
        made = {p.name for u in rated for p in u.recipe.products if p.fluid}
        only = used | made if len(used | made) == 1 else set()
        single = len({groups.find(e.id) for e in pipes}) == 1
        ports = []
        for e in pipes:
            sides = [e.step] if e.kind == "pipe-to-ground" else [(0, -1), (1, 0), (0, 1), (-1, 0)]
            if e.kind == "pipe-to-ground" and e.id not in tunnels and e.step:
                sides = [back(e.step)]
            tile = e.tiles[0]
            solid = [s for s in sides if s and self.at.get(move(tile, s))]
            for step in sides:
                if not step or step in solid or not self.clear(tile, step)[0]:
                    continue
                if e.kind == "pipe" and solid != [back(step)]:
                    continue
                known = bool(only) and single and not (used and made)
                ports.append(self.port(("in" if used else "out") if known else "unknown", "pipe", tile, step,
                                       "medium" if known else "low",
                                       "Open pipe end at the edge. " + ("The blueprint handles one fluid." if known else
                                       "The direction and fluid are not known."),
                                       items=sorted(only) if known else None, possible_items=[] if known else sorted(used | made),
                                       transport=e.name))
        return ports

    def interfaces(self):
        ports = self.belt_ports() + self.pipe_ports() + self.other_ports()
        order = {"in": 0, "out": 1}
        return sorted(ports, key=lambda p: (RANK[p["confidence"]], order.get(p["kind"], 2), p["medium"], p["position"][1],
                                            p["position"][0], p["normal"] or [], p["items"] or []))

    # Findings

    def findings(self, ports):
        rows = []

        def add(code, message, entities, **more):
            rows.append(dict(code=code, message=message, count=len(entities),
                             positions=[[e.x, e.y] for e in entities[:5]], **more))

        idle = {"no way in": [], "no way out": []}
        for id_, u in sorted(self.units.items()):
            if u.recipe:
                if u.solids_in and not self.into["unit", id_]:
                    idle["no way in"].append(u.entity)
                if u.solids_out and not self.out["unit", id_]:
                    idle["no way out"].append(u.entity)
        for what, entities in idle.items():
            if entities:
                add("machine-disconnected", f"Machines with {what} for solid items by inserter.", entities)
        if self.stray:
            add("belt-without-source", "Machines draw from a line that starts inside the blueprint and nothing fills it.",
                self.stray)
        if self.blind:
            add("underground-unpaired", "Underground pieces without a partner in reach.", self.blind)

        self.lids = {}                              # line -> share of its load the ports can carry
        for line, load, kind in self.loads():
            gates = [p for p in ports if p["medium"] == "belt" and p["line"] == line and p["kind"] == kind
                     and p["confidence"] != "low" and p["capacity_per_min"]]
            room = sum(Fraction(p["capacity_per_min"]) for p in gates)
            if gates and load > room:
                self.lids[line, kind] = room / load
                add("belt-over-capacity", f"Full {'output' if kind == 'out' else 'supply'} needs more than its belt "
                    "ports carry.", [self.pieces[line]], load_per_min=str(load), capacity_per_min=str(room))

        groups = Groups()
        for id_ in self.units:
            groups.find(("unit", id_))
        for _, a, b in self.moves:
            if a[0] in ("unit", "belt", "chest") and b[0] in ("unit", "belt", "chest"):
                groups.join(self.key(a), self.key(b))
        sections = {groups.find(("unit", id_)) for id_ in self.units}
        return sorted(rows, key=lambda r: (r["code"], r["message"], r["positions"])), len(sections)

    def loads(self):
        """(line, items/min, kind) where every machine's whole flow of an item uses that one line."""
        flows = defaultdict(Fraction)
        for id_, u in self.units.items():
            if u.made is None:
                continue
            targets = {self.key(m[2]) for m in self.out["unit", id_]}
            if len(targets) == 1 and next(iter(targets))[0] == "line":
                flows[next(iter(targets))[1], "out"] += sum(u.made[i] for i in u.solids_out)
            for i in u.solids_in:
                places = {self.key(m[1]) for m in self.into["unit", id_]}
                having = [p for p in places if i in self.needs.get(p, ())]
                direct = any(p[0] == "unit" and i in self.units[p[1]].solids_out for p in places)
                if len(having) == 1 and having[0][0] == "line" and not direct:
                    flows[having[0][1], "in"] += u.used[i]
        for (line, kind), load in sorted(flows.items()):
            opposite = "in" if kind == "out" else "out"
            if not flows.get((line, opposite)):     # a shared line balances inside
                yield line, load, kind

    def limited(self, ports):
        """An upper bound from belts and internal feeds, only when every connection is understood."""
        def no(reason):
            return dict(established=False, rates={}, limited_by=None, reason=reason)

        units = list(self.units.values())
        if not units or any(u.made is None for u in units):
            return no("Some machines have no rate.")
        if self.unclear or any(p["items"] is None for p in ports if p["medium"] == "belt" and p["confidence"] != "low"):
            return no("Some materials or connections are not determined.")
        made, used = total(units, "made"), total(units, "used")
        final = [i for i in made if i not in used]
        if len(final) != 1 or len({u.recipe_name for u in units if final[0] in u.made}) != 1:
            return no("There is not one final product with one recipe.")
        product = final[0]
        if any(not self.out["unit", u.entity.id] or (u.solids_in and not self.into["unit", u.entity.id]) for u in units):
            return no("Some machines are not connected.")
        if any(p["kind"] == "in" and set(p["items"] or ()) & made.keys() for p in ports):
            return no("An internal item can also come from outside.")
        maker = next(u for u in units if product in u.made)
        feeds = {i: maker.used[i] / maker.made[product] for i in made if i != product}
        if any(not maker.used.get(i) for i in made if i != product) or any(
                i in u.used for u in units if product not in u.made for i in made):
            return no("Internal items pass through more than one step.")
        capacity = module_capacity(product, dict(made), feeds)
        rate, cause = Fraction(capacity.limited), capacity.bottleneck
        for (_, kind), share in sorted(self.lids.items()):
            if made[product] * share < rate:
                rate, cause = made[product] * share, "belt " + ("supply" if kind == "in" else "output")
        return dict(established=True, rates={product: str(rate)}, limited_by=None if rate == made[product] else cause,
                    reason="Upper bound from belt ports and internal supply. Inserters, lanes, fluids and power are not checked.")

    def conditional(self):
        """Machines that will stop by design: conditions, robot supply, or output into chests."""
        ids = set()
        for id_, u in self.units.items():
            around = self.into["unit", id_] + self.out["unit", id_]
            stops = switched(u.entity) or any(switched(m[0]) for m in around)
            stops = stops or any(m[2][0] == "chest" and not self.out[m[2]] for m in self.out["unit", id_])
            stops = stops or any(m[1][0] == "chest" and self.at_id(m[1][1]).name in REQUESTERS for m in self.into["unit", id_])
            if stops:
                ids.add(id_)
        return ids

    def at_id(self, id_):
        if not hasattr(self, "_ids"):
            self._ids = {e.id: e for e in self.blueprint.entities}
        return self._ids[id_]

    def belts_summary(self):
        kinds = Counter(e.kind for e in self.pieces.values())
        return dict(pieces=len(self.pieces), segments=len(self.members), underground_pairs=len(self.pairs) // 2,
                    splitters=kinds["splitter"], tiers=dict(sorted(Counter(e.name for e in self.pieces.values()).items())))

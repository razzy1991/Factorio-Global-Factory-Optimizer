"""Nauvis research slice. Rates are integer items per simulated minute."""
import hashlib
import json
import math
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path

ORES = ("iron-ore", "copper-ore")
RATIO = dict(zip(ORES, (2, 1)))   # one gear and one copper plate per automation pack
LINE = 900                        # 48 stone furnaces, one assumed 15/s line
LANES = 4                         # four wagon outputs, one pooled unloading district per ore
ENTITIES = 348                    # catalog index 0
# Quarter units of cost per 900 item-tiles/min, penalty for no spare footprint.
PROFILES = {"frugal": (0, 0), "balanced": (4, 60), "haul": (16, 60), "growth": (4, 300)}
SCALE = 4 * LINE


def check(ok, message):
    if not ok:
        raise ValueError(message)


def ceildiv(n, d):
    return (n + d - 1) // d


def overlaps(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


@dataclass(frozen=True, order=True)
class Bank:
    """Modules added to the right or down. Turn rotates each module clockwise."""
    x: int
    y: int
    turn: int
    built: int
    spare: int = 0

    @property
    def box(self):
        span = 13 * (self.built + self.spare) - 2
        w, h = (55, span) if self.turn % 2 else (span, 55)
        return (self.x, self.y, self.x + w, self.y + h)

    def ports(self, i):
        x, y = self.x, self.y
        if self.turn % 2:
            y += 13 * i
        else:
            x += 13 * i
        # Catalog 0 has both candidate ports on its south face.
        return [((x + 6.5, y + 55), (x + 5.5, y + 55)),
                ((x, y + 6.5), (x, y + 5.5)),
                ((x + 4.5, y), (x + 5.5, y)),
                ((x + 55, y + 4.5), (x + 55, y + 5.5))][self.turn]


@dataclass(frozen=True)
class Request:
    spm: int = 720
    minutes: int = 120
    feed: int = 1800        # assumed sustainable rate per selected patch
    coal: int = 400         # available to these districts at the gate, items/min
    budget: int = 10000     # new district entities plus estimated belt tiles
    sites: int = 32         # shortlist per product and size
    preference: str = "balanced"
    area: tuple | None = None   # assisted search window for new banks only

    def __post_init__(self):
        for field in ("spm", "minutes", "feed", "coal", "budget", "sites"):
            n = getattr(self, field)
            check(type(n) is int and n >= (1 if field in ("minutes", "sites") else 0),
                  f"Invalid {field}")
        check(self.preference in PROFILES, "Unknown preference")
        if self.area is not None:
            x, y, r, b = self.area
            check(x < r and y < b, "Empty search area")


class World:
    def __init__(self, name, cliff_explosives=False, fixtures=None):
        check(name in ("user", "imported"), "Unknown replay")
        self.name = name
        self.fixtures = Path(fixtures) if fixtures else Path(__file__).parent / "data"
        raw = (self.fixtures / f"{name}.json").read_bytes()
        data = json.loads(raw)
        check(data["format"] == "gfoe-replay-1" and data["surface"] == "nauvis",
              "Unsupported fixture")
        self.dataset = data["dataset"]
        terrain = (self.fixtures / f"{name}.terrain.json").read_bytes()
        layers = json.loads(terrain)
        check(layers["dataset"] == self.dataset, "Terrain replay mismatch")
        self.digest = hashlib.sha256((raw + terrain).replace(b"\r\n", b"\n")).hexdigest()
        self.supply = data["supply"]
        self.reference = data["reference"]
        self.warnings = data["proposal"]["warnings"]
        self.radius = data["window"]["radius"]
        self.obstacles = layers["obstacles"]
        self.cliff_explosives = cliff_explosives
        self.rows = [int(s, 16) for s in layers["free_hex"]]
        if not cliff_explosives:
            for x, y, r, b in self.obstacles["cliffs"]:
                l = max(0, math.floor(x) + self.radius)
                mask = ((1 << (math.ceil(r) + self.radius - l)) - 1) << l
                for j in range(max(0, math.floor(y) + self.radius),
                               min(len(self.rows), math.ceil(b) + self.radius)):
                    self.rows[j] &= ~mask
        self.hubs = {ore: tuple(sum(a) / LANES for a in zip(*s["outputs"]))
                     for ore, s in self.supply.items()}

    def clear(self, box):
        x, y, r, b = (i + self.radius for i in box)
        if not (0 <= x < r <= 2 * self.radius and 0 <= y < b <= 2 * self.radius):
            return False
        bits = ((1 << (r - x)) - 1) << x
        return all((row & bits) == bits for row in self.rows[y:b])

    def distances(self, ore, bank):
        def leg(a, b):
            return math.ceil(abs(a[0] - b[0]) + abs(a[1] - b[1]))

        for i in range(bank.built):
            inlet, outlet = bank.ports(i)
            yield leg(self.hubs[ore], inlet) + leg(outlet, self.reference)

    @cached_property
    def candidates(self):
        """Compute the reusable terrain screen and independent shortlisting ranks."""
        groups = {(ore, k, spare): [] for ore in ORES for k in range(1, LANES + 1)
                  for spare in range(2)}
        for x in range(-self.radius, self.radius, 8):
            for y in range(-self.radius, self.radius, 8):
                for axis in range(2):
                    for slots in range(1, LANES + 1):
                        if not self.clear(Bank(x, y, axis, slots).box):
                            break  # longer rows contain this footprint
                        for turn in (axis, axis + 2):
                            for spare in range(min(2, slots)):
                                bank = Bank(x, y, turn, slots - spare, spare)
                                for ore in ORES:
                                    rank = sum(self.distances(ore, bank))
                                    groups[ore, bank.built, spare].append((rank, bank))
        return {k: [bank for _, bank in sorted(v)] for k, v in groups.items()}


def validate_locks(world, locked):
    check(set(locked) == set(ORES), "Expected one list per material")
    boxes = []
    for banks in locked.values():
        for bank in banks:
            check(all(type(n) is int for n in vars(bank).values()) and 0 <= bank.turn < 4
                  and 1 <= bank.built <= LANES and bank.spare in (0, 1), "Invalid bank")
            check(world.clear(bank.box), "Bank overlaps protected or unknown tiles")
            check(not any(overlaps(bank.box, b) for b in boxes), "Overlapping banks")
            boxes.append(bank.box)
        check(sum(b.spare for b in banks) <= 1 and
              sum(b.spare + b.built for b in banks) <= LANES, "Too many lanes or spares")


def locks(world, prior=None):
    if prior is None:
        return {ore: () for ore in ORES}
    check(prior["format"] == "gfoe-proposal-1" and prior["dataset"] == world.dataset
          and prior["fixture_sha256"] == world.digest, "Prior belongs to a different replay")
    frozen = {ore: tuple(Bank(**b) for b in banks) for ore, banks in prior["banks"].items()}
    validate_locks(world, frozen)
    return frozen


def offers(world, req, ore):
    """Merit order is optimal for this single sink with linear costs and no fixed fees."""
    return sorted((p["haul"], p["id"], min(req.feed, p["stock"] // req.minutes))
                  for p in world.supply[ore]["patches"])


def limits(world, req):
    caps = {"target": req.spm, "coal": req.coal * 125 // 27}
    for ore in ORES:
        caps[ore + " supply"] = sum(u for _, _, u in offers(world, req, ore)) // RATIO[ore]
        caps[ore + " ports"] = LANES * LINE // RATIO[ore]
    return caps


def allocate(world, req, ore, demand):
    flows = {}
    cost = 0
    for haul, source, capacity in offers(world, req, ore):
        flow = min(demand, capacity)
        flows[source] = flow
        cost += haul * flow
        demand -= flow
    check(demand == 0, "Insufficient ore")
    return flows, cost


def layouts(world, req, frozen, ore, demand):
    """Use installed capacity first. Try consuming an owned spare or leaving it locked."""
    old = frozen[ore]
    count = sum(b.built for b in old)
    extra = ceildiv(demand, LINE) - count
    if extra <= 0:
        yield old
        return
    occupied = [b.box for banks in frozen.values() for b in banks]
    for extend in (False, True):
        base = old
        if extend:
            if not any(b.spare for b in old):
                continue
            base = tuple(replace(b, built=b.built + b.spare, spare=0) for b in old)
        k = extra - int(extend)
        if not k:
            yield base
            continue
        remaining = LANES - sum(b.built + b.spare for b in base) - k
        if remaining < 0:
            continue
        spare_allowed = remaining > 0 and not any(b.spare for b in base)
        # Alternate compact and expandable rows so both survive truncation.
        choices = [iter(world.candidates[ore, k, spare]) for spare in range(1 + spare_allowed)]
        taken = 0
        while choices and taken < req.sites:
            for stream in choices.copy():
                for bank in stream:
                    x, y, r, b = bank.box
                    if req.area:
                        left, top, right, bottom = req.area
                        if x < left or y < top or r > right or b > bottom:
                            continue
                    if not any(overlaps(bank.box, box) for box in occupied):
                        yield base + (bank,)
                        taken += 1
                        break
                else:
                    choices.remove(stream)
                if taken == req.sites:
                    break

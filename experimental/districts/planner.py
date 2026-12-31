"""Turn a calculated production plan into modular districts. No positions, routes or blueprints."""
import math
from collections import Counter
from dataclasses import asdict, dataclass, field
from fractions import Fraction

from .contract import check, count, load, number

FORMAT = "gfoe-districts-provisional-1"
WEIGHTS = {"construction": 0.20, "logistics": 0.35, "space": 0.15, "expandability": 0.30}
EPS = 1e-6
# Tiles. END, GAP and the strip depth reproduce smelter catalog 0: 48 stone furnaces in 55 x 11.
END, GAP = 7, 2
CORRIDOR, ACCESS = 4, 4         # assumed space between columns and around a district
MALL_SLOTS, MALL_INPUTS = 12, 4     # one mixed row fed by two belts with an item per lane
WAGON = 40                          # stacks in a cargo wagon
# Which districts may take in a step of each category. Everything else keeps its own district.
HOSTS = {"manufacturing": ("manufacturing", "science", "mall"), "processing": ("processing",)}


@dataclass(frozen=True)
class Policy:
    belt: int = 900             # items/min on one belt, as in gfoe.model.LINE
    growth: float = 0.5         # output increase the reserved space must allow
    max_slots: int = 48         # machines in one module
    seed_machines: int = 96     # science or mall machines sharing one district
    weights: dict = field(default_factory=lambda: dict(WEIGHTS))
    placement: dict = field(default_factory=dict)   # step id -> "central" or "distributed"

    def __post_init__(self):
        check(number(self.belt, strict=True), "Invalid belt")
        check(number(self.growth), "Invalid growth")
        check(count(self.max_slots, 2) and count(self.seed_machines, 1), "Invalid module or district limit")
        check(set(self.weights) == set(WEIGHTS) and all(number(w) for w in self.weights.values()),
              "Invalid weights")
        check(set(self.placement.values()) <= {"central", "distributed"}, "Invalid placement")


def up(n):
    return math.ceil(n if isinstance(n, Fraction) else n - EPS)


def positive(n):
    return n > (0 if isinstance(n, Fraction) else EPS)


def display(n):
    # Keep small positive values even below the usual display precision.
    return float(round(n, 6) or n)


def even(n):
    return n + n % 2


class Planner:
    def __init__(self, raw, policy, instances=False, beside=()):
        self.plan, self.policy, self.instances, self.beside = load(raw), policy, instances, beside
        self.steps = {s["id"]: s for s in self.plan["steps"]}
        unknown = set(policy.placement) - set(self.steps)
        check(not unknown, f"Placement for unknown step {', '.join(sorted(unknown))}")
        self.unavailable = set()
        self.frozen = set()
        self.prior_order = ()
        self.homes = {}             # district id -> {"kind", "parts": [part]}
        self.left = {id: 1 for id in self.steps}
        self.idle, self.consumed = {}, Counter()
        for item, row in self.plan.get("reused", {}).items():
            self.idle[item] = Fraction(row["output"])
            self.consumed.update({k: Fraction(v) for k, v in row["inputs"].items()})
        for item, rate in self.plan.get("available", {}).items():
            self.idle[item] = self.idle.get(item, 0) + Fraction(rate)
        self.decisions, self.warnings = [], []

    # Material accounting

    def solid(self, items):
        return [i for i in items if i not in self.plan["fluids"]]

    def ratio(self, step):
        """Solid items out per solid item in. Above 1 the recipe expands what has to be moved."""
        into = sum(step["inputs"][i] for i in self.solid(step["inputs"]))
        return sum(step["outputs"][i] for i in self.solid(step["outputs"])) / into if into else None

    def expands(self, step):
        return (self.ratio(step) or 0) > 1 + EPS

    def net(self, home):
        """Items made minus items used inside one district."""
        total = {}
        for part in self.homes[home]["parts"]:
            for sign, side in ((1, "outputs"), (-1, "inputs")):
                for item, rate in part["step"][side].items():
                    total[item] = total.get(item, 0) + sign * rate * part["share"]
        return {item: rate for item, rate in total.items() if positive(abs(rate))}

    def lines(self, item, rate):
        if not positive(rate):
            return 0
        return 1 if item in self.plan["fluids"] else up(rate / self.policy.belt)

    def grows(self, item, rate):
        """1 if the planned growth needs another belt on this link."""
        return int(self.lines(item, rate * (1 + self.policy.growth)) > self.lines(item, rate))

    # Module footprints

    def strip(self, step, slots, direct):
        w, h = step["machine_size"]
        inputs = [i for i in self.solid(step["inputs"]) if i not in direct]
        outputs = [i for i in self.solid(step["outputs"]) if i not in direct]
        fluid = len(self.solid(step["inputs"])) + len(self.solid(step["outputs"])) < \
            len(step["inputs"]) + len(step["outputs"])
        inserters = 0 if step["category"] == "extraction" else 4
        return [math.ceil(slots / 2) * w + END,
                2 * h + inserters + bool(outputs) + 2 * math.ceil(len(inputs) / 2) + 2 * fluid]

    def bank(self, step, machines, direct=()):
        """Equal modules for one recipe. Each module fits one output belt and its input belts."""
        belt, per = self.policy.belt, 1 / step["machines"]
        loads = [sum(step["outputs"][i] for i in self.solid(step["outputs"]) if i not in direct) * per]
        inputs = [step["inputs"][i] * per for i in self.solid(step["inputs"]) if i not in direct]
        loads += [n / 2 for n in inputs] if len(inputs) == 1 else inputs    # a sole input uses both belts
        busiest = max(loads)
        limit = self.policy.max_slots
        if busiest > EPS:
            limit = max(1, min(limit, math.floor(belt / busiest + EPS)))
        n = max(1, up(machines))
        slots = step["module_machines"]
        if slots:
            built = math.ceil(n / slots)
        else:
            built = math.ceil(n / limit)
            slots = min(limit, even(math.ceil(n / built)))
        goal = up(machines * (1 + self.policy.growth))
        return {"slots": slots, "built_modules": built,
                "reserved_modules": max(0, math.ceil(goal / slots) - built),
                "module_size": self.strip(step, slots, direct), "over_belt": busiest * slots > belt + EPS}

    def area(self, step, machines, direct=()):
        b = self.bank(step, machines, direct)
        return (b["built_modules"] + b["reserved_modules"]) * b["module_size"][0] * (b["module_size"][1] + GAP)

    # Assigning steps to districts

    def put(self, home, kind, step, share, **extra):
        self.homes.setdefault(home, {"kind": kind, "parts": []})["parts"].append(
            dict(extra, step=step, share=share))
        self.left[step["id"]] = max(0.0, self.left[step["id"]] - share)

    def split(self, step, share, limit=None):
        """Whole districts first, then the rest. Without instances one district takes everything.

        By default a district holds the machines that fill one output belt, or one full module.
        """
        if not self.instances:
            return [share]
        if limit is None:
            per = max(step["outputs"][i] for i in self.solid(step["outputs"])) / step["machines"]
            limit = max(1, min(self.policy.max_slots, math.floor(self.policy.belt / per)))
        full = Fraction(limit) / step["machines"]
        whole = max(0, math.ceil(share / full) - 1)
        return [full] * whole + [share - full * whole]

    def names(self, base):
        ordinal = 1
        while True:
            key = f"{base}-{ordinal}"
            if key not in self.unavailable:
                yield key
            ordinal += 1

    def assign(self, management):
        """Reserve exact shares before distributing remaining work."""
        self.unavailable = management.retired | management.assignments.keys()
        self.frozen = management.frozen
        self.prior_order = management.previous
        for key, rates in management.assignments.items():
            for item, amount in rates.items():
                step = self.steps[item]
                self.put(key, step["category"], step, amount / step["outputs"][item])

    def spread(self, step, share):
        names = self.names(step["id"])
        for part in self.split(step, share):
            self.put(next(names) if self.instances else step["id"], step["category"], step, part)

    def reuse(self):
        """Idle machines at every matching site first, then empty slots. Nothing is ever removed."""
        for source in ("idle", "free_slots"):
            for e in self.plan["existing"]:
                e.setdefault("idle", e["machines"] - e["committed"])
                for s in self.plan["steps"]:
                    if s["recipe"] != e["recipe"]:
                        continue
                    if s["machine"] != e["machine"]:
                        note = f"{e['site']}: {e['machine']} differs from planned {s['machine']}, left unchanged"
                        if note not in self.warnings:
                            self.warnings.append(note)
                        continue
                    need = self.left[s["id"]] * s["machines"]
                    n = min(e[source], max(0, up(need)))
                    if n:
                        e[source] -= n
                        self.put("existing:" + e["site"], "existing", s,
                                 min(self.left[s["id"]], n / s["machines"]), entry=e, source=source, machines=n)

    def seed(self):
        """Mines stand alone. Science packs and mall products share a district up to a size limit."""
        load, names = {}, {}
        for s in self.plan["steps"]:
            kind, share = s["category"], self.left[s["id"]]
            if kind in HOSTS or not positive(share):
                continue
            if kind == "extraction":
                self.put(s["id"], kind, s, share)
                continue
            pool = names.setdefault(kind, self.names(kind))
            for part in self.split(s, share, self.policy.seed_machines):
                n = up(s["machines"] * part)
                bins = load.setdefault(kind, [])
                k = next((k for k, (_, used) in enumerate(bins) if used + n <= self.policy.seed_machines), len(bins))
                if k == len(bins):
                    bins.append([next(pool), 0])
                bins[k][1] += n
                self.put(bins[k][0], kind, s, part)

    def order(self):
        """Consumers before their suppliers, so each supplier sees where its output is needed."""
        pending = [s for s in self.plan["steps"] if s["category"] in HOSTS]

        def users(s):
            return [t for t in pending if t is not s and set(s["outputs"]) & set(t["inputs"])]

        while pending:
            s = next((s for s in pending if not users(s)), None)
            loop = s is None
            if loop:            # follow consumers until a step repeats, which is on a loop
                s, seen = pending[0], []
                while s["id"] not in seen:
                    seen.append(s["id"])
                    s = users(s)[0]
            pending.remove(s)
            yield s, loop

    def place(self, step, loop):
        """Compare one shared district with production beside each consumer."""
        id, share, kind = step["id"], self.left[step["id"]], step["category"]
        if not positive(share):
            return
        items = list(step["outputs"])
        makers = [s for s in self.plan["steps"] if set(s["outputs"]) & set(items)]
        forced = ("part of a recipe loop" if loop else "several products" if len(items) > 1
                  else "several recipes make this item" if len(makers) > 1 else None)
        local, rest, scores = {}, 0, None
        if not forced:
            local, rest = self.portions(step, items[0], kind)
            if not local:
                forced = "no compatible consumer district"
        if forced:
            choice, reason = "central", forced
        else:
            scores = self.scores(step, items[0], local, rest)
            choice, reason = min((scores[c], c) for c in ("central", "distributed"))[1], "lowest weighted cost"
            if id in self.beside:
                choice, reason = "distributed", "matches a catalog layout"
            if id in self.policy.placement:
                choice, reason = self.policy.placement[id], "player override"
            # Rounding separately at multiple consumers must not break a pooled production cap.
            if choice == "distributed" and step.get("machine_cap") is not None:
                per_item = step["machines"] / step["outputs"][items[0]]
                if sum(up(rate * per_item) for rate in [*local.values(), rest]) > step["machine_cap"]:
                    choice, reason = "central", "machine cap"
        if choice == "central":
            self.spread(step, share)
        else:
            whole = step["outputs"][items[0]]
            for home, rate in local.items():
                self.put(home, None, step, rate / whole)
            if positive(rest):
                self.spread(step, rest / whole)
        ratio = self.ratio(step)
        self.decisions.append({
            "step": id, "choice": choice, "reason": reason,
            "throughput_ratio": None if ratio is None else float(round(ratio, 3)), "scores": scores,
            "districts": [h for h, d in self.homes.items()
                          if h[:9] != "existing:" and any(p["step"] is step for p in d["parts"])]})

    def portions(self, step, item, kind):
        """Split new output between compatible consumer districts and everyone else."""
        make = step["outputs"][item] * self.left[step["id"]]
        fixed, outside, local = self.plan["supplies"].get(item, 0), self.plan["targets"].get(item, 0), {}
        fixed += self.idle.get(item, 0)
        outside += self.consumed[item]
        for home, d in self.homes.items():
            rate = self.net(home).get(item, 0)
            if rate > 0:
                fixed += rate
            elif home not in self.frozen and d["kind"] in HOSTS[kind]:
                if rate:
                    local[home] = -rate
            else:
                outside -= rate
        # Existing output serves outside demand, then the smallest consumers, to save whole links.
        used = min(fixed, outside)
        fixed, outside = fixed - used, outside - used
        for home in sorted(local, key=lambda h: (local[h], h)):
            used = min(fixed, local[home])
            fixed, local[home] = fixed - used, local[home] - used
        local = {h: rate for h, rate in local.items() if positive(rate)}
        total = sum(local.values())
        if not local:
            return {}, make
        scale = min(1, make / (total + outside)) if positive(outside) else make / total
        local = {h: rate * scale for h, rate in local.items()}
        return local, max(0, make - sum(local.values()))

    def scores(self, step, item, local, rest):
        """Weighted cost of each choice. Every criterion is divided by the worse of the two."""
        whole, lines, grows = step["outputs"][item], self.lines, self.grows
        m, make = step["machines"], sum(local.values()) + rest
        near = (item,) if self.expands(step) else ()
        inputs = {i: rate / whole for i, rate in step["inputs"].items()}
        have = {h: {i: max(0, -self.net(h).get(i, 0)) for i in inputs} for h in local}
        central = {
            "construction": up(m * make / whole),
            "logistics": sum(lines(i, r * make) for i, r in inputs.items())
            + sum(lines(item, rate) for rate in local.values()),
            "space": self.area(step, m * make / whole),
            # Producer sites to extend plus links that need another belt when everything grows.
            "expandability": 1 + sum(grows(i, r * make) for i, r in inputs.items())
            + sum(grows(item, rate) + sum(grows(i, have[h][i]) for i in inputs) for h, rate in local.items()),
        }
        distributed = {
            "construction": sum(up(m * r / whole) for r in local.values()) + up(m * rest / whole),
            "logistics": sum(lines(i, have[h][i] + r * rate) - lines(i, have[h][i])
                             for h, rate in local.items() for i, r in inputs.items())
            + sum(lines(i, r * rest) for i, r in inputs.items()),
            "space": sum(self.area(step, m * r / whole, near) for r in local.values())
            + (self.area(step, m * rest / whole) if positive(rest) else 0),
            "expandability": len(local) + positive(rest) + sum(grows(i, r * rest) for i, r in inputs.items())
            + sum(grows(i, have[h][i] + r * rate) for h, rate in local.items() for i, r in inputs.items()),
        }
        return {name: round(sum(w * option[k] / (max(central[k], distributed[k]) or 1)
                                for k, w in self.policy.weights.items()), 4)
                for name, option in (("central", central), ("distributed", distributed))}

    # Describing the result

    def direct(self, home):
        """Bulky items made and used up beside a single local consumer never need a belt."""
        parts, net = self.homes[home]["parts"], self.net(home)
        return {i for p in parts if self.expands(p["step"]) for i in self.solid(p["step"]["outputs"])
                if i not in net and len({q["step"]["id"] for q in parts if i in q["step"]["inputs"]}) == 1}

    def describe_step(self, part, machines):
        # Keep exact shares until the engine has rounded whole catalog repeats.
        return {"share": part["share"] if self.instances else float(part["share"]),
                "required": display(part["step"]["machines"] * part["share"]),
                "machines": machines}

    def new_modules(self, home):
        d, direct, rows = self.homes[home], self.direct(home), []
        for part in d["parts"]:
            s = part["step"]
            need = s["machines"] * part["share"]
            n = max(1, up(need))
            inputs = set(self.solid(s["inputs"]))
            if s["category"] == "mall" and n <= MALL_SLOTS:
                row = next((r for r in rows if r["machines"] + n <= MALL_SLOTS
                            and len(r["inputs"] | inputs) <= MALL_INPUTS), None)
                if row is None:
                    row = {"machines": 0, "inputs": set(), "parts": []}
                    rows.append(row)
                row["machines"] += n
                row["inputs"] |= inputs
                row["parts"].append((part, n, need))
                continue
            b = self.bank(s, need, direct)
            if b.pop("over_belt"):
                self.warnings.append(f"{home}/{s['id']}: {b['slots']} machines need more than one belt per item")
            yield dict({"id": f"{home}/{s['id']}", "steps": {s["id"]: self.describe_step(part, n)},
                        "machine": s["machine"], "machines": n,
                        "direct": sorted(direct & (set(s["inputs"]) | set(s["outputs"])))}, **b)
        for k, row in enumerate(rows, 1):
            grow = 1 + self.policy.growth
            slots = even(row["machines"])
            goal = sum(up(need * grow) for _, _, need in row["parts"])
            if "reused" not in self.plan:
                # v0.1 reserves growth on operating rates, before rounding machines.
                goal = max(goal, up(row["machines"] * grow))
            sizes = [p["step"]["machine_size"] for p, _, _ in row["parts"]]
            fluid = any(i in self.plan["fluids"] for p, _, _ in row["parts"] for i in p["step"]["inputs"])
            w, h = (max(n) for n in zip(*sizes))
            yield {"id": f"{home}/row-{k}",
                   "steps": {p["step"]["id"]: self.describe_step(p, n) for p, n, _ in row["parts"]},
                   "machine": "/".join(sorted({p["step"]["machine"] for p, _, _ in row["parts"]})),
                   "machines": row["machines"], "direct": [], "slots": slots, "built_modules": 1,
                   "reserved_modules": max(0, math.ceil(goal / slots) - 1),
                   # Products go to a chest per machine instead of an output belt.
                   "module_size": [slots // 2 * w + END,
                                   2 * h + 4 + 2 + 2 * math.ceil(len(row["inputs"]) / 2) + 2 * fluid]}

    def old_modules(self, home):
        merged = {}
        for part in self.homes[home]["parts"]:
            e, s = part["entry"], part["step"]
            m = merged.setdefault((id(e), s["id"]), {
                "id": f"{home}/{s['id']}", "steps": {s["id"]: {"share": 0, "required": 0, "machines": 0}},
                "machine": e["machine"], "machines": 0, "reuse": 0, "expand": 0})
            use = m["steps"][s["id"]]
            use["share"] += part["share"]
            use["required"] = round(s["machines"] * use["share"], 6)
            use["machines"] += part["machines"]
            m["machines"] += part["machines"]
            m["reuse" if part["source"] == "idle" else "expand"] += part["machines"]
            m["free_slots"] = e["free_slots"]
        return list(merged.values())

    def interface(self, item, rate):
        belts = self.lines(item, rate)
        fluid = item in self.plan["fluids"]
        stack = self.plan["stacks"].get(item)
        return {"item": item, "rate": display(rate), "medium": "fluid" if fluid else "belt", "belts": belts,
                "reserved_belts": self.lines(item, rate * (1 + self.policy.growth)) - belts,
                "wagons_per_min": round(rate / (WAGON * stack), 6) if stack and not fluid else None,
                "port": None}       # placement and routing decide where this connects

    def describe(self, home):
        d, net = self.homes[home], self.net(home)
        inputs = [self.interface(i, -r) for i, r in sorted(net.items()) if r < 0]
        outputs = [self.interface(i, r) for i, r in sorted(net.items()) if r > 0]
        base = {"id": home, "kind": d["kind"], "protected": d["kind"] == "existing"}
        if d["kind"] == "existing":
            return dict(base, modules=self.old_modules(home), size=None, core_size=None,
                        inputs=inputs, outputs=outputs, headroom=None)
        modules = list(self.new_modules(home))
        core = arrange(modules)
        belts = [f["belts"] * self.policy.belt / f["rate"] for f in inputs + outputs if f["medium"] == "belt"]
        return dict(base, modules=modules, size=[n + 2 * ACCESS for n in core], core_size=core,
                    inputs=inputs, outputs=outputs, headroom={
            "production": round(min(s["machines"] / s["required"] for m in modules
                                    for s in m["steps"].values()), 4),
            "spatial": round(min(m["slots"] * (m["built_modules"] + m["reserved_modules"])
                                 / sum(s["required"] for s in m["steps"].values()) for m in modules), 4),
            "logistics": round(min(belts), 4) if belts else None})

    def links(self):
        """Match surplus with demand item by item. Returns links and unmet rates."""
        links, unmet = [], {}
        nets = {h: self.net(h) for h in self.homes}
        items = sorted({i for n in nets.values() for i in n} | set(self.plan["targets"])
                       | set(self.idle) | set(self.consumed))
        old = {h: d["kind"] != "existing" for h, d in self.homes.items()}
        for item in items:
            sources = [["supply", self.plan["supplies"].get(item, 0)], ["existing", self.idle.get(item, 0)]]
            sources += [[h, nets[h][item]] for h in sorted(nets, key=lambda h: old[h]) if nets[h].get(item, 0) > 0]
            sinks = [["target", self.plan["targets"].get(item, 0)], ["existing", self.consumed[item]]]
            sinks += [[h, -nets[h][item]] for h in sorted(nets, key=lambda h: (old[h], -nets[h].get(item, 0)))
                      if nets[h].get(item, 0) < 0]
            for sink in sinks:
                for source in sources:
                    rate = min(sink[1], source[1])
                    if positive(rate):
                        sink[1] -= rate
                        source[1] -= rate
                        links.append({"item": item, "from": source[0], "to": sink[0], "rate": display(rate),
                                      "belts": self.lines(item, rate)})
                if positive(sink[1]):
                    unmet[item] = unmet.get(item, 0) + sink[1]
        return links, {k: display(v) for k, v in unmet.items()}

    def run(self):
        self.reuse()
        self.seed()
        for step, loop in self.order():
            self.place(step, loop)
        if self.prior_order:
            # Source order breaks allocation ties. Keep surviving sources in order.
            self.homes = {k: self.homes[k] for k in self.prior_order if k in self.homes} | self.homes
        links, unmet = self.links()
        districts = [self.describe(h) for h in self.homes]
        if unmet:
            self.warnings.append("The input plan does not balance. Targets were not reduced to hide it.")
        if self.plan.get("shortages"):
            self.warnings.append("Production limits prevent meeting the requested targets.")
        if any(d["protected"] for d in districts):
            self.warnings.append("Belt capacity at existing sites is unknown. Check it before relying on reuse.")
        modules = [m for d in districts for m in d["modules"]]
        new = [d for d in districts if not d["protected"]]
        return {
            "format": FORMAT, "plan": self.plan["name"], "policy": asdict(self.policy),
            "complete": not unmet and not self.plan.get("shortages"), "unmet": unmet,
            "machines": {"reuse": sum(m.get("reuse", 0) for m in modules),
                         "expand": sum(m.get("expand", 0) for m in modules),
                         "construct": sum(m["machines"] for d in new for m in d["modules"]), "redevelop": 0},
            "area": sum(d["size"][0] * d["size"][1] for d in new),
            "districts": districts, "links": links, "decisions": self.decisions, "warnings": self.warnings}


def arrange(modules, *, origins=False):
    """Smallest near-square box, optionally locating each built and reserved strip."""
    strips = [m["module_size"] for m in modules for _ in range(m["built_modules"] + m["reserved_modules"])]
    best = None
    for n in range(1, len(strips) + 1):
        columns = [[0, 0] for _ in range(n)]
        offsets = []
        for length, depth in strips:
            index = min(range(n), key=lambda i: columns[i][1])
            c = columns[index]
            if origins:
                offsets.append((index, c[1]))
            c[0], c[1] = max(c[0], length), c[1] + depth + GAP
        box = [sum(c[0] for c in columns) + CORRIDOR * (n - 1), max(c[1] for c in columns) - GAP]
        rank = (max(box), box[0] * box[1])
        if best is None or rank < best[0]:
            best = rank, box, columns, offsets
        if box[0] > 2 * best[0][0]:
            break
    if not origins:
        return best[1]
    _, box, columns, offsets = best
    left = [0]
    for width, _ in columns:
        left.append(left[-1] + width + CORRIDOR)
    return box, [(left[index], y) for index, y in offsets]


def plan_districts(raw, policy=None, *, instances=False, beside=(), management=None):
    """With instances, demand beyond one district adds districts named after their product.

    Steps in beside are made next to their consumers where possible, to match a combined layout.
    """
    check(isinstance(raw, dict), "Invalid plan")
    planner = Planner(raw, policy or Policy(growth=raw.get("growth", Policy.growth)), instances, beside)
    if management:
        planner.assign(management)
    result = planner.run()
    if "reused" in planner.plan:
        result.update(reused=planner.plan["reused"], shortages=planner.plan["shortages"])
        result["policy"]["growth"] = float(result["policy"]["growth"])
        if not instances:
            stable_ids(result)
    return result


def stable_ids(result):
    """Keep the original synthetic IDs. Publish consistent IDs across the integrated result."""
    ids, counts = {}, Counter()
    for district in sorted(result["districts"], key=lambda d: (d["kind"], d["id"])):
        kind, old = district["kind"], district["id"]
        counts[kind] += 1
        district["id"] = ids[old] = f"{kind}-{counts[kind]}"
        for module in district["modules"]:
            module["id"] = ids[old] + module["id"][len(old):]
    for link in result["links"]:
        for key in ("from", "to"):
            link[key] = ids.get(link[key], link[key])
    for decision in result["decisions"]:
        decision["districts"] = [ids[k] for k in decision["districts"]]

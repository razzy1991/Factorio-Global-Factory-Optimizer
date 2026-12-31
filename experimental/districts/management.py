"""Stateless editing. Rebuild all geometry and flows from recipes on each request."""
import hashlib
import json
import re
from collections import Counter

from experimental.gfoe.planning import exact_rate, preferences
from experimental.gfoe.production import rate
from experimental.gfoe.recipes import RAW, production_order

from .contract import check


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def ids(values):
    check(isinstance(values, list) and all(isinstance(k, str) for k in values), "Expected district IDs")
    return set(values)


def configuration(rates, game):
    check(isinstance(rates, dict) and rates and not RAW.intersection(rates), "Expected manufactured products")
    production_order(rates, game.recipes)
    result = {k: rate(exact_rate(v), k) for k, v in rates.items()}
    check(all(result.values()), "District rates must be positive")
    return result


class Management:
    def __init__(self, edit, options, game, limit):
        check(isinstance(edit, dict) and edit.keys() <= {"state", "operation", "locked", "protected", "built", "release_fixed", "reposition"},
              "Invalid management fields")
        state = edit.get("state", {})
        fields = {"districts", "links", "options", "retired", "retained", "guards"}
        check(isinstance(state, dict) and ("state" not in edit or state.keys() == fields),
              "Expected the complete management state from the previous plan")
        self.previous = state.get("districts", {})
        check(isinstance(self.previous, dict) and len(self.previous) <= limit, "Invalid previous districts")
        self.retired = ids(state.get("retired", []))
        self.before = state.get("links", [])
        check(isinstance(self.before, list) and all(isinstance(link, list) and len(link) == 4
              and all(isinstance(x, str) for x in link) for link in self.before), "Invalid previous links")
        saved = preferences(state.get("options", {}))
        released = ids(edit.get("release_fixed", []))
        reposition = ids(edit.get("reposition", []))
        check(released | reposition <= self.previous.keys(), "Cannot release or reposition an unknown district")
        fixed = {**{key: point for key, point in saved.get("fixed", {}).items() if key not in released},
                 **options.get("fixed", {})}
        self.prior_sites = {key: row for key, row in self.previous.items() if key not in reposition}
        reserved = list(saved.get("reserved", []))
        for rect in options.get("reserved", []):
            if rect not in reserved:
                reserved.append(rect)
        self.options = {**saved, **options, "fixed": fixed, "reserved": reserved}
        self.guards = ids(state.get("guards", []))
        self.retained = ids(state.get("retained", []))
        check(self.guards | self.retained <= self.previous.keys(), "Missing prior district")
        for field in ("locked", "protected", "built"):
            self.guards.update(ids(edit.get(field, [])))
        check(not ((released | reposition) & (self.guards | fixed.keys())), "Cannot release or reposition a protected or fixed district")
        self.held = set(fixed) | self.guards | self.options.get("ore", {}).keys()
        self.assignments = {}
        self.explicit = set()
        self.frozen = set()
        configs = {}
        for key, row in self.previous.items():
            check(re.fullmatch(r"[a-z0-9-]+-[1-9][0-9]*", key) and key not in self.retired
                  and isinstance(row, dict) and type(row.get("explicit")) is bool, "Invalid previous district")
            configs[key] = configuration(row.get("rates"), game)
            if row["explicit"]:
                self.explicit.add(key)
            if key in self.guards:
                point = row.get("point")
                check(point and fixed.get(key, point) == point, f"{key}: protected position conflict")
                fixed[key] = point
            if key in self.held or key in self.retained or row["explicit"]:
                self.assignments[key] = configs[key]
                self.frozen.add(key)
        preferences(self.options)
        if "operation" in edit:
            self.apply(edit["operation"], configs, game)

    def apply(self, op, configs, game):
        check(isinstance(op, dict), "Expected a district operation")
        action = op.get("action")
        if action == "add":
            check(op.keys() == {"action", "product", "rate"} and isinstance(op["product"], str),
                  "Add needs a product and rate")
            config = configuration({op["product"]: op["rate"]}, game)
        else:
            key = op.get("id")
            check(action in ("duplicate", "remove") and op.keys() == {"action", "id"}
                  and isinstance(key, str) and key in configs, "Expected duplicate or remove with a prior ID")
            if action == "remove":
                check(key not in self.held, f"{key}: cannot remove a held district")
                self.assignments.pop(key, None)
                self.explicit.discard(key)
                self.retained.discard(key)
                self.retired.add(key)
                return
            config = configs[key]
            # A copy must coexist with its source even if the original was automatic.
            self.retained.add(key)
            self.assignments[key] = config
            self.frozen.add(key)
        key = next(f"manual-{n}" for n in range(1, len(configs) + len(self.retired) + 2)
                   if f"manual-{n}" not in configs and f"manual-{n}" not in self.retired)
        self.assignments[key] = config
        self.explicit.add(key)
        if action == "duplicate":
            self.frozen.add(key)

    def directed(self):
        totals = Counter()
        for rates in self.assignments.values():
            totals.update(rates)
        return dict(totals)

    def capture(self, districts, rows):
        # Capture exact configuration before layouts convert shares to floats.
        self.rates = {d["id"]: {item: str(rows[item]["operating"] * use["share"])
                                for m in d["modules"] for item, use in m["steps"].items()}
                      for d in districts["districts"]}

    def finish(self, plan):
        """Keep the previous decisions and a small comparison record, never geometry."""
        sites = {p["id"]: p for p in plan["placements"]}
        for instance in plan["instances"]:
            instance["explicit"] = instance["id"] in self.explicit
        current = {}
        availability = plan["production"]["uniform_fraction"]
        for d in plan["districts"]["districts"]:
            key = d["id"]
            site = sites[key]
            point = {k: site[k] for k in ("x", "y", "orientation")} if site["status"] == "placed" else None
            shape = fingerprint([d.get("layout_id"), d["size"], [
                [m["machine"], m["machines"], m["reserved_modules"], sorted(m["steps"])] for m in d["modules"]]])
            if key in self.held and key in self.previous:
                check(shape == self.previous[key].get("shape"), f"{key}: held footprint or machine conflict")
            if key in self.guards:
                check(point, f"{key}: cannot protect an unplaced district")
            flows = fingerprint([availability, d["inputs"], d["outputs"], d.get("schematic")])
            current[key] = dict(rates=self.rates[key], explicit=key in self.explicit, point=point,
                                shape=shape, flows=flows)
        check(self.held | self.explicit <= current.keys(), "Missing held or explicit district")
        self.retired.update(self.previous.keys() - current.keys())
        changed = {k for k in current.keys() | self.previous.keys() if current.get(k) != self.previous.get(k)}
        links = [[l["item"], l["from"], l["to"], str(l["rate"])] for l in plan["districts"]["links"]]
        prior, after = set(map(tuple, self.before)), set(map(tuple, links))
        delta = prior ^ after
        affected = {(item, a, b) for item, a, b, value in prior | after
                    if a in changed or b in changed or (item, a, b, value) in delta}
        state = dict(districts=current, links=links, options=self.options,
                     retired=sorted(self.retired), retained=sorted(self.retained), guards=sorted(self.guards))
        return dict(state=state, changed=sorted(changed),
                    affected_links=[{"item": i, "from": a, "to": b} for i, a, b in sorted(affected)])

"""Recheck a district plan against its input without using the planner's own accounting."""
import math
from fractions import Fraction

from .contract import check, load


def close(a, b):
    return abs(a - b) <= 1e-4 * max(1, abs(a), abs(b))


def audit(raw, result):
    """Raise ValueError if output, machines, reservations or interfaces do not add up."""
    plan = load(raw)
    steps = {s["id"]: s for s in plan["steps"]}
    grow = 1 + result["policy"]["growth"]
    shares, totals = dict.fromkeys(steps, 0), {}
    assigned = dict.fromkeys(steps, 0)
    taken = {}
    for d in result["districts"]:
        net = {}
        for m in d["modules"]:
            check(m["machines"] == sum(u["machines"] for u in m["steps"].values()), f"Machine count in {m['id']}")
            for id, use in m["steps"].items():
                s = steps[id]
                shares[id] += use["share"]
                assigned[id] += use["machines"]
                check(use["machines"] >= s["machines"] * use["share"] - 1e-4, f"Too few machines in {m['id']}")
                for sign, side in ((1, "outputs"), (-1, "inputs")):
                    for item, rate in s[side].items():
                        net[item] = net.get(item, 0) + sign * rate * use["share"]
            if d["protected"]:
                recipe = steps[next(iter(m["steps"]))]["recipe"]
                key = d["id"][9:], recipe, m["machine"]
                used = taken.setdefault(key, [0, 0])
                used[0] += m["reuse"]
                used[1] += m["expand"]
                check(m["machines"] == m["reuse"] + m["expand"], f"Reuse count in {m['id']}")
            else:
                check(m["slots"] * m["built_modules"] >= m["machines"], f"Too few slots in {m['id']}")
                goal = sum(math.ceil(steps[i]["machines"] * u["share"] * grow - 1e-4) for i, u in m["steps"].items())
                check(m["slots"] * (m["built_modules"] + m["reserved_modules"]) >= goal,
                      f"Reservation too small in {m['id']}")
        listed = {f["item"]: f["rate"] for f in d["outputs"]}
        listed.update({f["item"]: -f["rate"] for f in d["inputs"]})
        for item in set(net) | set(listed):
            check(close(net.get(item, 0), listed.get(item, 0)), f"Interface for {item} at {d['id']}")
            totals[item] = totals.get(item, 0) + net.get(item, 0)
    for id, share in shares.items():
        check(close(share, 1), f"Step {id} is not fully assigned")
        cap = steps[id].get("machine_cap")
        if cap is not None and result["complete"]:
            check(assigned[id] <= cap, f"Machine cap exceeded for {id}")
    for (site, recipe, machine), (reuse, expand) in taken.items():
        own = [e for e in plan["existing"] if (e["site"], e["recipe"], e["machine"]) == (site, recipe, machine)]
        check(reuse <= sum(e["machines"] - e["committed"] for e in own)
              and expand <= sum(e["free_slots"] for e in own), f"Existing capacity exceeded at {site}")
    if "reused" in plan:
        check(result.get("reused") == plan["reused"], "Idle production is misreported")
        check(result.get("shortages") == plan["shortages"], "Target deficits are misreported")
        for item, row in plan["reused"].items():
            totals[item] = totals.get(item, 0) + Fraction(row["output"])
            for ingredient, rate in row["inputs"].items():
                totals[ingredient] = totals.get(ingredient, 0) - Fraction(rate)
    for item, rate in plan.get("available", {}).items():
        totals[item] = totals.get(item, 0) + Fraction(rate)
    for item in set(totals) | set(plan["targets"]) | set(result["unmet"]):
        short = plan["targets"].get(item, 0) - totals.get(item, 0) - plan["supplies"].get(item, 0)
        check(close(max(0, short), result["unmet"].get(item, 0)), f"Unmet {item} is misreported")
    check(result["complete"] == (not result["unmet"] and not plan.get("shortages")),
          "Completion is misreported")

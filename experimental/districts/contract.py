"""District planner input, shared by synthetic examples and the v0.1 adapter.

Rates are items per minute for the whole step. `machines` is the exact machine requirement and may
be fractional. A plan describes production still needed, not output already committed elsewhere.
"""
import copy
import math
from fractions import Fraction

FORMAT = "gfoe-production-plan-provisional-1"
CATEGORIES = ("extraction", "processing", "manufacturing", "science", "mall")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def number(value, low=0, strict=False):
    return (type(value) in (int, float, Fraction) and math.isfinite(value)
            and (value > low if strict else value >= low))


def rates(value, name):
    check(isinstance(value, dict) and all(isinstance(k, str) and number(v) for k, v in value.items()),
          f"Invalid {name}")


def fields(record, names, where):
    check(isinstance(record, dict), f"Invalid {where}")
    missing = [n for n in names if n not in record]
    check(not missing, f"Missing {', '.join(missing)} in {where}")


def count(value, low=0):
    return type(value) is int and value >= low


def load(raw):
    """Return a checked copy with every optional field filled in."""
    fields(raw, ("format", "steps", "targets"), "plan")
    check(raw["format"] == FORMAT, "Unsupported plan format")
    plan = copy.deepcopy(raw)
    for key, empty in (("name", "plan"), ("supplies", {}), ("stacks", {}), ("fluids", []), ("existing", [])):
        plan.setdefault(key, copy.copy(empty))
    for key in ("targets", "supplies", "stacks"):
        rates(plan[key], key)
    check(all(n > 0 for n in plan["stacks"].values()), "Invalid stacks")
    seen = set()
    for s in plan["steps"]:
        fields(s, ("id", "recipe", "category", "machine", "machine_size", "machines", "inputs", "outputs"), "step")
        where = f"in step {s['id']}"
        check(isinstance(s["id"], str) and s["id"], "Invalid step id")
        check(s["id"] not in seen, f"Duplicate step {s['id']}")
        seen.add(s["id"])
        check(s["category"] in CATEGORIES, f"Unknown category {where}")
        check(number(s["machines"], strict=True), f"Invalid machines {where}")
        rates(s["inputs"], f"inputs {where}")
        rates(s["outputs"], f"outputs {where}")
        check(any(s["outputs"].values()), f"No outputs {where}")
        size = s["machine_size"]
        check(isinstance(size, list) and len(size) == 2 and all(count(n, 1) for n in size),
              f"Invalid machine_size {where}")
        s.setdefault("module_machines", None)
        check(s["module_machines"] is None or count(s["module_machines"], 1), f"Invalid module_machines {where}")
    for e in plan["existing"]:
        fields(e, ("site", "recipe", "machine", "machines"), "existing")
        e.setdefault("committed", e["machines"])        # unknown use counts as fully used
        e.setdefault("free_slots", 0)
        check(all(count(e[k]) for k in ("machines", "committed", "free_slots")),
              f"Invalid machines, committed or free_slots at {e['site']}")
        check(e["committed"] <= e["machines"], f"More committed than installed machines at {e['site']}")
    return plan

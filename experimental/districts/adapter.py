"""Translate a Production Planner v0.1 result without re-solving or scaling its targets."""
from fractions import Fraction

from experimental.gfoe.recipes import RECIPES, SPEEDS

from .contract import FORMAT, check


def adapt(result):
    """Accept either the in-memory result or its fraction-string JSON representation."""
    check(result.get("version") == "gfoe-production-plan/0.1", "Expected a v0.1 production plan")
    try:
        required = result["required"]
        targets, shortages, reused, steps = {}, {}, {}, []
        for item, row in sorted(result["targets"].items()):
            targets[item] = Fraction(row["requested"])
            deficit = Fraction(row["deficit"])
            if deficit:
                shortages[item] = str(deficit)
        check(result["feasible"] == (not shortages), "Inconsistent production feasibility")
        supplies = {item: min(Fraction(row["required"]), Fraction(row["limit"]))
                    for item, row in sorted(required["raw"].items())}
        for item, row in sorted(required["products"].items()):
            total = Fraction(row["required"])
            new, idle = Fraction(row["operating"]), Fraction(row["surplus_used"])
            check(total == new + idle and min(new, idle) >= 0, f"Inconsistent output for {item}")
            inputs = {k: Fraction(v) for k, v in sorted(row["inputs"].items())}
            if idle:
                # Rates give neither a count of installed machines nor their map locations.
                reused[item] = dict(output=str(idle), inputs={k: str(v * idle / total)
                                                            for k, v in inputs.items()})
            if not new:
                continue
            machine = row["machine"]
            check(machine in SPEEDS[RECIPES[item].category], f"Unsupported machine for {item}")
            size = 2 if machine in ("stone-furnace", "steel-furnace") else 3
            if RECIPES[item].category == "smelting":
                kind = "processing"
            elif item.endswith("-science-pack"):
                kind = "science"
            elif item in targets and item in ("inserter", "transport-belt", "assembling-machine-1",
                                              "assembling-machine-2"):
                kind = "mall"
            else:
                kind = "manufacturing"
            steps.append(dict(id=item, recipe=item, category=kind, machine=machine,
                              machine_cap=row["machine_cap"],
                              machine_size=[size, size], machines=new / Fraction(row["per_machine"]),
                              inputs={k: v * new / total for k, v in inputs.items()}, outputs={item: new}))
        return dict(format=FORMAT, name=result["version"], targets=targets, steps=steps,
                    supplies=supplies, reused=reused, shortages=shortages, growth=Fraction(result["headroom"]))
    except (KeyError, TypeError, AttributeError, ZeroDivisionError) as error:
        raise ValueError(f"Invalid v0.1 production plan: {error}") from error

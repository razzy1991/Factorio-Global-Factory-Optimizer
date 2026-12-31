"""Translate a Production Planner v0.1 result without re-solving or scaling its targets."""
from fractions import Fraction

from experimental.gfoe.recipes import BUILT_IN

from .contract import FORMAT, check


def adapt(result, game=BUILT_IN):
    """Accept either the in-memory result or its fraction-string JSON representation."""
    check(result.get("version") == "gfoe-production-plan/0.1", "Expected a v0.1 production plan")
    try:
        required = result["required"]
        targets, shortages, reused, available, steps = {}, {}, {}, {}, []
        for item, row in sorted(result["targets"].items()):
            targets[item] = Fraction(row["requested"])
            deficit = Fraction(row["deficit"])
            if deficit:
                shortages[item] = str(deficit)
        if not result["feasible"] and not shortages:
            # Zero net targets may still leave directed work constrained.
            for item, row in required["products"].items():
                if row.get("directed"):
                    shortages[item] = str(Fraction(row["directed"]) * (1 - Fraction(result["uniform_fraction"])))
        check(result["feasible"] == (not shortages), "Inconsistent production feasibility")
        supplies = {item: min(Fraction(row["required"]), Fraction(row["limit"]))
                    for item, row in sorted(required["raw"].items())}
        for item, row in sorted(required["products"].items()):
            total = Fraction(row["required"])
            new, idle = Fraction(row["operating"]), Fraction(row["surplus_used"])
            supplied = Fraction(row.get("existing_supply_used", 0))
            made = new + idle
            check(total == made + supplied and min(new, idle, supplied) >= 0, f"Inconsistent output for {item}")
            if supplied:
                available[item] = str(supplied)
            inputs = {k: Fraction(v) for k, v in sorted(row["inputs"].items())}
            if idle:
                # Rates give neither a count of installed machines nor their map locations.
                reused[item] = dict(output=str(idle), inputs={k: str(v * idle / made)
                                                            for k, v in inputs.items()})
            if not new:
                continue
            machine = row["machine"]
            check(machine in game.speeds[game.recipes[item].category], f"Unsupported machine for {item}")
            size = 2 if machine in ("stone-furnace", "steel-furnace") else 3
            if game.recipes[item].category == "smelting":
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
                              inputs={k: v * new / made for k, v in inputs.items()}, outputs={item: new}))
        return dict(format=FORMAT, name=result["version"], targets=targets, steps=steps,
                    supplies=supplies, reused=reused, shortages=shortages, growth=Fraction(result["headroom"]),
                    **({"available": available} if available else {}))
    except (KeyError, TypeError, AttributeError, ZeroDivisionError) as error:
        raise ValueError(f"Invalid v0.1 production plan: {error}") from error

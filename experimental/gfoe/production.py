"""Plan nominal items per minute from a JSON request. No map or game inputs."""
import argparse
import json
import sys
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

from .rates import input_ratios, output_per_min, units_needed
from .recipes import BUILT_IN, machine_config, production_order


def rate(value, field):
    try:
        if type(value) in (int, str, Fraction):
            number = Fraction(value)
            if number >= 0:
                return number
    except (ValueError, ZeroDivisionError):
        pass
    raise ValueError(f"{field} must be a nonnegative rate or fraction")


def validate(data, game):
    required = {"targets", "machines", "headroom", "installed", "committed", "raw_limits"}
    optional = {"machine_caps", "existing_supply"}
    if not isinstance(data, dict) or not required <= data.keys() <= required | optional:
        raise ValueError(f"Expected fields {sorted(required)} and optional {sorted(optional)}")
    request = dict(data, headroom=rate(data["headroom"], "headroom"))
    for field in optional:
        request.setdefault(field, {})
    for field in sorted(request.keys() - {"headroom"}):
        if not isinstance(request[field], dict):
            raise ValueError(f"{field} must be an object")
    for field in ("targets", "installed", "committed", "raw_limits", "existing_supply"):
        request[field] = {item: rate(value, f"{field}.{item}") for item, value in request[field].items()}
    if not request["targets"] or game.raw.intersection(request["targets"]):
        raise ValueError("Provide at least one manufactured target and no raw targets")
    order = production_order(request["targets"], game.recipes, game.raw)
    for field in ("installed", "committed", "machine_caps", "existing_supply"):
        unknown = request[field].keys() - game.recipes.keys()
        if unknown:
            raise ValueError(f"Unsupported products in {field}: {sorted(unknown)}")
    for item, used in request["committed"].items():
        if used > request["installed"].get(item, 0):
            raise ValueError(f"Committed exceeds installed for {item}")
    for item, cap in request["machine_caps"].items():
        if type(cap) is not int or cap < 0:
            raise ValueError(f"Expected nonnegative integer machine cap for {item}")
    limits = request["raw_limits"].keys()
    if not game.raw.intersection(order) <= limits <= game.raw:
        raise ValueError(f"raw_limits must cover {sorted(game.raw.intersection(order))} "
                         f"and may only contain {sorted(game.raw)}")
    machines = request["machines"]
    for category, name in machines.items():
        if not isinstance(name, str) or name not in game.speeds.get(category, {}):
            raise ValueError(f"Invalid machine for {category}: {name}")
    for item in order:
        if item not in game.raw and game.recipes[item].category not in machines:
            raise ValueError(f"Missing machine for {game.recipes[item].category}")
    return request, order


def surplus(request, item):
    return installed(request, item) - request["committed"].get(item, Fraction(0))


def installed(request, item):
    return request["installed"].get(item, Fraction(0)) + sum(
        capacity for capacity, _ in request.get("reuse", {}).get(item, ()))


def supplied(request, item):
    """Finished output already available. Unlike idle capacity it needs no ingredients."""
    return request["existing_supply"].get(item, Fraction(0))


def machine_rate(request, item, game):
    recipe = game.recipes[item]
    return output_per_min(recipe, machine_config(recipe.category, request["machines"][recipe.category], game.speeds))


def consumption(request, item, recipe, directed, remaining):
    """Allocate residual work after finished supply. Return inputs, the next
    marginal recipe and the output left before that recipe changes."""
    normal = input_ratios(recipe)
    batches = request.get("reuse", {}).get(item)
    if not batches:
        return {k: (directed + remaining) * v for k, v in normal.items()}, normal, None, None
    idle = rate(request["installed"].get(item, 0), item) - rate(request["committed"].get(item, 0), item)
    if idle < 0:
        raise ValueError(f"Committed exceeds installed for {item}")
    reused = dict.fromkeys(normal, Fraction(0))
    marginal, left = normal, None
    for capacity, ratios in [(idle, normal), *batches]:
        used = min(remaining, capacity)
        for k in reused:
            reused[k] += used * ratios[k]
        remaining -= used
        if used < capacity:
            marginal, left = ratios, capacity - used
            break
    inputs = {k: reused[k] + (directed + remaining) * v for k, v in normal.items()}
    return inputs, marginal, left, reused


def balances(request, order, scale, game):
    """Gross demand and right-hand slope of production at a uniform plan fraction.

    Directed work satisfies demand first. Only the residual can consume finished
    supply. Both automatic and directed work require the same recipe inputs.
    """
    slope = defaultdict(Fraction, request["targets"])
    demand = defaultdict(Fraction, {k: v * scale for k, v in slope.items()})
    for item in order:
        floor = request["directed"].get(item, 0)
        residual = demand[item] - floor * scale
        change = slope[item] - floor
        if item in game.raw:
            yield item, demand[item], residual, change, None, None, None
            continue
        made = residual - supplied(request, item)
        active = made > 0 or (made == 0 and change > 0)
        recipe = game.recipes[item]
        inputs, marginal, left, reused = consumption(request, item, recipe, floor * scale, max(0, made))
        yield item, demand[item], residual, change, inputs, left, reused
        for ingredient, ratio in input_ratios(recipe).items():
            demand[ingredient] += inputs[ingredient]
            slope[ingredient] += floor * ratio + (change * marginal[ingredient] if active else 0)


def maximum(request, order, game):
    """Advance exactly to the next exhausted surplus or binding supply/cap.

    Between events each demand is linear. Reused machines can change the
    marginal input rate, but every additional unit still consumes ingredients.
    """
    scale = Fraction(0)
    while scale < 1:
        step = 1 - scale
        limiting = []
        for item, demand, residual, change, _, left, _ in balances(request, order, scale, game):
            if item in game.raw:
                remaining = request["raw_limits"][item] - demand
                slope = change
            else:
                # Advance to the next finished-supply breakpoint. Idle machines
                # still need inputs, so exhausting them changes only the cap.
                extra = residual - supplied(request, item)
                if extra < 0 and change > 0:
                    step = min(step, -extra / change)
                if extra >= 0 and change > 0 and left is not None:
                    step = min(step, left / change)
                if item not in request["machine_caps"]:
                    continue
                floor = request["directed"].get(item, 0)
                capacity = request["machine_caps"][item] * machine_rate(request, item, game)
                # max(directed, demand - supply - idle) must fit the cap.
                if floor:
                    step = min(step, capacity / floor - scale)
                    if capacity == floor * scale:
                        limiting.append(item)
                        continue
                remaining = capacity + surplus(request, item) - extra - floor * scale
                slope = change + floor
            if slope > 0:
                if remaining == 0:
                    limiting.append(item)
                step = min(step, remaining / slope)
        if limiting:
            return scale, sorted(limiting)
        scale += step
    return scale, []


def requirements(request, order, scale, game):
    products, raw = {}, {}
    for item, demand, residual, _, inputs, _, reused in balances(request, order, scale, game):
        if item in game.raw:
            limit = request["raw_limits"][item]
            raw[item] = dict(required=demand, limit=limit, deficit=max(Fraction(0), demand - limit))
            continue
        recipe = game.recipes[item]
        available = surplus(request, item)
        directed = request["directed"].get(item, 0) * scale
        remaining = max(Fraction(0), residual - supplied(request, item))
        made = directed + remaining
        used = min(available, remaining)
        excess = max(Fraction(0), -residual)
        demand += excess
        operating = made - used
        per_machine = machine_rate(request, item, game)
        count = units_needed(operating, per_machine)
        planned = count * per_machine
        expanded = units_needed(operating, per_machine, request["headroom"])
        cap = request["machine_caps"].get(item)
        products[item] = dict(
            required=demand, installed=installed(request, item),
            committed=request["committed"].get(item, Fraction(0)), surplus=available, surplus_used=used,
            operating=operating, machine=request["machines"][recipe.category],
            per_machine=per_machine, required_machines=count, planned_capacity=planned,
            utilization=operating / planned if count else Fraction(0),
            excess_capacity=planned - operating, reserved_machines=expanded - count,
            machine_cap=cap, machine_deficit=max(0, count - cap) if cap is not None else 0,
            inputs=inputs)
        if reused is not None:
            products[item]["reused_inputs"] = reused
        if item in request["directed"]:
            products[item].update(directed=directed, excess_output=excess)
        if request["existing_supply"]:
            products[item].update(existing_supply=supplied(request, item), existing_supply_used=demand - made)
    return dict(products=products, raw=raw)


def data_source(game):
    limits = "No modules, beacons, productivity or quality."
    if game.source.kind == "built-in":
        return f"Factorio {game.source.game_version} base recipes unlocked. {limits}"
    return (f"Exported Factorio {game.source.game_version} game data, SHA-256 {game.source.sha256}. Recipes unlocked. "
            f"{limits} Fuel and power estimates use built-in values.")


def plan(data, game=BUILT_IN, *, directed=None, reuse=None):
    request, order = validate(data, game)
    request["reuse"] = reuse or {}
    request["directed"] = directed or {}
    if directed:
        order = production_order(request["targets"].keys() | directed.keys(), game.recipes, game.raw)
    fraction, limiting = maximum(request, order, game)
    targets = {item: dict(requested=value, achieved=value * fraction, deficit=value * (1 - fraction))
               for item, value in request["targets"].items()}
    result = dict(
        version="gfoe-production-plan/0.1", rates="nominal items/min", feasible=fraction == 1,
        uniform_fraction=fraction, targets=targets, headroom=request["headroom"],
        limiting_constraints=[dict(item=item, kind="raw_limit" if item in game.raw else "machine_cap")
                              for item in limiting],
        assumptions=[
            data_source(game),
            "Steady nominal rates only. Fuel and power assumed.",
            "Surplus is idle capacity. Inputs cover reused and new production.",
            "Caps apply to new machines per product. Headroom is reserved, never built.",
            "No physical delivery or sustained operation verified in Factorio."],
        required=requirements(request, order, Fraction(1), game))
    if request["existing_supply"]:
        result["assumptions"].append("Existing supply is finished output. Its own inputs are not planned.")
    if fraction < 1:
        result["achievable"] = requirements(request, order, fraction, game)
    return result


def summary(result):
    status = "feasible" if result["feasible"] else "INFEASIBLE"
    lines = [f"{status} at requested rates ({result['rates']}). "
             f"Achievable fraction {result['uniform_fraction']}.",
             f"Expansion headroom {result['headroom']} of new operating throughput."]
    for constraint in result["limiting_constraints"]:
        lines.append(f"Limited by {constraint['kind']} for {constraint['item']}.")
    for item, target in sorted(result["targets"].items()):
        lines.append(f"{item}: requested {target['requested']}, achieved {target['achieved']}, "
                     f"deficit {target['deficit']}")
    for section in ("required", "achievable"):
        if section not in result:
            continue
        lines.append(f"\n{section.capitalize()} ({result['rates']})")
        for item, row in result[section]["products"].items():
            inputs = ", ".join(f"{value} {name}" for name, value in row["inputs"].items())
            cap = row["machine_cap"] if row["machine_cap"] is not None else "none"
            lines.append(f"{item}: need {row['required']}, installed {row['installed']}, "
                         f"committed {row['committed']}, surplus used {row['surplus_used']} "
                         f"of {row['surplus']}, new output {row['operating']}, total inputs {inputs}")
            lines.append(f"  {row['required_machines']} x {row['machine']} "
                         f"(capacity {row['planned_capacity']}, utilization {row['utilization']}, "
                         f"excess {row['excess_capacity']}), reserve {row['reserved_machines']}, "
                         f"cap {cap}, machine deficit {row['machine_deficit']}")
        for item, row in result[section]["raw"].items():
            lines.append(f"{item}: need {row['required']}, limit {row['limit']}, deficit {row['deficit']}")
    return "\n".join(lines + [""] + result["assumptions"])


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    parser.add_argument("--out", type=Path, help="New plan JSON file, default stdout")
    args = parser.parse_args()
    try:
        result = plan(json.loads(args.request.read_bytes(), parse_float=Fraction,
                                 object_pairs_hook=unique_fields))
        output = json.dumps(result, default=str, sort_keys=True, indent=2, allow_nan=False) + "\n"
        if args.out:
            with args.out.open("x", encoding="utf-8", newline="\n") as handle:
                handle.write(output)
        else:
            sys.stdout.buffer.write(output.encode("utf-8"))
        print(summary(result), file=sys.stderr)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

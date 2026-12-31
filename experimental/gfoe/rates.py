"""Exact machine rates, recipe ratios and round-up. Items per minute, no demand or map.

Written from the method documented in docs/RATE_CALCULATOR_EXTRACTION.md, after Rate Calculator 3.4.2
by raiguard. MIT notice: docs/licenses/RateCalculator-MIT.txt.
"""
from dataclasses import dataclass
from fractions import Fraction
from math import ceil

MINUTE = 60


@dataclass(frozen=True)
class MachineConfig:
    """One machine as it will run."""
    name: str
    speed: Fraction | int


def exact(value, field, positive=True):
    if not isinstance(value, (int, Fraction)):
        raise TypeError(f"{field} must be an int or Fraction, not {type(value).__name__}")
    if value < 0 or positive and not value:
        raise ValueError(f"{field} must be {'positive' if positive else 'nonnegative'}")
    return value


def crafts_per_min(recipe, machine):
    return Fraction(MINUTE * exact(machine.speed, "speed")) / exact(recipe.seconds, "seconds")


def output_per_min(recipe, machine, count=1):
    """Everything supplied and running nonstop. Not a delivery promise."""
    return exact(count, "count", False) * crafts_per_min(recipe, machine) * exact(recipe.amount, "amount")


def input_ratios(recipe):
    """Ingredient per unit of product, in recipe order."""
    made = exact(recipe.amount, "amount")
    return {item: Fraction(exact(used, item, False)) / made for item, used in recipe.ingredients.items()}


def units_needed(output, per_unit, headroom=0):
    """Whole machines or modules for an output."""
    return ceil(exact(output, "output", False) * (1 + exact(headroom, "headroom", False))
                / Fraction(exact(per_unit, "per_unit")))


def belt_items_per_min(belt_speed):
    """Both lanes, full compression, no stacking. Speed is the prototype's tiles per tick."""
    return Fraction(exact(belt_speed, "belt_speed")) * 480 * MINUTE


def belt_equivalents(rate, belt):
    """Exact. Callers decide how to round."""
    return Fraction(exact(rate, "rate", False)) / exact(belt, "belt")


@dataclass(frozen=True)
class ModuleCapacity:
    nominal: Fraction | int     # product/min if everything were supplied
    limited: Fraction | int     # product/min the module's own feeds allow
    bottleneck: str             # the product, or the internal item that limits it


def module_capacity(product, nominal, feeds):
    """One product fed by internal items that only it uses.

    nominal: items/min made in one module. feeds: internal item -> units per unit of product.
    """
    if product in feeds or nominal.keys() != {product, *feeds}:
        raise ValueError(f"Expected {product} and exactly the internal items that feed it")
    limits = {item: Fraction(exact(nominal[item], f"nominal {item}")) / exact(used, f"feed {item}")
              for item, used in feeds.items()}
    limits[product] = exact(nominal[product], f"nominal {product}")
    bottleneck = min(limits, key=lambda item: (limits[item], item != product, item))
    return ModuleCapacity(nominal[product], limits[bottleneck], bottleneck)

"""Request checks and siting shared by the preview and the production-driven engine."""
from contextlib import contextmanager
from decimal import Decimal
from fractions import Fraction

from .entities import preview
from .extract import require
from .spatial import PlacementError, destination_report, marks, place

MAX_MACHINES = 10000


def preferences(options):
    areas = {"reserved", "reuse_sites", "expansion_sites"}
    supported = areas | {"allow_cliff_removal", "destinations", "fixed", "ore"}
    require(isinstance(options, dict) and options.keys() <= supported,
            "Invalid or unsupported planning options")
    for field in ("fixed", "ore"):
        require(isinstance(options.get(field, {}), dict), f"Expected {field} by district")
    for key, point in options.get("fixed", {}).items():
        require(isinstance(point, dict) and point.keys() == {"x", "y", "orientation"}
                and all(type(v) is int for v in point.values()) and point["orientation"] in (0, 90),
                f"{key}: expected whole x, y and orientation 0 or 90")
    for key, anchor in options.get("ore", {}).items():
        require(isinstance(anchor, list) and len(anchor) == 2 and all(type(v) is int for v in anchor),
                f"{key}: expected ore patch anchor [x, y]")
    require(type(options.get("allow_cliff_removal", False)) is bool, "Expected boolean allow_cliff_removal")
    for key in areas & options.keys():
        rows = options[key]
        require(isinstance(rows, list) and len(rows) <= 64, f"Expected up to 64 {key} rectangles")
        for rect in rows:
            require(isinstance(rect, dict) and rect.keys() == {"x", "y", "width", "height"}
                    and all(type(v) is int for v in rect.values())
                    and min(rect["width"], rect["height"]) > 0, f"Invalid rectangle in {key}")
    require(isinstance(options.get("destinations", {}), dict), "Expected destinations by product")
    for item, point in options.get("destinations", {}).items():
        require(isinstance(point, dict) and point.keys() == {"x", "y"}
                and all(type(v) is int for v in point.values()), f"Expected whole x and y for {item} destination")
    return options


def exact_rate(value):
    # Bound decimal exponents before Fraction constructs arbitrarily large integers.
    text = str(value)
    require(len(text) <= 80, "Rate exceeds preview precision limit")
    if "e" in text.lower():
        exponent = text.lower().split("e")[-1]
        require(-30 <= int(exponent) <= 30, "Rate exponent outside preview range")
    if type(value) in (Decimal, float):
        require(Decimal(text).is_finite(), "Expected a finite rate")
        return Fraction(text)
    return value


def production_request(data):
    require(isinstance(data, dict), "Expected production_request object")
    data = data.copy()
    if "headroom" in data:
        data["headroom"] = exact_rate(data["headroom"])
    for key in ("targets", "installed", "committed", "raw_limits", "existing_supply"):
        if isinstance(data.get(key), dict):
            data[key] = {item: exact_rate(value) for item, value in data[key].items()}
    return data


def check_machines(result):
    machines = sum(row["required_machines"] + row["reserved_machines"]
                   for row in result["required"]["products"].values())
    require(machines <= MAX_MACHINES, f"Plan exceeds the {MAX_MACHINES} machine preview limit including reserves")


def check_marks(options, targets, bounds):
    for item, (x, y) in marks(options).items():
        require(item in targets, f"Destination for {item}, which is not a target")
        require(bounds["min_x"] <= x < bounds["max_x"] and bounds["min_y"] <= y < bounds["max_y"],
                f"Destination for {item} is outside the map")


@contextmanager
def internal_checks():
    """After request validation only a rejected edit is the caller's fault."""
    try:
        yield
    except PlacementError:
        raise
    except ValueError as exc:
        raise RuntimeError("Planner failed its internal checks") from exc


def sited(world, districts, options, products, game, choices=None):
    placements = place(world, districts, options, products, game)
    by_id = {d["id"]: d for d in districts["districts"]}
    for site in placements:
        if site["status"] == "placed":
            district = by_id[site["id"]]
            product = district["outputs"][0]["item"] if len(district["outputs"]) == 1 else None
            if choices and product in choices and district.get("layout_id") == choices[product][1]["id"]:
                from .annotations import preview as imported_preview
                site["layout"] = imported_preview(district, choices[product])
            else:
                site["layout"] = preview(district, site, game)
    return placements, destination_report(districts, placements, marks(options))


def site_warnings(options, districts, placements, destinations):
    warnings = ["Footprints for player review only. Construction, routing and delivery are unverified."]
    warnings.extend(districts["warnings"])
    if districts["reused"]:
        warnings.append("Idle capacity uses declared rates. Its location and machine counts are unknown.")
    if options.get("allow_cliff_removal"):
        warnings.append("Cliff removal is allowed for this preview.")
    for site in placements:
        if site["status"] != "placed":
            warnings.append(f"{site['id']} is {site['status']}. {site['reason']}")
        if site.get("stock_warning"):
            warnings.append(f"{site['id']}: {site['stock_warning']}")
    for row in destinations:
        if row["basis"] == "none":
            warnings.append(f"{row['item']} has no located ore or destination. Its position is arbitrary.")
    return warnings


def resite(world, districts, options, products, game, previous):
    """Try prior automatic sites first. Only soft preferences can be relaxed."""
    prior = {d["id"]: previous[d["id"]]["point"] for d in districts["districts"]
             if previous.get(d["id"], {}).get("point") and d["id"] not in options["fixed"]}
    if not prior:
        return sited(world, districts, options, products, game)
    preferred = preferences(dict(options, fixed={**prior, **options["fixed"]}))
    try:
        held = sited(world, districts, preferred, products, game)
    except PlacementError:
        return sited(world, districts, options, products, game)
    if all(p["status"] == "placed" for p in held[0]):
        return held
    retry = sited(world, districts, options, products, game)
    return max((held, retry), key=lambda result: sum(p["status"] == "placed" for p in result[0]))

"""Bridge exports to integer, half-open world rectangles and conservative tile masks."""
import math
from decimal import Decimal

from .extract import LAYERS, Mask, pad, require


def entries(data, layer):
    rows = data.get(layer, [])
    if rows == {}:  # Factorio encodes empty Lua tables as objects on some releases.
        return []
    require(isinstance(rows, list), f"Expected array for {layer}")
    return rows


def number(value):
    return type(value) in (int, float, Decimal) and abs(value) <= 10**15 and math.isfinite(value)


def point(row, integer=False):
    require(isinstance(row, dict), "Expected a map object")
    x, y = row.get("x"), row.get("y")
    require(number(x) and number(y), "Expected numeric x and y")
    if integer:
        require(type(x) is int and type(y) is int, "Expected integer tile coordinates")
    return math.floor(x), math.floor(y)


def bounds_of(data):
    require(isinstance(data, dict) and isinstance(data.get("bounds"), dict), "Expected map bounds")
    bounds = data["bounds"]
    x, y = point(bounds.get("left_top"), True)
    r, b = point(bounds.get("right_bottom"), True)
    require(0 < r - x <= 32768 and 0 < b - y <= 32768 and (r - x) * (b - y) <= 64_000_000,
            "Expected positive map bounds within the preview size limit")
    return x, y, r, b


def rectangle(x, y, width, height, kind):
    return dict(x=x, y=y, width=width, height=height, kind=kind)


def boxed(box, kind):
    require(isinstance(box, list) and len(box) == 4 and all(map(number, box)), f"Invalid {kind} box")
    left, top, right, bottom = box
    require(left <= right and top <= bottom, f"Inverted {kind} box")
    x, y = math.floor(left), math.floor(top)
    # A point-sized entity (e.g. a cargo pod) still protects its tile.
    return rectangle(x, y, max(1, math.ceil(right) - x), max(1, math.ceil(bottom) - y), kind)


def boxes(row, kind):
    require(isinstance(row, dict), f"Invalid {kind} entity")
    if "box" in row:
        yield boxed(row["box"], kind)
    else:
        yield rectangle(*point(row), 1, 1, kind)
    if row.get("secondary_box") is not None:
        yield boxed(row["secondary_box"], kind)


def validate_export(data, bounds):
    """Check full bridge snapshots while retaining older, partial preview inputs."""
    if "format_version" not in data:
        return
    require(type(data["format_version"]) is int and data["format_version"] == 2,
            "Expected map format_version 2")
    if "exporter_version" not in data and "chunks_scanned" not in data:
        return
    for layer in (*LAYERS, "generated_chunks", "resources", "water_runs", "enemy_spawners"):
        require(layer in data, f"Incomplete Format 2 export: missing {layer}")
    x, y, r, b = bounds
    require(all(value % 32 == 0 for value in bounds), "Expected chunk-aligned export bounds")
    chunks = set()
    for row in entries(data, "generated_chunks"):
        cx, cy = point(row, True)
        require(x <= cx * 32 < r and y <= cy * 32 < b, "Generated chunk outside export bounds")
        require((cx, cy) not in chunks, "Duplicate generated chunk")
        chunks.add((cx, cy))
    total = (r - x) * (b - y) // 1024
    for key, expected in (("chunks_scanned", len(chunks)), ("chunks_missing", total - len(chunks))):
        require(type(data.get(key)) is int and data[key] == expected,
                f"Invalid {key} for generated_chunks and bounds")
    require(chunks, "No generated chunks. Choose a center on generated terrain.")


def normalize(data):
    x, y, r, b = bounds_of(data)
    validate_export(data, (x, y, r, b))
    terrain, resources, structures = [], [], []
    if "water_runs" in data or "water_cells" in data:
        for row in entries(data, "generated_chunks"):
            cx, cy = point(row, True)
            left, top = max(x, cx * 32), max(y, cy * 32)
            right, bottom = min(r, cx * 32 + 32), min(b, cy * 32 + 32)
            if left < right and top < bottom:
                terrain.append(rectangle(left, top, right - left, bottom - top, "generated"))
    runs = entries(data, "water_runs")
    for row in runs:
        xy = point(row, True)
        require(type(row.get("n")) is int and row["n"] > 0, "Invalid water run length")
        terrain.append(rectangle(*xy, row["n"], 1, "water"))
    for layer, kind in (("tree_cells", "tree"), ("water_cells", "water")):
        if kind == "water" and runs:
            continue
        for cell in entries(data, layer):
            size = data.get("cell_size")
            require(type(size) is int and size > 0, "Expected positive cell_size")
            terrain.append(rectangle(*point(cell, True), size, size, kind))
    for layer in ("rocks", "cliffs"):
        for row in entries(data, layer):
            terrain.extend(boxes(row, layer[:-1]))
    for row in entries(data, "resources"):
        rx, ry = point(row)
        amount = row.get("amount")
        require(isinstance(row.get("name"), str) and (amount is None or number(amount)),
                "Invalid resource name or amount")
        if isinstance(amount, Decimal):
            amount = float(amount)
        resources.append(dict(x=rx, y=ry, name=row["name"], amount=amount))
    for layer in (*LAYERS[:-2], "enemy_spawners"):
        for row in entries(data, layer):
            for rect in boxes(row, layer):
                name = row.get("ghost_name", row.get("name", layer))
                require(isinstance(name, str), f"Invalid {layer} name")
                structures.append(dict(rect, name=name))
    for layer in ("zones", "protected_zones", "reserved_infrastructure"):
        for row in entries(data, layer):
            box = row.get("box") if isinstance(row, dict) else row
            structures.append(dict(boxed(box, "reserved"), name=layer))
    return dict(bounds=dict(min_x=x, min_y=y, max_x=r, max_y=b), terrain=terrain,
                resources=resources, structures=structures)


def extent(rect):
    x, y = rect["x"], rect["y"]
    return x, y, x + rect["width"], y + rect["height"]


def protected_box(rect):
    kind = rect["kind"]
    margin = {"enemy_spawners": 8, "reserved": 0}.get(kind, 1)
    if kind == "rails" or (kind == "entity_ghosts" and "rail" in rect["name"]):
        margin = 6
    return pad(extent(rect), margin)


def masks(world, options):
    bounds = world["bounds"]
    box = bounds["min_x"], bounds["min_y"], bounds["max_x"], bounds["max_y"]
    free, clearing = Mask(box), Mask(box)
    for rect in world["terrain"]:  # generated coverage always precedes exclusions
        kind = rect["kind"]
        if kind == "generated":
            free.paint(extent(rect), True)
        elif kind == "water" or (kind == "cliff" and not options.get("allow_cliff_removal")):
            free.paint(extent(rect))
        elif kind == "cliff":
            clearing.paint(extent(rect), True)
    for row in world["resources"]:
        x, y = row["x"], row["y"]
        free.paint((x, y, x + 1, y + 1))
    for rect in world["structures"]:
        free.paint(protected_box(rect))
    for rect in options.get("reserved", []):
        free.paint(extent(rect))
    return free, clearing

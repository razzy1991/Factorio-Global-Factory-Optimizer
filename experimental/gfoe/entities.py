"""Local, unrotated preview geometry. Only the pinned original plate bank can export."""
import base64
import hashlib
import json
import zlib
from functools import lru_cache
from itertools import islice

from experimental.districts.planner import ACCESS, arrange
from .integrate import ROOT, check_geometry
from .production_layouts import repeated
from .rates import input_ratios, output_per_min
from .recipes import BUILT_IN, machine_config

# Catalog origins in the original Factorio coordinate system. Never load a
# blueprint from a request, saved plan or map.
BANKS = {
    0: (206, -215, "08fff14fe9acee59a0037cc800bfaa6667154ddd7982af041f199e534f0b9a6b"),
    4: (167, -215, "6df127f3c3cbbe1d9f8a27724303b1e2f8f2599444700e8103b9ed35a19913a1"),
}


def bank_mismatch(items, game):
    """Why a checked bank making these plates cannot be used with this game data, or None.

    The banks were checked at the built-in rates: 48 stone furnaces per plate on full ordinary belts.
    """
    if game.belt < BUILT_IN.belt:
        return f"The checked bank needs {BUILT_IN.belt} items/min on one belt. This game data gives {game.belt}."
    for item in items:
        checked, now = (output_per_min(c.recipes[item], machine_config("smelting", "stone-furnace", c.speeds), 48)
                        for c in (BUILT_IN, game))
        if now != checked:
            return f"The checked bank makes {checked} {item}/min. With this game data it makes {now}."
        if input_ratios(game.recipes[item]) != input_ratios(BUILT_IN.recipes[item]):
            return f"The checked bank was built for a different {item} recipe."
    return None


@lru_cache(maxsize=2)
def blueprint(index):
    x, y, digest = BANKS[index]
    try:
        data = json.loads((ROOT / "smelter-blueprint-catalog.json").read_bytes())
        bp = data["blueprints"][index]["blueprint"]
    except (OSError, ValueError, IndexError, TypeError, KeyError):
        return None
    if hashlib.sha256(json.dumps(bp, sort_keys=True).encode()).hexdigest() != digest:
        return None
    if index == 0:
        entities = [dict(e, group="D1-M1", id=e["entity_number"], direction=e.get("direction", 0))
                    for e in bp["entities"]]
        ports = [dict(kind=k, normal=[0, 1], position=[x + dx, y + 55])
                 for k, dx in (("in", 6.5), ("out", 5.5))]
        module = dict(box=[x, y, x + 11, y + 55], reserved=False, ports=ports)
        check_geometry([dict(modules=[module])], dict(entities=entities, wires=bp["wires"]), bp)
    return bp


def bank(index, x, y):
    # Turn the native north/south bank clockwise into the planner's 55-wide strip.
    left, top, _ = BANKS[index]
    for e in blueprint(index)["entities"]:
        p = e["position"]
        yield dict(name=e["name"], x=x + 55 - (p["y"] - top), y=y + p["x"] - left,
                   direction=(e.get("direction", 0) + 4) % 16)


def rows(x, y, width, height, machine, recipes, storage):
    """Two rows with a shared output lane, or individual mall chests."""
    size = 2 if machine in ("stone-furnace", "steel-furnace") else 3
    mid = y + height // 2
    start = x + 3
    pairs = {i // 2 for i in range(0, len(recipes) - 1, 2)
             if recipes[i:i+2] == ["copper-cable", "electronic-circuit"]}

    def tile(name, u, v, direction=0):
        return dict(name=name, x=u + .5, y=v + .5, direction=direction)

    for u in range(x, x + width):
        paired = (u - start) // size in pairs
        if not storage and not paired:
            yield tile("transport-belt", u, mid, 4)
        for side in (-1, 1):
            lane = mid + side * (size + 3 + storage - paired)
            if y <= lane < y + height:
                yield tile("transport-belt", u, lane, 12)
    for i, recipe in enumerate(recipes):
        side = 1 if i % 2 else -1
        u = start + i // 2 * size
        if i // 2 in pairs:
            # Face a cable maker directly into a circuit assembler.
            if side < 0:
                yield tile("inserter", u + 1, mid)
            yield dict(name=machine, recipe=recipe, x=u + size / 2,
                       y=mid + .5 + side * (size + 1) / 2, direction=0)
            yield tile("inserter", u, mid + side * (size + 1), 0 if side < 0 else 8)
            if side > 0:
                yield tile("inserter", u + 2, mid + size + 1)
            continue
        v = mid + side * (1 + storage)
        yield dict(name=machine, recipe=recipe, x=u + size / 2,
                   y=v + .5 + side * (size + 1) / 2, direction=0)
        # Factorio inserters face their pickup tile.
        yield tile("inserter", u, v, 0 if side < 0 else 8)
        yield tile("inserter", u + 1, v + side * (size + 1), 0 if side < 0 else 8)
        if storage:
            yield tile("steel-chest", u, mid + side)


def preview(district, site, game=BUILT_IN):
    if "schematic" in district:
        return repeated(district["schematic"], ACCESS, game)
    modules = district["modules"]
    entities, reserves = [], []
    catalog = site.get("catalog")
    if catalog and blueprint(catalog["index"]):
        index = catalog["index"]
        layout = dict(status="validated" if index == 0 else "blueprint-backed",
                      entities=list(bank(index, ACCESS, ACCESS)), reserves=[])
        if index == 0:
            # Same checked bank edge as blueprint(), turned clockwise by bank().
            layout["ports"] = [dict(kind=kind, medium="belt", items=[row["item"] for row in flows],
                                    position=[ACCESS, ACCESS + offset], normal=[-1, 0])
                               for kind, flows, offset in (("in", district["inputs"], 6.5),
                                                           ("out", district["outputs"], 5.5))]
        return layout
    if catalog and catalog["index"] == 4:
        # Keep the compact audited envelope even without the private catalog.
        for i, m in enumerate(modules):
            entities.extend(rows(ACCESS, ACCESS + 9 * i, 55, 9, m["machine"],
                                 [next(iter(m["steps"]))] * 48, False))
        return dict(status="schematic", entities=entities, reserves=[])

    _, offsets = arrange(modules, origins=True)
    origins = iter(offsets)
    # Share the two modules' built slots, keeping all reserved strips empty.
    direct = {next(iter(m["steps"])): m["machines"] for m in modules if "copper-cable" in m["direct"]}
    pairs = min(direct.get("copper-cable", 0), direct.get("electronic-circuit", 0))
    shared = iter(["copper-cable", "electronic-circuit"] * pairs +
                  [item for item, count in direct.items() for _ in range(count - pairs)])
    backed = True
    for m in modules:
        w, h = m["module_size"]
        recipes = (item for item, step in m["steps"].items() for _ in range(step["machines"]))
        if pairs and "copper-cable" in m["direct"]:
            recipes = shared
        for i in range(m["built_modules"] + m["reserved_modules"]):
            dx, dy = next(origins)
            x, y = ACCESS + dx, ACCESS + dy
            if i >= m["built_modules"]:
                reserves.append(dict(x=x, y=y, width=w, height=h))
                continue
            batch = list(islice(recipes, m["slots"]))
            if not batch:
                continue
            if (m["machine"] == "stone-furnace" and len(batch) == 48 and (w, h) == (55, 11)
                    and batch[0] in ("iron-plate", "copper-plate") and not bank_mismatch(batch[:1], game)
                    and blueprint(0)):
                entities.extend(bank(0, x, y))
            else:
                backed = False
                entities.extend(rows(x, y, w, h, m["machine"], batch, "/row-" in m["id"]))
    return dict(status="blueprint-backed" if backed else "schematic", entities=entities, reserves=reserves)


if __name__ == "__main__":
    plate = blueprint(0)
    if not plate:
        raise SystemExit("Pinned plate bank unavailable. No schematic export.")
    raw = json.dumps(dict(blueprint=plate), separators=(",", ":")).encode()
    print("0" + base64.b64encode(zlib.compress(raw)).decode())

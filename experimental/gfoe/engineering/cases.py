"""Original Bridge v2 fixtures. All coordinates are synthetic, in tiles."""

IRON = "iron-ore"
COPPER = "copper-ore"
PLATES = {"iron-plate": 900, "copper-plate": 900}
SCIENCE = {"automation-science-pack": 60, "logistic-science-pack": 60}
PATCHES = [(IRON, -400, 0), (IRON, 200, 0), (COPPER, -100, 0), (COPPER, 480, 0)]
PORTS = {"iron-ore": [-145, 0], "iron-plate": [-108, 10]}
RECEIVER = {plate: [0, 0] for plate in PLATES}


def bounds(size):
    half = size // 2
    return dict(left_top=dict(x=-half, y=-half), right_bottom=dict(x=half, y=half))


def fixture(targets, patches=PATCHES, size=1024, **options):
    chunks = range(-size // 64, size // 64)
    world = dict(format_version=2, bounds=bounds(size), water_runs=[],
                 generated_chunks=[dict(x=x, y=y) for x in chunks for y in chunks],
                 resources=[dict(name=name, x=x + i + .5, y=y + j + .5, amount=10)
                            for name, x, y in patches for i in range(-15, 15) for j in range(-15, 15)])
    request = dict(targets=targets, installed={}, committed={}, headroom=0,
                   machines=dict(smelting="steel-furnace", crafting="assembling-machine-2"),
                   raw_limits={IRON: 900, COPPER: 900})
    return dict(map=world, production_request=request, options=options)


def grove(size=1024, spacing=None):
    data = fixture({"iron-plate": 900}, [(IRON, 0, 0)], size)
    if spacing:
        radius, cell = (120, 4) if spacing == 4 else (110, 1)
        data["map"].update(cell_size=cell, tree_cells=[
            dict(x=x, y=y) for x in range(-radius, radius, spacing)
            for y in range(-radius, radius, cell)])
    return data


def chambers():
    data = fixture({"iron-gear-wheel": 400}, [], 64)
    data["map"].update(zones=[[5, -32, 32, 32], [-32, -11, 5, 0], [-32, 19, 5, 32]],
                       resources=[dict(name=IRON, x=8, y=-27, amount=9000)])
    return data


def established(rate):
    data = fixture({pack: rate for pack in SCIENCE}, [(IRON, -210, 0), (COPPER, -130, 105)], 512,
                   reserved=[dict(x=-155, y=-68, width=76, height=32)])
    data["production_request"].update(installed={"iron-plate": 300}, committed={"iron-plate": 75})
    data["map"].update(structures=[dict(name="steel-furnace", box=[-145, -15, -108, 15]),
                                   dict(name="transport-belt", box=[-108, 10, 96, 14])],
                       rails=[dict(box=[-256, -88, 256, -86])])
    return data


def cases():
    """Yield name, API request, and any unsupported objective behind the diagnostic."""
    yield "separate", fixture(PLATES), None
    yield "competing", fixture(PLATES, [(IRON, -350, 0), (IRON, 350, 0), (COPPER, 0, 0)]), None
    stock = fixture({"iron-plate": 900}, [(IRON, -160, 0)], 512)
    stock["map"]["resources"].append(dict(name=IRON, x=10, y=0, amount=40))
    yield "stock", stock, None
    yield "forest", grove(spacing=4), None
    yield "chambers", chambers(), None
    mines = [(IRON, -170, 0), (COPPER, 170, 0)]
    yard = dict(x=-72, y=-32, width=144, height=64)
    for name, windows in [("distributed", []), ("central", [yard])]:
        data = fixture(PLATES, mines, 512, reuse_sites=windows)
        data["map"]["structures"] = [dict(name="steel-chest", box=[-4, -4, 4, 4])]
        yield name, data, None
    for name, purpose in [("unloading", "Connect to working unload ports"),
                          ("bus", "Tap spare directional lanes"),
                          ("rail", "Use connected train service")]:
        data = fixture({"electronic-circuit": 300}, mines, 512)
        if name != "bus":
            data["map"]["rails"] = [dict(box=[-256, -8, 256, -6])]
        if name == "unloading":
            data["map"]["train_stops"] = [dict(name="train-stop", box=[-90, -6, -88, -4])]
            data["map"]["structures"] = [dict(name="steel-chest", box=[-86, -5, -70, -4])]
        if name == "bus":
            data["map"]["structures"] = [dict(name="transport-belt", box=[-220, -3, 220, 3])]
        yield name, data, purpose
    data = fixture(SCIENCE, mines, 512, reserved=[dict(x=-80, y=-25, width=160, height=50)])
    data["map"].update(rails=[dict(box=[0, -256, 2, 256])], protected_zones=[[-99, 33, 99, 78]],
                       entity_ghosts=[dict(ghost_name="steel-furnace", box=[-52, -60, -50, -58])],
                       cliffs=[dict(box=[48, -50, 88, -46])],
                       water_runs=[dict(x=-100, y=-90, n=200)])
    data["map"]["generated_chunks"].remove(dict(x=0, y=-2))
    yield "protected", data, None
    yield "circuits", fixture({"electronic-circuit": 300}, [(IRON, -160, -65), (COPPER, -160, 65)], 512), None
    yield "mall", fixture({"inserter": 20, "transport-belt": 30, "assembling-machine-1": 5}), None
    yield "science", fixture(SCIENCE), None
    yield "established", established(60), None
    yield "expansion", established(90), None
    for name, product in [("oil", "petroleum-gas"), ("power", "electricity"),
                          ("foundry", "molten-iron"), ("freshness", "agricultural-science-pack")]:
        yield name, fixture({product: 60}, [], 128), "Unsupported recipe"

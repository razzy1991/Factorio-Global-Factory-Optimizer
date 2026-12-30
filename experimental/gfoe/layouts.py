"""Match district instances with the audited smelter catalog. Everything else keeps a schematic estimate."""
from dataclasses import dataclass
from math import inf

from experimental.districts.planner import ACCESS, up

from . import entities


@dataclass(frozen=True)
class Layout:
    id: str
    index: int          # blueprint in the local smelter catalog, see entities.BANKS
    core: tuple         # tiles, long side horizontal, without access space
    machine: str
    product: str
    rate: int           # nominal items/min
    machines: dict      # recipe -> machines built


BANK = "stone-furnace"
LAYOUTS = (
    Layout("stone-iron-bank", 0, (55, 11), BANK, "iron-plate", 900, {"iron-plate": 48}),
    Layout("stone-copper-bank", 0, (55, 11), BANK, "copper-plate", 900, {"copper-plate": 48}),
    Layout("stone-steel-bank", 4, (55, 18), BANK, "steel-plate", 180, {"iron-plate": 48, "steel-plate": 48}),
)
READINESS = {"validated": "construction-ready", "blueprint-backed": "blueprint-backed", "schematic": "schematic"}


def companions(machines):
    """Products a combined bank makes for itself, given the machine planned for each new product."""
    return {item for l in LAYOUTS if all(machines.get(k) == l.machine for k in l.machines)
            for item in l.machines if item != l.product}


def select(district, growth, room):
    """The layout for one district, or None and why. Banks may be partly used, down to half."""
    steps = {step: use for m in district["modules"] for step, use in m["steps"].items()}
    machines = {m["machine"] for m in district["modules"]}
    items = " and ".join(sorted(steps))
    options = [l for l in LAYOUTS if l.machines.keys() == steps.keys()]
    if not options:
        return None, f"No catalog layout for {items} in one district."
    layout = next((l for l in options if machines == {l.machine}), None)
    if not layout:
        return None, f"No catalog layout for {items} with {', '.join(sorted(machines))}."
    for step, built in layout.machines.items():
        if up(steps[step]["required"] * (1 + growth)) > built:
            return None, "Reserved growth needs more space than one catalog bank."
        if 2 * steps[step]["required"] < built:
            return None, "Less than half of a catalog bank is needed, so a smaller estimate is used."
        if built - steps[step]["machines"] > room.get(step, inf):
            return None, "A full catalog bank would exceed the machine cap."
    return layout, None


def apply_layouts(result, caps):
    """Give matching districts the catalog size and machine counts. Return reasons for the others."""
    districts, reasons = result["districts"], {}
    room = dict(caps)
    for d in districts:
        for m in d["modules"]:
            for step, use in m["steps"].items():
                if step in room:
                    room[step] -= use["machines"]
    for d in districts:
        layout, reason = select(d, result["policy"]["growth"], room)
        if not layout:
            reasons[d["id"]] = reason
            continue
        for m in d["modules"]:
            (step, use), = m["steps"].items()
            built = layout.machines[step]
            if step in room:
                room[step] -= built - use["machines"]
            use["machines"] = built
            m.update(machines=built, slots=built, built_modules=1, reserved_modules=0, module_size=[55, 11])
        spare = round(min(layout.machines[s] / u["required"] for m in d["modules"] for s, u in m["steps"].items()), 4)
        d["headroom"].update(production=spare, spatial=spare)
        d.update(core_size=list(layout.core), size=[n + 2 * ACCESS for n in layout.core], layout_id=layout.id,
                 catalog=dict(index=layout.index, core=list(layout.core), access=ACCESS))
        if not entities.blueprint(layout.index):
            reasons[d["id"]] = "The pinned catalog blueprint is not available here. Only its dimensions are used."
    result["machines"]["construct"] = sum(m["machines"] for d in districts for m in d["modules"])
    result["area"] = sum(d["size"][0] * d["size"][1] for d in districts)
    return reasons

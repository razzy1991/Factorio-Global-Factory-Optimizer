"""Optional annotated maps. Pillow with Arial or DejaVu Sans. Render the pinned baseline."""
from functools import lru_cache
from math import hypot
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ..api import integrated_plan
from ..preview_map import extent
from .cases import PORTS, cases
from .run import reference
from .score import score

INK, GRAY, TEAL = "#172c43", "#50647a", "#00695e"
BLUE, COPPER = "#2866ad", "#b24c16"
VIEWS = {
    "forest": ("01    Iron smelting in a forest", (0, 10, 1.48), "900 iron plates / min",
               "The bank avoids clearing and sits 135.5 tiles from ore.",
               "Clear a strip and keep six tiles for the ore feed."),
    "circuits": ("02    A local green circuit line", (-80, 0, 2.48), "300 circuits / min",
                 "The first placement anchors assembly near the origin.",
                 "Run plates inward and leave the east side for output."),
    "expansion": ("03    Growing a science campus", (-72, 14, 1.78), "90 red + 90 green packs / min",
                  "New iron and science straddle the existing bus.",
                  "Keep new lines south and use the old bank’s output."),
}


@lru_cache(None)
def font(size, bold):
    try:
        return ImageFont.truetype("arialbd.ttf" if bold else "arial.ttf", size * 2)
    except OSError:
        return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", size * 2)


def chart(name, data):
    title, (cx, cy, scale), demand, before, after = VIEWS[name]
    canvas = Image.new("RGB", (2800, 1536), "#ffffff")
    draw = ImageDraw.Draw(canvas)

    def label(x, y, text, size=17, color=INK, bold=False, anchor="lm"):
        draw.text((2*x, 2*y), text, font=font(size, bold), fill=color, anchor=anchor)

    def rect(x, y, r, b, color):
        draw.rectangle((2*x, 2*y, 2*r, 2*b), fill=color)

    label(36, 40, title, 31, bold=True)
    label(1364, 40, demand, 22, GRAY, anchor="rm")
    current = integrated_plan(data)
    for index, plan in enumerate((current, reference(name, current))):
        left = 36 + index * 680
        right = left + 648
        color = TEAL if index else INK
        label(left, 100, "PLAYER REFERENCE" if index else "CURRENT GFOE", 19, color, True)
        haul = score(data, plan, ports=PORTS)["total"]
        label(right, 100, f"{haul:,.0f} item-tiles/min", 21, color, True, "rm")
        rect(left, 128, right, 620, "#f3f6f9")

        def xy(x, y):
            return left + 324 + scale*(x-cx), 374 + scale*(y-cy)

        def box(bounds, fill, title="", size=15, ink="white"):
            x, y, r, b = bounds
            x, y = xy(x, y)
            r, b = xy(r, b)
            rect(max(x, left), y, min(r, right), b, fill)
            if title:
                label((x+r)/2, (y+b)/2, title, size, ink, True, "mm")

        for tick in range(-256, 257, 32):
            x, y = xy(tick, tick)
            if left < x < right:
                rect(x, 128, x+.5, 620, "#dce5ec")
            if 128 < y < 620:
                rect(left, y, right, y+.5, "#dce5ec")
        if name == "forest":
            box((-120, -120, 120, 120), "#dcefe6")
            for u in range(-112, 120, 16):
                for v in range(-112, 120, 16):
                    x, y = xy(u, v)
                    draw.ellipse((2*x-3, 2*y-3, 2*x+3, 2*y+3), "#a2c9b7")
            label(*xy(-110, -104), "Removable trees", 16, TEAL, True)
        if name == "expansion":
            box(data["map"]["rails"][0]["box"], GRAY)
            label(*xy(-243, -99), "Existing rail", 15, GRAY, True)
            box(extent(data["options"]["reserved"][0]), "#d8d0ee", "Reserved", 16, "#4c3b76")
            bank, bus = data["map"]["structures"]
            box(bus["box"], "#7660a7")
            label(*xy(44, 24), "Bus", 15, "#4c3b76", True)
            box(bank["box"], "#58467c", "Old Fe")
        sites = {s["id"]: extent(s) for s in plan["placements"]}
        patches = {s["id"]: s["assigned_patch"] for s in plan["placements"] if "assigned_patch" in s}

        def arrow(start, end, ink):
            def edge(a, b):
                x, y, r, t = a
                dx, dy = b[0]+b[2]-x-r, b[1]+b[3]-y-t
                factor = max(abs(dx)/(r-x), abs(dy)/(t-y))
                return xy((x+r+dx/factor)/2, (y+t+dy/factor)/2)
            x, y = edge(start, end)
            u, v = edge(end, start)
            length = hypot(u-x, v-y)
            dx, dy = (u-x)/length, (v-y)/length
            tip = min(11, length*.8)
            draw.line((2*x, 2*y, 2*u, 2*v), ink, 6)
            draw.polygon([(2*u, 2*v)] + [(2*(u-dx*tip+side*dy), 2*(v-dy*tip-side*dx))
                                         for side in (-6, 6)], ink)

        for s in plan["placements"]:
            key = s["id"]
            if key in patches:
                p = patches[key]
                iron = p["name"] == "iron-ore"
                ink, symbol = (BLUE, "Fe") if iron else (COPPER, "Cu")
                x, y = p["anchor"]
                ore = (x, y, x+30, y+30)
                box(ore, "#c6dff9" if iron else "#ffdac2", symbol, 16, ink)
                box(sites[key], ink, symbol, 15)
                arrow(ore, sites[key], ink)
            else:
                box(sites[key], TEAL, "GC" if name == "circuits" else "Science", 16)
        for link in plan["districts"]["links"]:
            src, dst = link["from"], link["to"]
            if src in sites and dst in sites:
                arrow(sites[src], sites[dst], BLUE if link["item"] == "iron-plate" else COPPER)
        if name == "expansion":
            arrow((-225, -15, -195, 15), bank["box"], BLUE)
            port = (-109, 9, -107, 11)
            if not index:  # Bend the annotation around the copper label.
                draw.line([tuple(2*v for v in xy(*pt)) for pt in [(-108, 10), (-94, -32)]], "#58467c", 6)
                port = (-95, -33, -93, -31)
            arrow(port, sites["science-1"], "#58467c")
        if name == "circuits":
            label(*xy(-14, -67), "Iron  300/min", 17, BLUE, True, "mm")
            label(*xy(-14, 66), "Copper  450/min", 17, COPPER, True, "mm")
            if index:
                label(*xy(-75, 0), "Cable made inside GC", 16, TEAL, True)
        if name == "forest":
            label(*xy(23, -1), "Iron ore", 16, BLUE, True)
            label(*xy(25, -31 if index else 135), "Smelter", 16, BLUE, True)
        rect(left+18, 594, left+18+scale*32, 597, INK)
        label(left+27+scale*32, 595, "32 tiles", 14, GRAY)
        label(left, 652, (before, after)[index], 20, color, True)
    rect(36, 687, 1364, 688, "#dce5ec")
    legend = {"forest": "Fe = iron",
              "circuits": "Fe = iron      Cu = copper      GC = green circuits",
              "expansion": "Fe = iron      Cu = copper      Purple = existing or held"}[name]
    label(36, 723, "Pale = ore      Solid = production      " + legend, 17, GRAY)
    label(1364, 723, "Arrows show flow only   /   Same map and scale", 17, GRAY, anchor="rm")
    canvas.resize((1400, 768), Image.Resampling.LANCZOS).save(Path(__file__).with_name(name + ".png"))


if __name__ == "__main__":
    for key, request, _ in cases():
        if key in VIEWS:
            chart(key, request)

# Production layout gallery

![Twelve schematic production modules](layout-gallery.png)

From the repository root, generate an offline HTML gallery with a quarter-turn toggle.
The gallery embeds the existing GUI canvas renderer and synthetic local geometry.

```powershell
python -B -X utf8 -m experimental.gfoe.layout_gallery | Set-Content -Encoding utf8 gallery.html
python -B -m unittest experimental.gfoe.test_production_layouts
```

For the static image, open the HTML with `#print` at 1380 × 1988, 100% zoom.

## Scope and reuse

On main at `ac17368`, ten of these products already had solid recipes and generic
row support. The preview also paired cable with circuits, stored mall products in
chests and recognized a pinned iron-to-steel bank. Keep that bank for exact matches.
The new steel strip starts with supplied plates and coal. It does not replace the bank.
Advanced circuits and processing units use local base 2.1.25 recipe values only here.
Plastic, acid and all other incoming materials are external supplies.

`production_layouts.layout(product, orientation=0)` returns a fresh schematic from
`PRODUCTS`. It reuses `entities.rows` for machine, arm and chest positions, with
explicit lanes for extra ingredients and direct insertion output. The single
processing cell has its own north pipe stub and two vertical belts.
The GUI draws pipes as grey markers. Machine icons are generic for some products.

- Width and height are exclusive tile bounds. Entity centres and directions follow
  the existing preview convention. A 90° clockwise turn transforms entities, ports
  and repeat offset together. Render a turned result at zero additional rotation.
- Each port has an outward normal and edge position. Two items share opposite
  belt lanes. Each mirrored row needs its own feed. Mall products terminate at
  the interior chests and have no outbound belt. Retrieve them separately.
- Add `repeat_offset` to place another copy with a two-tile gap. Check routing,
  access, power and additional feeds independently. The gallery alone reserves no land.
- Each step's `craft_ceiling_per_min` is machine count × crafting speed × 60 ×
  batch yield / seconds. No modules or beacons. The paired assemblers could
  craft 270 circuits/min in isolation, but 540 cable/min divided by three caps
  this arrangement at 180 before inserter or belt limits. Cable alone has a
  1,080/min machine ceiling exceeding a single ordinary belt's modeled 900/min.
  Fuel supply, mixed lanes, power, storage saturation and fluid flow are unverified.

## Milestone 3B.1 · inspector only

[The workspace](../gui/README.md) fetches the gallery from
[`/api/layout-references`](API.md#get-apilayout-references). Select a district and
open **Schematic references**. The inspector starts with a matching product or
identifies the absence of a match. The gallery has its own canvas. Browsing the gallery never changes the plan or blueprint export.
Shared CI includes `experimental.gfoe.test_production_layouts`.

## Port loads

Matched districts report `schematic.ports_required`, described in the
[API](API.md). The cable strip needs 1,080/min on its output belt at full use, above the
900/min limit. Districts are split so that one strip is never asked for more than
900/min, so plans stay within it. All other planned modules fit at full use.
Inserter limits and uneven lanes are not modeled.

Repeated modules in a plan are joined by bridge belts where their lanes line up, with
one port per chain. [Belt routing](../gui/README.md#belt-routing-v03a) limits the whole
chain to one belt of the selected logistics tier. Five circuit modules need 1,350 copper/min.
A basic entry feeds three of them fully and a fourth in part. A fast entry feeds all five.

## Cable beside circuits

The engine makes copper cable inside each circuit district when both use
`assembling-machine-2`, because that matches the paired module. Circuits fed with cable by
belt match no layout and have no ports. Before v0.3b the planner switched to shared cable
from about 6,300 circuits/min. The decision now reads `matches a catalog layout`. A binding
machine cap or another machine still falls back to the weighted choice.

## Milestone 3B.2 · spatial catalog integration

The engine first checks pinned banks. A schematic must cover the entire district
with compatible recipes, machines, rates, inputs, direct insertion and storage.
Mixed rows, external cable for a direct pair and caps that prevent whole modules
keep the original estimate and a reason. Advanced circuits and processing units
remain gallery-only. No schematic is eligible for construction export.

Divide requested new output by the internal craft ceiling and round up. Repeat
with growth to size the empty bays. The last built module takes the remaining
fraction of work. At 900 circuits/min, five modules install 15 circuit assemblers
and 15 cable assemblers. Nominal 1,350 minus 900 requested leaves 450/min of
assembly capacity that the local cable machines cannot feed. At 810/min the last
module runs at half use. Raw limits can lower achievable output further.

The placement rectangle includes the two-tile gaps and four tiles of access on
every side. At 900/min it measures 91 × 20, or 108 × 20 with 20% growth. The
[renderer](../gui/src/entities.mjs) turns all copies, ports and empty bays
together. See [synthetic checks](../gui/README.md#verify-3b2) and [API](API.md).
Fuel, power, connections, delivery and sustained operation remain unverified.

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
  access, power and additional feeds independently. No land is reserved.
- Each step's `craft_ceiling_per_min` is machine count × crafting speed × 60 ×
  batch yield / seconds. No modules or beacons. The paired assemblers could
  craft 270 circuits/min in isolation, but 540 cable/min divided by three caps
  this arrangement at 180 before inserter or belt limits. Cable alone has a
  1,080/min machine ceiling exceeding a single ordinary belt's modeled 900/min.
  Fuel supply, mixed lanes, power, storage saturation and fluid flow are unverified.

## Deferred integration

After Milestone 3A review, a caller could match exact recipe, machine, count,
supply and envelope before selecting a schematic. Keep the existing bank priority,
fallback rows, access margins and reserved space. Use local 0° geometry with the
current GUI transform. Keep preview-only recipes out of production solving and
export. The focused test module runs explicitly, outside the shared CI list.

Checks cover static geometry, belt continuity, reach endpoints, ports, rotation and
recipe arithmetic. No terrain, blueprint import, construction or sustained operation
was tested.

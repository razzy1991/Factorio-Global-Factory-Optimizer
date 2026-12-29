# Bounded automation science model

## Rates and decisions

Choose integer automation packs per simulated minute q, a bank layout for each ore, patch withdrawals, and assembler counts. The horizon H is in minutes. The objective covers one science type at the existing map reference. Assume normal quality, no modules or beacons, unlocked recipes and sufficient external electricity.

| Flow or machine | Requirement |
|---|---|
| Packs, gears | q of each per minute |
| Iron ore and plates | 2q of each per minute |
| Copper ore and plates | q of each per minute |
| Coal at the smelter gates | 3q × 3.2 s × 0.09 MW / 4 MJ = 27q/125 per minute |
| Gear and pack assemblers | ceil(q/90) and ceil(q/9), respectively |
| Iron and copper smelting modules | ceil(2q/900) and ceil(q/900), respectively |

The local base 2.1.23 recipes use two iron plates per gear and one gear plus one copper plate per pack. Assembling machine 2 at speed 0.75 takes 0.5/0.75 and 5/0.75 seconds per craft respectively. A catalog 0 module has 48 stone furnaces at speed 1. The single-line assumption caps it at 900 plates/min. [Recipe definitions](https://github.com/wube/factorio-data/blob/master/base/prototypes/recipe.lua) and [default recipe duration](https://lua-api.factorio.com/latest/prototypes/RecipePrototype.html#energy_required)

For material m let d be 2q or q. For every selected patch p, withdrawal f is a nonnegative integer with

```text
sum(f for p serving m) = d
f <= min(assumed feed per patch, floor(snapshot stock / H))
d <= 4 × 900
27q <= 125 × available coal per minute
0 <= q <= target
```

The four output ports are pooled. Upstream cost per item is the rounded-up sum of Euclidean distances from patch centroid to loader and loader to unloading hub. Allocate cheapest first. Moving any feasible unit from a more expensive source to an available cheaper source cannot increase cost. This argument depends on one sink per ore and independent caps. Shared traffic or fixed activation costs would invalidate it.

## Placement and construction

Each layout retains every prior row. Use installed modules first. Activate an owned spare or retain it and add at most one new row per ore. Install only the shortfall. Allow one spare per ore and at most four total slots per ore. An idle prior machine stays installed. No overbuilding for speculative demand.

For k active plus reserved slots the rectangle is (13k − 2) × 55 tiles, transposed for odd quarter turns. Half-open rectangles include the gaps. Every footprint must pass the terrain mask and all pairwise exclusion checks. New anchors lie on an eight-tile grid. Compact and spare alternatives alternate in order of estimated local length within each group. Limit each expansion branch to N entries. Selection is equivalent to one binary choice per layout, one choice per material, with incompatible pairs forbidden.

For each active lane i, length L is the sum of separately rounded-up Manhattan distances from mean unloading port to inlet and outlet to map reference. Fill installed lanes then new lanes in row order, up to 900 items/min each. Unused lanes carry zero. The budget B is hard.

```text
C = sum(348 + L for new modules) + new gear and pack assemblers <= B
T = sum(patch flow × upstream distance) + sum(lane flow × L)
J = C/348 + (w/4) × T/(900 × 348) + P × missing/348
```

C counts new entities plus one assumed belt per tile. T estimates item-tiles/min. The normalizers are one module and a full line over 348 tiles. Missing counts productive materials without a spare. The experimental (w, P) values are frugal (0, 0), balanced (4, 60), haul (16, 60) and growth (4, 300). Zero demand needs no construction. First maximize q, then minimize J, then C, T and shortlist indices. A preference cannot purchase a protected tile.

## Bounded reference

Module counts change only after multiples of 450 packs/min. Visit these bands from the capped target down. For each pair the district build cost is constant within a band. Additional assembler cost is nondecreasing. Binary search finds the greatest affordable integer q in that band. Reprice the last partially filled lanes at q. Upstream cost is identical across pairs at the same q. Stop after the first band containing a feasible pair. This certifies the best pair in the enumerated lists only. Greedy and repair visit subsets.

For lists of n and m entries, enumeration checks nm pairs per visited band. Four repair passes check at most 4(n+m) pairs. Both share layout generation, sorting and the final audit. No statistical confidence interval on capacity follows from the timing trials. Power distribution, fuel routes, assembly footprints, rail construction, belt collisions and train queues lie outside the model.

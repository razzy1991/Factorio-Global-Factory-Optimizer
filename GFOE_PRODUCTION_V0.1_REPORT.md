# GFOE Production Planner v0.1

[Request](experimental/gfoe/production_request.json) · [Plan](experimental/gfoe/production_plan.json) · [Tests](experimental/gfoe/test_production.py)

Run from the repository root with Python 3.11. The standard library is sufficient.

```sh
python -B -m experimental.gfoe.production experimental/gfoe/production_request.json --out my-plan.json
python -B -m unittest -v experimental.gfoe.test_production
```

The CLI writes a new JSON file or prints JSON to stdout if you omit `--out`. The summary goes to stderr. A valid request can produce an infeasible plan. Check `feasible`. Invalid requests, unsupported recipes and cycles stop with an error.

## Example result

All rates are **nominal items per minute**. Nothing was verified in Factorio.

The example asks for 60 automation and 60 logistic science packs per minute. Of 30 installed circuits, 10 are committed elsewhere. The remaining 20 can produce circuits for inserters when supplied with ingredients. Copper ore alone limits the plan to **7/15**, or 28 packs of each type. The original targets remain infeasible.

| Resource | Required at 60 each | Limit | Deficit | Used at 28 each |
|---|---:|---:|---:|---:|
| Iron ore | 450 | 280 | 170 | 210 |
| Copper ore | 150 | 70 | 80 | 70 |
| New copper furnaces | 4 | 2 | 2 | 2 |

Each automation pack needs 2 iron and 1 copper. Each logistic pack needs 5.5 iron and 1.5 copper. At equal rates q, the pair needs 7.5q iron and 2.5q copper per minute. Copper allows 70 / 2.5 = 28 pairs. Iron allows 280 / 7.5 pairs and two steel furnaces allow 75 / 2.5 = 30 pairs. At 28 pairs, idle capacity supplies 20 circuits and new machines supply 8. All 28 circuits require 28 iron plates and 84 cables.

## Request and plan conventions

- Use the item names in [recipes.py](experimental/gfoe/recipes.py). Supply `targets`, `machines` by category, `headroom`, `installed`, `committed` and `raw_limits`. Give a limit for every reachable ore, even if existing surplus covers all demand. Only iron ore and copper ore are external raw materials.
- Specify nonnegative numbers or fraction strings such as `"1/3"`. Omitted product entries in installed and committed mean zero. Committed cannot exceed installed. Optional `machine_caps` are nonnegative integer counts of new machines per product. Omitted caps are unlimited.
- In `gfoe-production-plan/0.1`, rates and ratios are exact fraction strings. Counts are integers. `required` sizes the full request, including any shortfalls. For infeasible plans, `achievable` sizes the largest uniform share separately. Only targets scale.
- The planner sums direct and downstream demand before drawing each product's installed minus committed surplus. This surplus is idle machine capacity. The `inputs` rows cover all demand served by reused and new machines. `operating` counts only new-machine output. v0.1 has no input for surplus output already being produced. Machines are dedicated per product. Planned capacity equals the rounded-up machine count times its nominal rate. Utilization is operating throughput divided by planned capacity, or zero without new machines. Excess capacity is the difference.
- Headroom is a fraction of new operating throughput. After using excess capacity, reserve enough extra machines to cover that expansion. Reserves consume no inputs and do not count against build caps. The plan makes no guarantee that expansion can be supplied.
- Ingredient demand scales linearly with targets. New-machine output starts growing once idle capacity runs out. The planner advances by exact fractions to each next event until it reaches a binding cap, an ore limit or the full request. This handles shared inputs and tied limits without rounding target rates.

## Coverage and limits

The 12 recipes cover iron, copper and steel plates, iron gears, copper cable, electronic circuits, transport belts, inserters, assembling machines 1 and 2, and automation and logistic science packs. Machine choices are assembling machines 1–3 for crafting and stone, steel or electric furnaces for smelting. Values come from the installed Factorio 2.1.23 `base/prototypes/recipe.lua` and `base/prototypes/entity/entities.lua`, including the [default craft time](https://lua-api.factorio.com/latest/prototypes/RecipePrototype.html#energy_required). The game files are unnecessary at runtime.

Only the listed single-product solids are supported. No fluids, multi-output recipes, Space Age, modules, beacons, productivity or quality effects. Fuel, power, unlocks are assumed. No map inputs, physical delivery, placement or sustained operation checks.

## Verification and next step

The correction started at `47d8b8e` and merged `origin/main` at `da67a48` into the PR branch. The new tests exposed missing ingredients in S5, fully idle circuit production and the zero-ore case before the fix. All 15 planner tests passed, including two identical CLI runs matching the checked-in JSON. All 52 tests across the seven workflow modules passed in 16.75 s with private fixtures. The first run hit a Smelter checksum mismatch. The rerun used a temporary test directory with an existing byte-matching release.

[Reference scenarios](experimental/gfoe/reference/production_v01_scenarios.json) S1, S2 and S3 matched exact recipe rates, machine counts, item balances and external supply. S6 matched the iron limit, 8/11 scale, deliveries and shortfalls. S5 required 450 circuits, 1,350 cables, 450 iron plates and 675 copper plates per minute. New output was 150, 990, 150 and 675 respectively. Two new circuit machines and six new cable machines suffice. Ore demand was 450 iron and 675 copper. The reference uses catalog modules for plates. This check uses stone furnaces for new plate production.

A local check of 500 requests with Python random seed 8 varied three targets, installed and committed capacity, three machine caps and both ore limits. All reported fractions satisfied ingredient balances and limits. For all 392 constrained cases, adding 10⁻¹⁵ to the fraction exceeded a limit.

Harry reviews PR #8 and the capacity assumptions. Production Planner v0.2 remains a separate milestone.

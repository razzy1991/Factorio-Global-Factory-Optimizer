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

The example asks for 60 automation and 60 logistic science packs per minute. Of 30 installed circuits, 10 are committed elsewhere. The remaining 20 supply inserters. Both ores limit the plan to **2/3**, or 40 packs of each type. The original targets remain infeasible.

| Resource | Required at 60 each | Limit | Deficit | Used at 40 each |
|---|---:|---:|---:|---:|
| Iron ore | 430 | 280 | 150 | 280 |
| Copper ore | 120 | 70 | 50 | 70 |
| New copper furnaces | 4 | 2 | 2 | 2 |

For equal pack rates q above 20, iron demand is 7.5q − 20 and copper demand is 2.5q − 30. Both limits give q = 40. Two steel furnaces have nominal copper capacity 75. They operate at 70, so the furnace cap alone would allow a higher rate. The two ore limits are the binding constraints.

## Request and plan conventions

- Use the item names in [recipes.py](experimental/gfoe/recipes.py). Supply `targets`, `machines` by category, `headroom`, `installed`, `committed` and `raw_limits`. Give a limit for every reachable ore, even if existing surplus covers all demand. Only iron ore and copper ore are external raw materials.
- Specify nonnegative numbers or fraction strings such as `"1/3"`. Omitted product entries in installed and committed mean zero. Committed cannot exceed installed. Optional `machine_caps` are nonnegative integer counts of new machines per product. Omitted caps are unlimited.
- In `gfoe-production-plan/0.1`, rates and ratios are exact fraction strings. Counts are integers. `required` sizes the full request, including any shortfalls. For infeasible plans, `achievable` sizes the largest uniform share separately. Only targets scale.
- The planner sums direct and downstream demand before drawing each product's installed minus committed surplus. Existing production has its own inputs. New operating throughput alone drives ingredient flows. Machines are dedicated per product. Planned capacity equals the rounded-up machine count times its nominal rate. Utilization is operating throughput divided by planned capacity, or zero without new machines. Excess capacity is the difference.
- Headroom is a fraction of new operating throughput. After using excess capacity, reserve enough extra machines to cover that expansion. Reserves consume no inputs and do not count against build caps. The plan makes no guarantee that expansion can be supplied.
- Demand grows linearly between points where a surplus runs out. The planner advances by exact fractions to each next event until it reaches a binding cap, an ore limit or the full request. This handles shared inputs and tied limits without rounding target rates.

## Coverage and limits

The 12 recipes cover iron, copper and steel plates, iron gears, copper cable, electronic circuits, transport belts, inserters, assembling machines 1 and 2, and automation and logistic science packs. Machine choices are assembling machines 1–3 for crafting and stone, steel or electric furnaces for smelting. Values come from the installed Factorio 2.1.23 `base/prototypes/recipe.lua` and `base/prototypes/entity/entities.lua`, including the [default craft time](https://lua-api.factorio.com/latest/prototypes/RecipePrototype.html#energy_required). The game files are unnecessary at runtime.

Only the listed single-product solids are supported. No fluids, multi-output recipes, Space Age, modules, beacons, productivity or quality effects. Fuel, power, unlocks and supply to existing capacity are assumed. No map inputs, physical delivery, placement or sustained operation checks.

## Verification and next step

From `67ee79f`, the six original modules gained one companion module with 12 passing tests. The seven workflow modules ran in a fresh local clone in 4.77 s with 37 passes and 12 expected private-input skips. With the private fixtures and matching pinned releases, all 49 passed in 14.43 s. The first private run stopped at the existing Smelter checksum guard because one local copy used CRLF. The rerun used an existing byte-matching release. No release files changed.

Two CLI runs produced identical JSON matching the example. A separate local check of 500 seeded requests confirmed the reported fractions were feasible. For all 384 constrained cases, adding 10⁻¹⁵ to the fraction exceeded a limit. This check supplements the hand calculations in the tests.

Harry reviews PR #8 and the capacity assumptions. Production Planner v0.2 remains a separate milestone.

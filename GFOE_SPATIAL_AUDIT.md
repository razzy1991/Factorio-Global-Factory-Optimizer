# Spatial audit of Graphical Preview 0.1

Baseline [8ed3e34](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/commit/8ed3e346218ac8194bd1377bd49fb315171fb0ea), the merge of #14. Scope is the integrated preview, distinct from the optional physical replay. No production changes. Run from the repository root with Python 3.11.

```sh
python -B -m experimental.gfoe.engineering.probe
python -B -m unittest experimental.gfoe.test_preview.OreTests
```

The [probe](experimental/gfoe/engineering/probe.py) uses [original maps](experimental/gfoe/engineering/cases.py). Coordinates below are tiles, boxes half-open. A center can lie between tiles. All rates are requested items/min. None proves physical delivery.

## One request end to end

1. Send `fixture(SCIENCE)` to [integrated_plan](experimental/gfoe/api.py). It validates options and exact rates, then [solves production](experimental/gfoe/production.py) before looking at land. Red and green at 60 each with assembler 2, steel furnaces, zero headroom and 900/min per raw limit are feasible. Iron demand is 450, copper 150. A deficit would retain requested footprints and an infeasible status.
2. [normalize and masks](experimental/gfoe/preview_map.py) turn a Bridge v2 export into integer rectangles and tile rows. The map spans [−512,512) on both axes. All chunks generated, water runs empty. Only observed land can open. Remove water, default cliffs, resources, structures and reservations. Normal structures get a one-tile margin, rails and rail ghosts six, spawners eight. Removables populate a separate clearing mask.
3. [adapt](experimental/districts/adapter.py) separates idle throughput and new machines. [plan_districts](experimental/districts/planner.py) groups recipes, sizes modular strips, reserves access and matches net links. The [district audit](experimental/districts/audit.py) runs before coordinates exist. Cable and gears made inside science never appear as external hauls.
4. [place → layout](experimental/gfoe/spatial.py) builds four-connected same-material patches. Each 30×30 patch here contains 9,000 units. Science (64×50) goes first at (−32,−25), centered on origin. Iron (27×19) chooses +200 over −400 and starts at (85,−10). Copper (19×19) chooses −100 over +480 and starts at (−60,−10). All ore centers have y = 0. Positions here are top left.
5. Site ranking first takes the first nonempty tier of reuse windows, expansion windows or all land. Within it the minimum sampled score wins, ties by y then x. Each winner consumes its rectangle. Patch choice is checked again at the actual site. Science preceded both suppliers, so no replay. Three placements complete. Counting ore and plate links once gives **105,001.88 item-tiles/min**. Final pack destinations have no coordinates. Neither a belt nor a lab is implied.

## Reproduced defects and quality losses

Each row names a probe and a testable expectation. These are quality or policy defects, not assertions that a documented heuristic promised optimality.

| Witness | Minimal change and observation | Diagnosis and proposed disposition |
|---|---|---|
| Free clearing changes the winner | `grove()` vs `grove(spacing=4)`. One 900 iron plate target, 39×19 estimate, one patch at zero. Add 4×4 tree cells across [−120,120)². Distance **36.503 → 135.501**. The original site remains legal. | **Retire** the default tree/rock penalty if free means zero cost. Today the implementation follows the [documented clearing score](experimental/gfoe/API.md) but conflicts with the free-removal policy under that interpretation. Trees never close the mask. Retain optional clearing counts and distinct cliff consent. |
| Unseen extent changes the ranking | Keep `grove(512, 10)` with one column of trees every ten tiles inside [−110,110)². Change only bounds to 4096², no new generated chunks. Center (−0.5,35.5) becomes (−0.5,119.5). | **Replace** global diagonal scaling of both distances. Unknown land changes the price of a tile eightfold. For this one-link origin case the combined distance cost of another 84 tiles falls from 0.0580 to 0.00725. A local distance budget or measured transport cost needs calibration. |
| An avoidable partial plan | `chambers()`, gears 400. Only rooms 37×21 and 37×19 remain in 64². The 37×19 smelter takes (−32,−30) in the taller room. A 24×21 consumer cannot fit. Mark the shorter room a reuse window, with no change to legality. Both fit at (−32,0) and (−26,−32). | **Extend** reservation with a bounded retry on a displaced district. This proves a missed feasible placement. It does not require a new production solver. |
| Sample misses a strictly better site | `sampling()` on a bare 256² single-patch map. Same `fits`, same cost. Winner (−20,−44) costs 0.047652. Checking every legal start gives (−20,−42) at 0.044890, **6.15%** above minimum for the sample. | **Extend** sampling near obstacles and refine locally. 238 eligible rows give stride three. The best row is skipped. Keep a tiny exhaustive oracle for tests. This is a score gap for one district only. |

## What the leads do and do not establish

- **Preserve** validation, exact production, balances, masks, bitset fit search and player precedence. `fits` tests whole rectangles, including interior obstructions. A feasible row is found before sampling. Columns scored are extrema around the focus and outer inset extrema, not every legal x. Unknown terrain must never become a shortcut.
- **Preserve** #14 patch components and stock warnings. **Extend** assignment to joint stock and route checks if multiple sinks draw one patch. Stock shortfall for one minute precedes haul, unknown stock incurs no shortfall. A centroid can fall off an irregular patch. No mining yield, path feasibility or patch depletion horizon follows.
- **Extend** the second pass. “Largest first, no correction” is incomplete. Area then ID controls both passes. If an assigned supplier precedes a placed consumer, `place` can run the entire layout again with preliminary downstream positions. It keeps the revision if no previously placed ID disappears. See `test_later_consumer_changes_patch`. No comparison of total haul or alternate orders. A missing consumer cannot trigger its own repair.
- **Extend** infrastructure semantics. The probe declares 800 idle plates/min and moves a furnace from x = −300 to +300. The gear center stays (0,−0.5). The declaration is illustrative, not capacity inferred from one furnace. `structures`, `train_stops` and `rails` reach exclusion masks. Neither port ownership nor bus direction nor connected service reaches `layout`. Clear reuse windows bias sites, idle supply offsets production, neither proves a connection. Preserve these protections. The separate [physical adapter](experimental/gfoe/physical.cjs) has more information on pinned cases.
- **Replace** distance to a weighted center as a proxy for multiple non-ore links when evaluating total transport. With ore the logistics term uses the weighted mean of individual distances. Without ore it uses distance to the mean point. Two equal flows at ±100 can score zero logistics at zero despite 100 tiles mean haul. Whether this changes real rankings often is unmeasured.
- **Preserve** the 20/35/15/30 priorities for review. 35% is a coefficient, not the observed share of cost. A 100-tile difference contributes 0.02417 on 1024², against up to 0.20 clearing and 0.30 collar loss. “Space” is distance to prior centers or clamped origin, not area. Only the footprint is reserved. A free eight-tile collar is neither a guaranteed second bank nor a protected corridor.

## Physical size check

**Extend** the strip estimator with calibrated shape alternatives. Compare equal machine counts and nominal rates, zero growth, stone furnaces at 18.75 plates/min. The [pinned adapter](experimental/gfoe/physical.cjs) checks the first 348-entity design. I read aggregate bounds and furnace counts from all eight local catalog entries, normalizing rotation. No blueprint strings, geometry exports or private map data are included. The first design was used to tune the estimator, so its match is calibration evidence.

| Machines and rate | Built blueprint bounds, long side first | Estimated core | Core area error | With 4 tiles access per edge | Gross area above blueprint |
|---|---|---|---|---|---|
| 48 at 900 | 55×11 or 58×11 | 55×11 | 0% or −5.2% | 63×19 | +97.9% or +87.6% |
| 96 at 1,800 | 55×18 or 58×18 | 55×24 | +33.3% or +26.4% | 63×32 | +103.6% or +93.1% |

Area alone hides a three-tile shortfall along the long side of the 58-tile designs. At 96 the estimate stacks two strips with a two-tile gap. Access is intentional and may pay for routing. These are catalog builds, not an in-game test. Errors for steel furnaces, malls, science, rail throats and fluid plants remain hypotheses. Do not apply a global shrink factor or claim the forest case measures physical belt length.

[Player evidence](FACTORIO_ENGINEERING_RESEARCH.md) · [Replay, scores and original layouts](GFOE_ENGINEERING_BENCHMARKS.md)

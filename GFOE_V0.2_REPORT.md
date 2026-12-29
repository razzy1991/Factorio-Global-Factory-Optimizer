# GFOE v0.2 physical factory integration

Both Nauvis captures support a **placeable iron and copper pair** at 720 and 900 automation science packs/min. Each pair uses two iron modules and one copper module. The catalog ceiling is 900 packs/min if ore, fuel, electricity, transfers and assembly all keep up. The proposals are partial construction reviews. Sustained production and complete approval remain open.

The selected ore circuits on `user` clear the default terrain policy. On `imported`, both selected circuits cross protected cliffs. The separate cliff-explosives experiment cleared both networks under that explicit assumption. No save was modified.

## Local results

| Capture | Target and modeled SPM | Build units | Item-tiles/min | Reserved iron / copper | Overlap rejections | Validation time |
|---|---:|---:|---:|---:|---:|---:|
| [user 720](experimental/gfoe/v02/user-720.json) | 720 | 1,641 | 788,400 | 1 / 0 | 669 | 1,580 ms |
| [user 900](experimental/gfoe/v02/user-900.json) | 900 | 1,663 | 985,500 | 1 / 0 | 669 | 1,597 ms |
| [imported 720](experimental/gfoe/v02/imported-720.json) | 720 | 1,831 | 1,238,400 | 1 / 1 | 48 | 1,168 ms |
| [imported 900](experimental/gfoe/v02/imported-900.json) | 900 | 1,853 | 1,548,000 | 1 / 1 | 48 | 1,180 ms |

The [eight-case results](experimental/gfoe/v02/results.json) include input checks, railway audit, coordination and fitting times from single runs on Windows with CPython 3.11 and Node 22.24.0. The table sums those phases. Each run loads the original capture, reconstructs the derived masks and starts a fresh headless optimizer process. File output is excluded.

The [research cost model](GFOE_MATHEMATICAL_MODEL.md) counts new smelter entities, estimated belt lengths and assembler counts. Item-tiles/min estimates material movement. Both figures exclude railway construction, fuel distribution, power and detailed downstream layouts. The 900 SPM case uses the same three modules as 720. The extra 22 build units cover two gear and twenty science assemblers.

The developed capture has 18,342 structures, 698 rails and 215 ghosts. The imported capture has 45 structures, no rails and no ghosts. Neither proposal credits existing rails or furnaces with service. The imported iron and copper patch-to-loader-to-hub distances are 297 and 427 tiles, compared with 204 and 178 on the developed map. Different deposits, water, generated terrain, station locations and protected space all affect the comparison.

## Physical placement and feedback

The coordinator keeps the existing bounded enumeration, 32 candidates per material and expansion branch, and the balanced cost preference. It checks compatible pairs in rate and cost order with a default budget of 64 physical attempts. The fixed railway overlay is audited once per run. The smelter fitter caches individual banks only within that verified input and policy. A failed fit releases both flexible choices. The search retains the first mathematical incumbent and independently valid components if the budget expires.

| Capture | Iron anchor and clockwise turn | Copper anchor and clockwise turn | New preparation |
|---|---|---|---|
| user | (8, 56), 90° | (−48, 72), 270° | 6 possible tree cells |
| imported | (−120, −128), 270° | (−56, −128), 270° | 4 possible tree cells and 1 rock |

The smelter optimizer v0.2.0 uses catalog index 0, Smelting - 48x Stone (lt) in-out. Each 11 × 55 module contains 348 entities. The three active modules occupy 1,485 entity tiles and produce 1,044 construction records. The fitter supplies transformed ore, plate and inferred coal ports. GFOE checks external access tiles, the two-tile gaps, reserved modules, actual entity positions, belt directions and wire endpoints. A spare stays owned by its bank and stays out of the export. Each local preview contains the smelter's Construction v1 and blueprint JSON under `partial_export`. Region order follows `owners`. An explicitly supplied prior freezes installed modules and reservations. The export contains new modules only.

The adapter filters trees and rocks from the smelter's blocking layer and records clearance separately at zero penalty. Cliffs require explicit opt-in. The original capture and sidecar screen protect water, resources, existing assets, ghosts, proposed station and rail space, zones and unknown terrain. Tree cells represent possible work. The preparation list includes external port access tiles.

The unrestricted cases fitted on their first compatible pair. In the 900 SPM restricted test on `user`, the search window was [0, 50, 90, 138). The initial iron bank [16, 80, 71, 117) overlapped the station equipment envelope [65, 37, 107.5, 99). The mathematical screen had allowed this site. The fitter rejected four pairs sharing that bank. The fifth placed iron at (8, 72) and copper at (0, 56), with three cache hits, 1,671 build units and 992,700 item-tiles/min. With one attempt, the same search preserved the 900 SPM mathematical proposal and exported only copper for review. The search budget limits the evidence for other locations.

## Railway and material interfaces

The adapter uses the v0.15.2 physical worker and the matching Construction v1 plan. It checks the geometry audit, directed station seams, through bypasses, complete round trips, rail and signal identities, station reservations, belt facing and wagon ports. It adds checks for capture bounds, ghosts, signals, stops, rolling stock and protected zones. The worker runs a strict terrain audit and, when needed, a second audit allowing cliff removal to isolate geometry errors. Each service stays inside its recorded component. The traversal records match the construction plan SHA-256 and cover individual forward 1–4 trips on cleared Factorio 2.1.23 test surfaces.

- **user** has two components, 1,167 proposed rails and 40 signals. Iron patch 106 and copper patch 9 serve their own unloading districts. The through iron circuit uses the other mine's turn. All 12 cliff-hit rail pieces are on uranium service 81. The full overlay remains blocked under the default policy.
- **imported** has three components, 1,515 proposed rails and 56 signals. Iron patch 8 crosses seven cliff-hit rail pieces. Copper patch 27 crosses one, shared with service 21-22. Coal services 51 and 57 have clear circuits in their own component. The selected ore routes need a new railway fit or explicit cliff removal.
- The opt-in 720 SPM cases pass the whole-overlay site checks with the same district placements. Rail preparation counts are contacts with pieces, station reservations or access tiles. Several contacts can refer to one obstacle.

The railway is a fixed proposal. The coordinator checks its service paths and terrain but does not generate alternative track or declare a failed route impossible. A disconnected component cannot supply a station in another component. A directed journey establishes movement on the tested geometry. It leaves mining, loading rates, dispatch, simultaneous traffic and sustained delivery unverified.

| Requirement per minute | 720 SPM | 900 SPM |
|---|---:|---:|
| Iron ore and plates | 1,440 | 1,800 |
| Copper ore and plates | 720 | 900 |
| Coal | 155.52 | 194.4 |
| Gears and packs | 720 each | 900 each |
| Gear / science assemblers | 8 / 80 | 10 / 100 |

The model assumes 1,800 ore/min per selected patch, 400 coal/min at the gates and a 120-minute horizon. Each district has four wagon outputs with a pooled assumed ceiling of 3,600 items/min. The physical banks have two iron inlet belts and one copper belt at 900 items/min each. The smelter's electrical estimate is 115.2 kW idle inserter drain plus 60 kW with all lamps lit. Inserter motion, stations, mining and assembly require additional power. The existing rail proposals have no coal service on `user`.

The remaining work is to connect miners to loaders, unloading belts to smelter inputs, fuel to each module, and plates and gears to the assemblers. Assembly footprints, electrical connections and train schedules require separate checks. The preview leaves estimated train capacity, measured capacity and verified delivery SPM unset. The model's interface ceilings and the cleared-surface journeys cannot establish those values.

## Reproduction

Run from the GFOE root. Keep all private captures and previews local. The default railway root is the sibling `../Factorio Railway Optimizer/Factorio Railway Optimizer`. Supply `--root` to override it. The two fixture files and terrain sidecars in `experimental/gfoe/data` identify the five required source files per map by hash. The adapter also checks the pinned offline HTML releases and the plan identity in `results/traversal152-{user,imported}.json`. Missing files and mismatched source hashes stop that run. No external packages are required.

```powershell
python -B -m unittest experimental.gfoe.test_integration experimental.gfoe.test_gfoe
python -B -m experimental.gfoe.experiments --out repeat-v02
python -B -m experimental.gfoe.integrate user --spm 720 --out user-review.json
python -B -m experimental.gfoe.integrate imported --spm 900 --out imported-review.json
```

Use new output paths. The single-review command supports `--area LEFT TOP RIGHT BOTTOM`, `--sites`, `--physical-budget`, `--prior`, `--cliff-explosives` and the research request parameters. Supplying a prior explicitly simulates installed assets. No output authorizes deployment. The six integration tests and six research tests passed. The checks cover original-map placement, removable obstacles, hash and component mismatch rejection, station orientation, budget exhaustion, incremental reuse and cliff opt-in.

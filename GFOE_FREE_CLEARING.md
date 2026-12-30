# Free clearing verification

Baseline `141577940f0dc83615e7ef7786f866dad890072a` (merged #17 including `58a6a74`). Tested implementation `224a9ea`. Step 1 only.

**Forest haul fell 73.1%** as the 39 × 19 bank moved from (−20, 126) to (−20, 27), matching the bare grove. Ore center distance fell from 135.501 to 36.503 tiles. Trees and rocks remain visible and have no effect on eligibility, ranking or ties. Only consented cliff coverage contributes to construction. The 20/35/15/30 weights, search, request, response and export are unchanged.

## Benchmark comparison

Haul in item-tiles/min against the [approved reference layouts](GFOE_ARCHITECTURE_V2.md#approved-haul-references). The gate uses unrounded values. Growth shows the largest center move in tiles at +50% demand, unchanged in every case. All 12 grown plans remain complete. Bold moves exceed eight tiles.

| Case | Before | After | Reference | 125% limit | Haul | Growth |
|---|---:|---:|---:|---:|---|---:|
| separate | 65,706.16 | 65,706.16 | 54,907.38 | 68,634.22 | Pass | **600.04** |
| competing | 65,706.16 | 65,706.16 | 54,907.38 | 68,634.22 | Pass | 6.58 |
| stock | 31,953.17 | 31,953.17 | 27,453.69 | 34,317.11 | Pass | **77.51** |
| forest | 121,950.83 | **32,853.08** | 27,453.69 | 34,317.11 | Fail → Pass | 6.50 |
| distributed | 375,651.67 | 375,651.67 | 306,005.29 | 382,506.62 | Pass | **77.51** |
| central | 306,006.20 | 306,006.20 | 306,006.20 | 382,507.75 | Pass | 3.04 |
| protected | 93,400.79 | 93,400.79 | 76,489.54 | 95,611.92 | Pass | **153.88** |
| circuits | 131,154.71 | 131,154.71 | 47,631.00 | 59,538.75 | Fail | 0.50 |
| mall | 52,341.67 | 52,341.67 | 25,924.69 | 32,405.86 | Fail | 0.00 |
| science | 105,001.88 | 105,001.88 | 66,003.24 | 82,504.05 | Fail | 0.71 |
| established | 122,774.85 | 122,774.85 | 55,448.21 | 69,310.26 | Fail | 5.52 |
| expansion | 192,080.14 | 192,080.14 | 81,375.68 | 101,719.60 | Fail | **57.70** |

- Haul passes rose from 6/12 to 7/12. Combined layout passes remain 3/12 (distributed, central, protected). Separate, competing, stock and forest still fail proximity. Forest exceeds the 24.505 + 10 tile limit by about two tiles.
- Only forest changed in the benchmark rows. No collisions or protected overlaps. All 22 new ore links across the complete cases have correct labels. Both reuse cases used 225/225 idle iron plates/min. All nine example verdicts held. Ore-life warnings remain on all 12. Chambers remains partial and seven objectives remain unsupported.
- Both original stability pairs now pass, up from zero. Sparse grove center at 4096 changed from (−0.5, 119.5) to (−0.5, 35.5), matching 512.
- **Known failure retained until Step 5.** Changing only bounds from 1024 to 2048, 4096 or 7936 moved processing-1 on protected from (32, −118) to (−248, −76), 283.13 tiles on both revisions. Other complete cases and chambers stayed fixed. An isolated diagnostic with diagonal 200 held protected fixed at 1024 and 4096. Production still uses the map diagonal.

## Graphical preview

Chrome at 1600 × 1080, Fit then three zoom-ins, 2.97 px/tile. Imported the map from `grove(spacing=4)` then `grove()` against the local Python backend. Requested 900 iron plates/min with steel furnaces, assembling machine 2, zero headroom and idle capacity, and 900/min per ore.

| Selected bank | Before | After |
|---|---|---|
| Forest | ![Forest before](experimental/gui/screenshots/forest-before.png) | ![Forest after](experimental/gui/screenshots/forest-after.png) |
| Bare | ![Bare before](experimental/gui/screenshots/bare-before.png) | ![Bare after](experimental/gui/screenshots/bare-after.png) |

Enter selected the district, Space deselected it and a canvas click selected it again. Forest showed 60 tree cells and bare showed zero after map replacement. Both showed zero rock and cliff boxes. A mixed import counted one rock and one consented cliff, excluding an edge-touching rock. Editing the checkbox preserved the original plan’s consent. Checked an unplaced chambers estimate without counts, the HTTP 422 infeasible panel and the labeled complete demo.

## Checks and limits

Ran `python -B -m experimental.gfoe.engineering.run`, `.probe` and `.gates` on both revisions. Focused preview, engineering and results tests passed for available inputs. Full [workflow](.github/workflows/tests.yml) locally on Python 3.11 and Node 22 yielded 103 Python passes, 14 skips and 95 Node passes. Developed and lightly built exports and derived private fixtures were unavailable. No in-game construction, physical reuse, delivery or sustained operation verified.

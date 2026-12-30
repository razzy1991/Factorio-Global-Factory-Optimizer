# Output destinations verification

Baseline `2ede1717b46f5a686c22324d5f570d58e816041b` (merged #18). Step 2 of the [roadmap](GFOE_OVERHAUL_ROADMAP.md) only.

**Players can mark, move and clear where each product is delivered, and nothing is pulled toward (0,0) any more.** Moving the circuit mines 600 tiles now moves the whole factory 600 tiles. Its chain costs 80,179 item-tiles/min, down from 333,988. That beats the old result but **misses the 59,539 target**.

| Unmarked | Marked |
|---|---|
| ![Circuit factory beside its two ore patches](experimental/gui/screenshots/destination-unmarked.jpg) | ![The same factory moved toward a pin, with its delivery trip drawn](experimental/gui/screenshots/destination-marked.jpg) |

## What changed

- **Interface.** Each target has **Mark on map**, then **Move** and **Clear**. Pins can also be dragged. The plan shows each delivery trip on the map and in the results, or explains what was used instead.
- **Scoring.** A marked destination is a real leg at its delivery rate, and a possible site beside it is always considered. Every located leg is scored separately instead of the distance to an average point.
- **No destination.** A connected group starts from the cheapest cluster of its ores, at their rate-weighted center. Equal clusters prefer more known stock, then world order. The first district has no compactness term. With neither ore nor destination the plan warns that the position is arbitrary.
- **Second pass.** The existing replay with preliminary positions now also covers a consumer placed before its suppliers. It is kept only if no site is lost and located haul falls. It runs once, and is not the Step 3 search.

Production, district sizes, the four weights, protection and the map diagonal are unchanged. Contract details are in [API.md](experimental/gfoe/API.md).

## Moving mines and a fixed receiver

Circuits at 300/min on a 2,048-tile open map. The limit for the chain is 59,539. The final leg is scored separately. The receiver is at (100, 150).

| Mines moved | Receiver | Chain | Final leg | Total with leg | Same total if unmarked | Chain within limit |
|---|---|---:|---:|---:|---:|---|
| 0 | Unmarked | 80,179 | not counted | | | Fails |
| 600 east | Unmarked | 80,179 | not counted | | | Fails |
| 300 south | Unmarked | 92,329 | not counted | | | Fails |
| 0 | Marked | 106,935 | 49,469 | 156,404 | 173,542 | Fails |
| 600 east | Marked | 133,052 | 60,325 | 193,376 | 193,883 | Fails |

A marked chain is longer because it trades ore distance for delivery distance. There is no approved reference for a marked receiver.

**Why the target is missed.** The circuit district is placed first and takes the gap between the patches, so one smelter ends up on the far side of its ore. Fixing that needs sites to be reconsidered together (Step 3). Moving the mines south also changes the haul, because candidate rows are sampled from the map edge (Step 3a).

## The 12 approved comparisons

Item-tiles/min. The limit is 125% of the approved reference. Growth is the largest move at +50% demand, limit 8 tiles.

| Case | Before | After | Limit | Haul | Growth before | Growth after |
|---|---:|---:|---:|---|---:|---:|
| separate | 65,706 | 65,706 | 68,634 | Pass | **600.04** | 6.58 |
| competing | 65,706 | 65,706 | 68,634 | Pass | 6.58 | 6.58 |
| stock | 31,953 | 31,953 | 34,317 | Pass | **77.51** | **77.50** |
| forest | 32,853 | 32,853 | 34,317 | Pass | 6.50 | 6.50 |
| distributed | 375,652 | 376,507 | 382,507 | Pass | **77.51** | **77.51** |
| central | 306,006 | 306,006 | 382,508 | Pass | 3.04 | 3.04 |
| protected | 93,401 | 92,757 | 95,612 | Pass | **153.88** | **152.90** |
| circuits | 131,155 | 74,779 | 59,539 | **Fail** | 0.50 | **107.52** |
| mall | 52,342 | 33,093 | 32,406 | **Fail** | 0.00 | 0.00 |
| science | 105,002 | 84,621 | 82,504 | **Fail** | 0.71 | **99.01** |
| established | 122,775 | 69,194 | 69,310 | Fail → Pass | 5.52 | **15.89** |
| expansion | 192,080 | 105,089 | 101,720 | **Fail** | **57.70** | **70.26** |

- Haul passes rose from 7 to 8 of 12, and layouts passing every mark from 3 to 4. `distributed` rose 0.2%. The other changes are reductions.
- **Growth got worse, from 5 failures to 7.** `separate` is fixed. `circuits`, `science` and `established` are new. Their first district used to be pinned to (0,0) at any demand, which hid the movement. Now the group follows its ores and can settle on another side of them. Limiting movement from an earlier plan is Step 3c.
- No protected overlaps or collisions. All ore links are correct, both reuse cases still use 225/225 idle plates/min, and all nine fixed verdicts hold. `expansion` has room to copy 2 of 3 districts, down from 3. This is reported, not a pass mark.
- With their declared receiver also marked for the planner, `distributed` falls to 327,313 and `central` rises to 326,294. Both pass.

**Known failures kept visible.** Proximity still fails on `separate`, `competing`, `stock` and `forest`, `chambers` is still partial and `turned` still does not fit (all Step 3). Covered and water-ringed patches are still accepted (Step 4). Widening only the unseen bounds still moves `protected`, now by 152 to 204 tiles (283 before), while the other 11 cases and `chambers` stay fixed (Step 5). The probe with 910 ore beside nine million now picks the large patch, only because equal hauls prefer more stock. This does not replace the Step 4 ore-life check.

## Private Nauvis maps

Both tested locally with the approved science request, ore limits of 500 iron and 200 copper per minute. All plans were complete, with no overlaps. Haul covers mapped legs only, because the location of declared existing machines is unknown.

| Map | Mapped haul before | After, unmarked | Planning time before → after |
|---|---:|---:|---|
| Developed | 106,841 | 68,600 (−36%) | 0.78 → 0.81 s |
| Lightly built | 138,374 | 90,890 (−34%) | 0.29 → 0.31 s |

## Checks

- Python 128 passed, none skipped, including both private maps. Node 101 passed.
- In the browser against the real backend: mark, move, drag, Escape, keyboard placement, clear, removing a target while marking, a refused click on unscanned land, two products sharing one pin, the stale-plan notice, the fallback text and demo mode. Used a synthetic map and both private maps.
- `python -B -m experimental.gfoe.engineering.gates` prints the tables above.

**Limits.** Trips are straight lines between centers, not belt routes. A destination is a single tile, and it is not checked for a usable entrance. Marks are cleared when a map is imported and are saved only in the exported plan. A product made only by existing machines has no measurable trip until ports can be located (Step 6a). Nothing was checked in Factorio.

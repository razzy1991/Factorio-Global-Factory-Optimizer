# Factory engineering benchmarks

**20 synthetic cases · 12 complete previews · 1 partial · 7 unsupported objectives.** All 28 districts in the 12 complete cases avoid protected land and each other. All 22 new ore links in those cases name the nearest eligible matching patch at the chosen site. Those successes coexist with long hauls. A correct ore label does not tell us whether the district is in the right place. Against the [approved pass marks](#approved-pass-marks), the current planner passes on **3 of the 12** maps.

[Current scores](experimental/gfoe/engineering/current.jsonl) · [Pre-fix scores](experimental/gfoe/engineering/historical.jsonl) · [Spatial audit](GFOE_SPATIAL_AUDIT.md) · [Player evidence](FACTORIO_ENGINEERING_RESEARCH.md) · [Approved pass marks](#approved-pass-marks)

## Replay

Use Python 3.11 from the repository root. The suite, historical replay and scorer use the standard library. No captures, servers, saves or sibling optimizers are required.

```sh
python -B -m experimental.gfoe.engineering.run
python -B -m experimental.gfoe.engineering.run --historical
python -B -m experimental.gfoe.engineering.probe
python -B -m experimental.gfoe.engineering.gates
python -B -m unittest experimental.gfoe.test_engineering
```

- [Current planner](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/commit/8ed3e346218ac8194bd1377bd49fb315171fb0ea) is the #14 merge, `8ed3e346218ac8194bd1377bd49fb315171fb0ea`. The default [runner](experimental/gfoe/engineering/run.py) measures the working checkout. These files change no production behavior. The three additional `_reference` rows are manual alternatives.
- [Before #14](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/commit/5b3ff6a06e024beea9d0779b35213acdadb1f810) is `5b3ff6a06e024beea9d0779b35213acdadb1f810`. Historical replay needs Git and this local object. It runs a temporary archive of that revision's Python packages on the same 16 geometry inputs, then uses the same current scoring code. The four unsupported recipe checks use today's catalog in both runs. No historical assignment field existed. Its zero explicit matches mean **unavailable**, so inferred distances are reported without assignment credit.
- Standard output is one JSON object per line. Wall time goes to standard error. One local run took **0.744 s** current including references and **1.420 s** historical including archive and subprocess. These are suite times, not solver speed comparisons. All inputs are [deterministic](experimental/gfoe/engineering/cases.py).
- To score any matching [preview request and response](experimental/gfoe/API.md), save their JSON bodies locally and run the first command below. The second adds a prior preview and independently supplied endpoint files. Each endpoint file maps item names to world coordinates, e.g. `{"iron-ore":[-145,0],"iron-plate":[-108,10]}` for existing ports and `{"iron-plate":[0,0]}` for final sinks. Keep private inputs and outputs out of Git.

```sh
python -B -m experimental.gfoe.engineering.score request.json plan.json
python -B -m experimental.gfoe.engineering.score request.json plan.json --previous prior.json --ports ports.json --sinks sinks.json
```

[The scorer](experimental/gfoe/engineering/score.py) expects valid integrated 0.1 bodies, including the full placements, production and district links. It accepts partial and infeasible plan bodies. It does not reconstruct missing production, validate arbitrary blueprints or infer links from screenshots.

## What changed across the ore fix

All numbers below are **item-tiles per minute**, rounded to the nearest integer after subtraction. Old and current columns score the same requests at equal nominal output. The beside-ore column recomputes all scored links after moving only the new smelters. Excess is current minus beside-ore. A negative value means the extra ore trip bought enough shorter downstream movement to compensate. These numbers do not include fuel, delivery to an unspecified target or trips within districts.

| Case | Old total | Current total | Beside ore | Excess | Ore alone today | Correct ore | Room |
|---|---:|---:|---:|---:|---:|---:|---:|
| separate | 533,264 | 65,706 | 44,109 | +21,597 | 65,706 | 2/2 | 2/2 |
| competing | 349,508 | 65,706 | 44,109 | +21,597 | 65,706 | 2/2 | 2/2 |
| stock | 31,953 | 31,953 | 22,055 | +9,899 | 31,953 | 1/1 | 1/1 |
| forest | 121,951 | 121,951 | 22,055 | +99,896 | 121,951 | 1/1 | 1/1 |
| distributed | 375,652 | 375,652 | 353,271 | +22,381 | 63,932 | 2/2 | 2/2 |
| central | 306,006 | 306,006 | 353,271 | −47,264 | 211,502 | 2/2 | 2/2 |
| protected | 93,401 | 93,401 | 95,103 | −1,702 | 46,085 | 2/2 | 3/3 |
| circuits | 129,558 | 131,155 | 147,980 | −16,826 | 68,937 | 2/2 | 3/3 |
| mall | 85,816 | 52,342 | 107,619 | −55,278 | 26,452 | 2/2 | 3/3 |
| science | 187,466 | 105,002 | 210,781 | −105,780 | 53,101 | 2/2 | 3/3 |
| established | 120,820 | 122,775 | 122,401 | +374 | 59,244 | 2/2 | 3/3 |
| expansion | 189,584 | 192,080 | 190,749 | +1,331 | 93,858 | 2/2 | 3/3 |

**Four improvements, five ties and three increases.** Science fell 43.99%. Circuits, established and expansion rose about 1.2%, 1.6% and 1.3%. Avoid summing unlike workloads. The beside-ore reference is local to each plan's retained consumers. Compare old and current totals directly, particularly when downstream placements differ.

- **Patch choice.** Separate uses the two iron and two copper deposits from #14. Competing puts copper at zero and iron at ±350, where averaging the iron deposits targets copper. Both request 900/min of each plate. Stock adds just 40 units near the origin against a 9,000-unit remote patch. Forest isolates clearing. All other standard deposits are 30×30 tiles at ten units per tile.
- **Central versus distributed.** Two deposits at ±170 feed the same protected receiver at (0,0) with 900/min each. The open case lands near the mines. The central case supplies a 144×64 clear reuse window around the receiver and both banks use it. Central increases ore movement by 147,570 yet reduces total movement by 69,645 because of the plate leg and alignment. This tests two siting outcomes. The player supplies the preference, and only the scorer knows the receiver's role. Automatic strategy selection, throughput and train savings remain unsupported.
- **Protected and mixed builds.** Protected combines a reservation, protected zone, ghost, cliff, missing chunk, water and rail. The mall requests 20 inserters, 30 belts and five assembling machine 1s per minute. Science is 60 each of red and green. These test the supported solid products only. No warehouse policy, lab placement or live pickup is inferred.
- **Growth.** Established and expansion use the same fixed bank, bus, rail and future reservation. A 50% increase from 60 to 90 of each pack resizes **3/3** matched districts. Two centers move, at most **5.52 tiles**. None is added or removed. The historical growth counts are identical. The bank supplies 225/225 eligible idle plates/min in both plans (300 installed, 75 committed). The rate-weighted distance from its annotated output to new production goes from 114.49 to 115.97 tiles. The scorer alone knows the two port locations. This measures re-planning around fixed assets. The earlier proposal has not been built or locked. This pair is not typical. See [growth on every map](#growth-on-every-map).
- **Partial.** In `chambers`, 400 gears/min is production-feasible, yet only one of two districts fits in the chosen order. The placed bank has no full adjacent copy, no protected overlap and 18,242.81 mapped item-tiles/min. Its missing consumer makes total and excess unavailable. [The guided witness](GFOE_SPATIAL_AUDIT.md) recovers both sites. No partial layout qualifies for a cost comparison.

### Unsupported objectives

| Scenario | What ran | Missing evidence |
|---|---|---|
| unloading | 300 circuits/min beside protected rail, stop and unloading chests | Ore-bearing service, compatible unloading ports, queues and feed path |
| bus | Same target with a six-tile protected belt corridor | Lane directions, residual item rates and a working tap |
| rail | Same target beside an existing through line | Connected stations, direction, return path and sustained delivery |
| oil | Petroleum gas request rejected | Fluid network, multi-output recipes, water and cracking balance |
| power | Electricity request rejected | Generation, coverage, network membership and demand curve |
| foundry | Molten iron request rejected | Space Age melting, casting, calcite and fluid transport |
| freshness | Agricultural science request rejected | Spoilage, surface transfers and lab consumption |

The first three retain nested geometry diagnostics. Unloading and rail both score 129,675.90 on hypothetical solid links, bus 130,161.44. None violates protection. **All seven remain unsupported**, even where the ordinary placement status is complete. No station, bus or rail reuse is credited from proximity. Future results should report these separately until the missing behavior is directly tested.

## How to read the metrics

1. **Coverage first.** Require feasible requested output and every district placed. For each scored directed link sum rate × Euclidean center distance exactly once. Use actual mapped patch centroids and annotated existing ports. Include final sinks only where supplied, count excluded target links separately. If a required internal endpoint is missing, `mapped` remains a subtotal and `total` is null. Unplaced, infeasible or colliding plans have no comparison baseline.
2. **Simple beside-ore baseline.** Hold consumers, all other non-ore districts and protected areas fixed. Release new ore-fed rectangles. In ID order choose a real four-connected same-ore patch with minimum one-minute stock shortfall, then its nearest legal rectangle center over all such patches. For each legal row only the closest column on either side can win. Break ties by y, x and anchor. Re-reserve each winner. Ignore soft windows, trees and expansion buffers. Reprice the exact same links and also report `ore_excess`. No feasible completion means no baseline. This is an exact single-bank distance search inside a greedy multi-bank comparison. It is neither a lower bound on full haul nor a build recommendation.
3. **Assignment.** Check name, real anchor, centroid and nearest eligible distance at the chosen site, accepting ties. A real but suboptimal claimed patch is charged its actual haul. Invalid anchors make the link unscorable. Missing claims can use inferred nearest sources for a historical comparison, never for correctness credit. Unknown and insufficient stock are counted separately. One minute of inventory says nothing about mining speed or concurrent draws.
4. **Reuse.** Compare declared reused output by item to the smaller of demand and available idle capacity. Count placements wholly in clear reuse windows separately. Report distance to an annotated existing supplier where known. An existing-to-target link with no target location contributes only to capacity accounting. Physical reuse requires a real port and route check outside this preview.
5. **Protection and room.** Count affected district IDs once per list. Check against the normalized free mask before reserving sites, then check new district collisions as sites are consumed. A district has room if one equal, unrotated copy fits flush north, south, east or west after every placement. Count independently. Two apparent opportunities can compete for the same space. This optimistic test cannot promise simultaneous expansion, port access or independent verification of the shared mask code.
6. **Churn.** Match placed districts by ID and sorted module recipe keys. Count moved centers, changed rectangles, resizes, additions and removals. Renumbering or regrouping may register as replacement. Use maximum displacement alongside the count to distinguish small adjustments from wholesale moves.

## Three original alternatives on the same maps

Each image pairs the actual preview on the left with an **illustrative player-style proposal** on the right. These are hand-selected coordinates using identical size estimates, flow rates, patch assignments and map exclusions. The alternatives all pass the rectangle checks. They are illustrations, not the reference layouts used by the pass marks. The arrows illustrate dependencies, including crossings that still require routing. Scores use centers even when labels require bending arrows. No player submission, third-party book or verified construction is depicted.

### 1 · Clear the feed strip

![One iron bank moves from the southern forest edge to the north lip of the same ore patch.](experimental/gfoe/engineering/forest.png)

One 900/min iron flow dominates. Accepting tree clearance puts the bank 30.50 tiles from the patch center, with six tiles between rectangles for feed access. This leaves the mine uncovered and a side free for another bank. **121,951 → 27,454**. The bare-distance baseline goes closer still at 22,055. The proposal spends that difference on clearance. A fixed southern plate customer could change the answer.

### 2 · Bring the circuit cell to both metals

![Iron and copper converge on the origin in the preview. The alternative places the same three districts in the gap between the patches.](experimental/gfoe/engineering/circuits.png)

The initial assembly district has no positioned neighbors. Shifting it into the gap shortens both chains. Bring 300 iron and 450 copper plates/min inward. Make 900 cable/min inside the circuit district for the 300 circuits/min output. Both plans already mark cable for direct transfer. **131,155 → 48,831** comes from moving the group, with no credit for an unverified inserter. The east face is free for circuit output. A distant fixed consumer would add a third leg to this decision.

### 3 · Grow around the working bank

![Both proposals protect the rail, bus, bank and reservation. The alternative gathers new lines south of the bus.](experimental/gfoe/engineering/expansion.png)

The expanded request takes 675 iron and 225 copper plates/min. Keep the old 225 iron supply and add 450 iron south of its mine. Face science toward both plate feeds and keep the north reservation untouched. The existing output-to-science distance falls from 115.97 to 79.45 tiles. **192,080 → 127,031**. The southern concept still needs a real tap, crossings and lab destinations. It could require more player-approved relocation if the 60/min proposal were already built. A later search found 81,376, so this picture is not the best known layout for this map.

The [alternative coordinates](experimental/gfoe/engineering/run.py) are executable. To regenerate the figures at this checkpoint use `python -B -m experimental.gfoe.engineering.charts` with Pillow and Arial or DejaVu Sans. The optional [illustrator](experimental/gfoe/engineering/charts.py) assumes these three fixtures' labels, views and 30-tile square deposits.

## Approved pass marks

Harry approved these on 2026-12-29 after the [independent review](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/15#issuecomment-8203793063). [gates.py](experimental/gfoe/engineering/gates.py) checks them. They measure layouts and do not change the planner.

| Pass mark | How it is checked | Current planner |
|---|---|---|
| Every feasible request is fully placed | `placed` | 12 of 13. `chambers` is partial. |
| No protected overlap or new collision | `protected` | Passes everywhere |
| Declared idle output is used first | `idle` | Passes, 225/225 in both reuse cases. Physical reuse stays unverified. |
| Each new smelter claims the nearest suitable patch | `ore`. Skips patches fully built over. Prefers patches that last ten hours. | Passes on these maps, fails the examples below |
| A smelter with no known customer is within 10 tiles of the nearest legal beside-ore spot | `near_ore`. Not applied inside an area the player marked. | Fails on `separate`, `competing`, `stock` and `forest` |
| Linked places share connected land | `land`. Water and unseen tiles separate land. | Passes on these maps |
| Total haul is at most 125% of the best known layout | `haul`, on all 12 maps | Fails on `forest`, `circuits`, `mall`, `science`, `established` and `expansion` |
| At +50% demand, unbuilt districts move at most 8 tiles and none is lost | [Growth on every map](#growth-on-every-map) | Fails on 5 of 12 |
| Built districts move 0 tiles | Not testable yet. The preview cannot lock a district from an earlier plan. | Unsupported |
| Unseen padding and removable trees change nothing | The two audit pairs | Both fail |

**Reported, not gated.** Room to expand was 28/28 on every complete map, and the bad layouts below also have full room. Ore life warns below ten hours at the requested rate. All 12 maps warn, because these fixtures hold only 9,000 units per patch.

Ten tiles, 125% and ten hours are starting points to revisit with real builds. Ten hours is the least certain. They are constants at the top of `gates.py`.

Two details were settled while writing the checks. A short-lived patch fails `ore` only when a longer-lived one exists, otherwise it only warns. The `land` check was added so that a layout cut off by water fails.

### Why the 110% beside-ore gate was withdrawn

The first draft allowed 110% of a baseline that keeps the plan's own consumer. If the consumer is badly placed, so is the baseline. These fixed layouts have a known verdict and are run as tests.

| Layout | Of beside-ore | Old 110% gate | Of best known | New marks |
|---|---:|---|---:|---|
| Whole circuit factory in a far corner | 93% | Pass | 683% | Fails `haul` |
| Factory at the origin, mines 600 tiles east | 95% | Pass | 701% | Fails `haul` |
| Copper across a lake | 56% | Pass | 100% | Fails `land` |
| Beside a patch with one minute of ore | 110% | Pass | 33% | Fails `ore`, `near_ore` |
| Patch already covered by drills | 145% | Fail | 116% | Fails `ore`, `near_ore` |
| Circuits by the ore | 76% | Pass | 100% | Passes |
| Beside nine million ore | 337% | **Fail** | 100% | Passes |
| Cleared feed strip in a forest | 124% | **Fail** | 100% | Passes |
| Player-marked central bank, plate destination unknown | 479% | **Fail** | 100% | Passes |

The four good layouts are their own haul reference, so their 100% is true by definition. The other marks are real checks.

### Reference layouts

An offline search looked for the lowest total haul on each of the 12 maps. It kept the same estimated footprints and links, all exclusions, and six clear tiles between new districts and ore for the feed. It started from each patch, the origin and four random points, then moved one district at a time to its best legal tile until nothing improved. The search is not included. The coordinates in `gates.py` are, and anyone can check their scores. Replace one whenever a better layout is found. They are best known, not proven best, and leave labs and final delivery out where no location is given.

| Case | Current | Best known | Current as % of best |
|---|---:|---:|---:|
| separate | 65,706 | 54,907 | 120% |
| competing | 65,706 | 54,907 | 120% |
| stock | 31,953 | 27,454 | 116% |
| forest | 121,951 | 27,454 | 444% |
| distributed | 375,652 | 306,005 | 123% |
| central | 306,006 | 306,006 | 100% |
| protected | 93,401 | 76,490 | 122% |
| circuits | 131,155 | 47,631 | 275% |
| mall | 52,342 | 25,925 | 202% |
| science | 105,002 | 66,003 | 159% |
| established | 122,775 | 55,448 | 221% |
| expansion | 192,080 | 81,376 | 236% |

### Growth on every map

Each request was planned again with 50% more output and ore. Nothing was treated as built.

| Case | Largest move, tiles | At most 8 |
|---|---:|---|
| separate | 600.04 | Fails. The copper smelter switches patches. |
| protected | 153.88 | Fails |
| stock | 77.51 | Fails |
| distributed | 77.51 | Fails |
| expansion (90 to 135) | 57.70 | Fails |
| competing | 6.58 | Passes |
| forest | 6.50 | Passes |
| established (60 to 90) | 5.52 | Passes |
| central | 3.04 | Passes |
| science | 0.71 | Passes |
| circuits | 0.50 | Passes |
| mall | 0.00 | Passes |

No district was added or removed in any case.

## Comparing with real players later

Give several builders the same unseen maps, game version and expansion settings, technology, power and defense assumptions, fixed assets, technology-specific transport limits and growth request. Agree on time budget, allowed clearing and output sinks before collecting layouts. Freeze the first build before asking for growth. Keep raw saves and designs local with consent.

Record district bounds, assigned sources, ports, measured transfers and construction changes. For a matched comparison use the same district boundaries and typed link list for both layouts. Translate a player's rectangle positions into a copy of the preview JSON, update patch claims and provide the same endpoints to the scorer. If a design changes the recipe graph or internalizes a flow, compare delivered output and actual routes separately. Do not reward a coarser partition for hiding trips.

Verify collisions in game, then warm buffers and measure consumption, production, inventories, power satisfaction, train queues and stoppages over several full delivery cycles. Separate feasibility, route construction and sustained performance. Compare cost only at equal delivered output. Report paired per-map changes, median and range, missing cases and manual interventions. These synthetic references establish no advantage over experienced players.

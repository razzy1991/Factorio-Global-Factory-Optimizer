# Coordinating two smelting districts on Nauvis

**Use bounded enumeration at this scale.** Across 28 map and scenario combinations, four repair passes matched the reference output and secondary cost in 24. Iron-first greedy matched in 20. Repair reached reference output in 27 cases. Its one output miss under a tight budget cost 90 automation packs/min. At 32 candidates the reference typically took about two milliseconds on this machine.

## Experiment

The developed `user` replay is seed 2538765433 at tick 17738166. The lightly built `imported` replay is seed 2079941852 at tick 72001. After existing and proposed exclusions, the corrected screen leaves 165,552 and 215,013 free tiles respectively. The [checkpoint](GFOE_CHECKPOINT.md) describes the older conservative mask. The new screen leaves trees and rocks free, records preparation and blocks cliffs by default.

All strategies share [rate, cost and feasibility rules](GFOE_MATHEMATICAL_MODEL.md). Rank each material's layouts independently at the upper rate of a band. Greedy fixes the best iron choice and checks every copper choice. Repair begins with that row, then holds copper fixed while reconsidering iron. It alternates through four ranks on each side, skipping repeats and stopping early if both first choices fit at full band output. Enumeration evaluates the entire Cartesian product in each visited band. The bounded reference uses the same grid, candidate limit and lane order.

Default assumptions are 720 automation packs/min, 120 minutes, 1,800 ore/min per selected patch, 400 coal/min, 10,000 construction units, balanced preferences and 32 candidates per branch. Each combination uses one warm-up and five measured calls per method with equality checks. Preparation includes loading and caching the terrain candidate pool. Solver timing includes request-specific shortlisting, scoring, clearance reporting and audit. It excludes file output and prior creation. CPython 3.11.1 on Windows took 136 ms and 384 ms respectively for one preparation per map. Timings vary by host.

## Developed map results

Output is modeled packs/min. C and T are reference construction units and estimated item-tiles/min. J is the normalized secondary cost. Only compare J for equal output under the same preferences.

| Case | Greedy | Repair | Reference | C | T | J | Spare slots |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 720 | 720 | 720 | 1,641 | 788,400 | 7.405 | 1 |
| Increase to 1,080 | 0 | 1,080 | 1,080 | 2,850 | 1,303,200 | 12.523 | 1 |
| Competing sites at 900 | 0 | 900 | 900 | 1,663 | 985,500 | 8.098 | 1 |
| 900 over 60,000 minutes | 651 | 651 | 651 | 1,634 | 830,605 | 7.520 | 1 |
| 900 with B = 1,620 | 0 | 450 | 540 | 1,619 | 591,300 | 6.713 | 1 |
| Growth | 720 | 720 | 720 | 1,697 | 824,040 | 7.507 | 2 |
| Frugal | 450 | 720 | 720 | 1,641 | 788,400 | 4.716 | 0 |
| Expand 360 to 900 | 900 | 900 | 900 | 560 | 983,700 | 4.750 | 2 |
| Expand only in reserved land | 900 | 900 | 900 | 618 | 1,035,900 | 5.256 | 1 |

At 900, greedy's first iron row conflicted with every copper candidate in both bands. Its zero means the search returned no productive pair. Even its own 720 result was available in principle. Independent rankings change with utilization, and greedy carries no incumbent across requests. At 900 the reference paired iron at (8, 56) with copper at (−48, 72). Repair retained an extra spare and paid 1.85% more in J. At 1,080 repair matched enumeration and split iron between patches 106 and 103 at 1,800 and 360 ore/min. The new footprints crossed 12 possible tree cells and one rock box with no penalty.

At 720, growth preferences made repair worth 7.82% in secondary cost against greedy at equal output. The second spare added 56 build units over the balanced reference. In the frugal case repair missed the reference by 0.49%. Under the budget limit, a separate integer rate sweep verified the 540 ceiling for the same lists. Retaining only promising individual ranks can exclude the cheapest feasible pair.

Both expansion cases freeze the same per-map 360-pack growth reference as hypothetically installed. Both reuse one iron and one copper module plus the existing assemblers. With open land, the developed factory adds a separate iron row and keeps both spares. A 1 × 1 search area prevents new rows, so the owner activates its iron spare. Costs include only new work. There is no elapsed production between these two snapshots of the plan.

## Lightly built map and sensitivity

All three methods matched on every imported case. Baseline output was 720 at C = 1,831 and T = 1,238,400. A single iron source capped the 1,080 request at 900. The long stock horizon reduced output to 339 and the restricted budget allowed 450. Both incremental variants reached 900 for 643 new units while reusing two modules. The 60,000-minute horizon stresses finite stocks. It is an assumed duration, with no forecast of future mining or consumption.

The developed map's 900 target shows how much the shortlist matters. Times below are medians in milliseconds.

| N | Greedy output | Repair output | Reference output | Reference J | Greedy ms | Repair ms | Reference ms |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 4 | 0 | 900 | 900 | 8.247 | 1.01 | 0.96 | 0.95 |
| 8 | 0 | 900 | 900 | 8.247 | 1.11 | 1.04 | 1.02 |
| 16 | 0 | 900 | 900 | 8.098 | 1.27 | 1.17 | 1.21 |
| 32 | 0 | 900 | 900 | 8.098 | 1.93 | 1.40 | 1.81 |
| 64 | 900 | 900 | 900 | 7.914 | 1.63 | 1.93 | 3.88 |
| 128 | 900 | 900 | 900 | 7.914 | 2.35 | 2.97 | 11.59 |

At 64, greedy could keep its first choice and find room for copper. Widening the lists erased the advantage here. On the imported map all six sizes gave J = 10.267. These are correlated variations of two fixed captures. The match counts describe this experiment only.

All 84 strategy results passed the independent accounting and footprint checks with zero detected model violations. Rejected trial pairs and demand shortfalls are recorded separately. The [machine-readable results](experimental/gfoe/results.json) include placements, assumptions, input identities, reuse, normalized costs, gaps and time samples. Output gaps take priority. Unequal-rate cost gaps are null.

The experiment supports coordination when districts compete for scarce land. The assumed source and port limits dominate when land is easy to share. There is little evidence for adding an external solver at this size. The rail plans have two and three disconnected components. Distances, capacities and construction units are estimates. No game production, physical connections or sustained delivery were measured.

## Reproduce

Run from the repository root with Python 3.11 and the standard library. Output files must be new. Omit `--out` for JSON on stdout.

```powershell
python -B -m unittest experimental.gfoe.test_gfoe
python -B -m experimental.gfoe plan --map user --method exact --spm 900 --sites 64
python -B -m experimental.gfoe plan --map imported --spm 1080 --method repair
python -B -m experimental.gfoe plan --method exact --preference growth --spm 360 --out phase1.json
python -B -m experimental.gfoe plan --method exact --prior phase1.json --spm 900 --out phase2.json
python -B -m experimental.gfoe benchmark --out repeat.json
```

Use `plan --help` for overrides. The CLI defaults to repair. Select `--method exact` for a reference comparison. The supplied fixtures include both terrain sidecars. Regeneration requires the local captures and the extractor command in the [checkpoint](GFOE_CHECKPOINT.md).

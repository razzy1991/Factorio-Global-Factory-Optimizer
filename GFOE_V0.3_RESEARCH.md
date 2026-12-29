# GFOE v0.3 research · Pass 1

**Keep the two-district enumeration and add a bounded check for actual unload-to-inlet connections.** Feed failures back to placement and allocation. One local GFOE process should own the plan and call the pinned JavaScript engines privately. Defer a runtime migration and a general solver until either solves a measured problem.

[Unified architecture](GFOE_UNIFIED_ARCHITECTURE.md) · [Proposed prototype and gates](GFOE_V0.3_IMPLEMENTATION_PLAN.md) · [Probe](experimental/gfoe/probe_v03.py) · [Aggregate results](experimental/gfoe/probe_v03_results.json)

## What already works

Reviewed GFOE at `78431af` and the local FRO tree at `a0bb3fb` with its local releases and fixtures. Repository revisions alone do not identify the private inputs. [Extraction](experimental/gfoe/extract.py) checks the replay sources and [the headless adapter](experimental/gfoe/physical.cjs) pins both release files by hash.

| Evidence | Decision |
|---|---|
| [v0.1 report](GFOE_RESEARCH_REPORT.md) and [28 cases](experimental/gfoe/results.json) | Iron-first greedy matched bounded rate and cost 20 times, repair 24. At 32 candidates, developed 900 SPM enumeration took a median 1.81 ms. Widening to 64 improved cost from 8.098 to 7.914 at equal output. Retain enumeration as a shortlist reference. |
| [v0.2 eight cases](GFOE_V0.2_REPORT.md) | Both captures fitted three modules at 720 and 900 modeled automation packs/min (SPM). Full validation took roughly 1.2–1.6 s in the four default runs. A station envelope rejected four restricted pairs before the fifth fit. A one-try budget preserved copper alone. Reuse ranked trials, caching and partial export. |
| FRO `MASTER.md`, `src/station152.js`, `worker152.js`, `through152.js` and traversal records | v0.15.2 has measured station layouts, four wagon ports, directed paired approaches, bypasses, signals and individual cleared-surface journeys. A through journey can depend on the other mine's turn. Preserve whole circuit dependencies. Neither overlay is one network. |
| Smelter `HANDOFF.md`, `districts.js`, `export.js` and `smelter-blueprint-catalog.json` | Eight designs cover 48-stone and paired 96-furnace steel variants. GFOE validates index 0 only, 11 × 55, 348 entities. Keep rotated ore and plate faces, spare locks and wire checks. Coal faces are inferred. Station Examples supplies loading/unloading equipment, not a general belt distribution catalog. |
| FRO `bridge/Export-Factory.ps1`, `map-exporter_0.5.0.zip` Lua and `bridge/README.txt` | Bridge v0.15.1 uses an isolated copy and RCON `/export_rail_map … spawn existing` for generated Nauvis chunks, radius or all. Format 2 includes bounds, generated chunks, water runs, coarse trees, resources, entity boxes/directions, ghosts, rail attachments and trains. No complete recipe, inventory or rate ledger. Atlas imagery is optional. Import files offline. Keep preflight, confirmed ghost placement and reload checks separate. |

The developed `user` capture has 18,342 structures, 698 rails and 215 ghosts. `imported` has 45 structures and no rails or ghosts. Different terrain, deposits, references and station sites confound comparisons. Existing equipment receives no assumed spare capacity. Default selected ore circuits clear only on `user`. Its uranium route still hits cliffs. The two imported ore services hit seven and one rail pieces respectively. The earlier opt-in result grants no current removal permission.

## New measurement · can a placement mask route belts?

The probe regenerates the 900 SPM reviews with default protection. For each selected unloading port, the railway audit checks the first outward tile. The [placement mask](experimental/gfoe/extract.py) pads proposal sites and entities. Across the two default reviews **16/16 first tiles passed the audit, yet the mask rejected both initial tiles at every port**. Omitting only the corresponding unloading site and group in a diagnostic copy released 32/32. This isolates the source of the exclusion. It does not authorize removing a station or opening either tile.

To separate that issue from corridor availability, start at the third outward tile. Search four-neighbor walks independently to each active ore access tile inside the existing 512 × 512 mask. Keep all bank rectangles, gaps, spares and other bank access tiles closed. The table gives the fewest grid steps across four wagons per inlet. A dash means no walk under this screen.

| 900 SPM placement | Iron 1 | Iron 2 | Copper | Selected rail sites |
|---|---:|---:|---:|---|
| user default | 78 | — | — | Clear |
| imported default | — | — | 100 | Blocked |
| user restricted, same capture | 62 | 65 | 597 | Clear |

The restricted window `[0,50,90,138)` from v0.2 changes bank selection. All three inlets become reachable individually, at a potentially high copper cost. The mask may exclude legal space. Walks skip the station seam, ignore turn and lane behavior and may overlap. They establish neither simultaneous paths nor physical capacity. **Use separate placement and transport checks, preserve all real collisions and price the routed length.** Requiring a clear full overlay would also hide useful local work.

## Controlled comparison · what feedback is useful?

Five synthetic cases vary one factor from open, except the far lock added to narrow. Iron sites near/far cost 2/5 and support 1,800 ore/min. Copper direct belt/hybrid cost 2/6 and support 900/min unless changed. These are invented total incremental costs and bounds. Target `min(900, iron/2, copper)` first, then lowest cost. Locks remove choices before ranking. A narrow crossing makes near plus direct incompatible.

A commits the cheapest independent pair. B checks up to two cost-ranked combinations and retains the better rate. The feedback variant skips another use of a copper mode when its shared cap already limits the incumbent. A clash excludes only the specific pair. C checks every unlocked joint combination (two or four), an exact reference for this toy set. All see the same candidates. Physical conflicts and residual caps are disclosed at evaluation.

| Case | A SPM | B plain retry | B with feedback | C SPM | C choice and cost |
|---|---:|---:|---:|---:|---|
| Open | 900 | 900 | 900 | 900 | Near direct 4 |
| Narrow crossing | 0 | 900 | 900 | 900 | Far direct 7 |
| Narrow plus reserved far site | 0 | 900 | 900 | 900 | Near hybrid 8 |
| Direct capped at 600 | 600 | 600 | 900 | 900 | Near hybrid 8 |
| Reusable trunk reduces hybrid cost to 1 | 900 | 900 | 900 | 900 | Near hybrid 3 |

In the capped case changing the iron site consumed the second plain attempt without increasing output. Propagating the copper bound saved that attempt for hybrid. Feedback matched C on rate and cost in five constructed cases with 8 evaluations versus 18. This tests the value of a specific failure reason. It gives no expected success rate or runtime advantage on real maps. A is adequate for uncoupled choices. C remains attractive for cheap small choices. Use B for expensive physical checks and keep the best partial result.

## Choosing a flow model

| Method | Quality, cost and scaling | Fit, physical limits and incremental work |
|---|---|---|
| Directed ports, sorted offers, small matching | Cheap exact allocation for independent linear offers to one pooled demand. Enumerate distinct wagon assignments for a few inlets. Greedy alone can strand another inlet. | Reuse [offers and limits](experimental/gfoe/model.py). Recheck changed ports and shared owners. Every match still needs a route. |
| [Max flow and cuts](https://developers.google.com/optimization/flow/maxflow) and [min-cost flow](https://developers.google.com/optimization/flow/mincostflow) | On a fixed single-material graph, find a capacity bound or cheapest linear allocation at a fixed rate. More setup than sorting. | Useful when many feeds split or merge. Solve affected connected resource groups. Divisible flow omits fixed builds, turn geometry and indivisible lanes. |
| [Multi-commodity LP](https://docs.gurobi.com/projects/examples/en/current/examples/python/netflow.html) | Separate conservation per item with shared capacity. Variables grow with items × eligible arcs. Continuous solutions can split unrealistically. | Consider for contested trunks after measuring contention. Requires common resource units and a solver. Keep locked loads fixed and recheck rounded routes. |
| [Facility selection and mixed integers](https://docs.gurobi.com/projects/examples/en/current/examples/python/facility.html) | Binary openings, routes and exclusion pairs can optimize fixed plus variable costs within a candidate set. Search can grow combinatorially. | Later small reference if enumeration becomes expensive. Freeze approved sites, supply discrete validated routes, record bound and gap. Avoid one variable per item per tile. |
| Local grid search, later [hierarchical routing](https://webdocs.cs.ualberta.ca/~jonathan/PREVIOUS/Grad/Papers/jogd.pdf) or [incremental replanning](https://publications.ri.cmu.edu/d-lite) | Unit walks diagnose connectivity. Direction-aware A* supports local constraints. Regional entrances reduce search but can miss better corridors. | Begin with bounded tile search and dependency invalidation. Reuse FRO's precise rail engine. Add graph maintenance only if repeated searches dominate. |

These sources describe methods. The selection and expected tradeoffs are engineering judgments. No external solver or routing library was benchmarked. A joint tile, train and recipe optimization would need evidence about lane behavior and service times that the captures lack.

## Reproduction and review

Run `python -B -m experimental.gfoe.probe_v03` from this repository with the v0.2 private inputs and pinned sibling releases. The stored run took 6,989.6 ms total on Windows, Python 3.11.1 and Node 22.24.0, including repeated input validation and three integrations. Compare fields other than `elapsed_ms`. Use `--synthetic-only` with Python alone. Controlled arrays contain SPM, cost, choice and evaluations. Replay matrices list each active inlet against wagon numbers 1–4. Null means unreachable under the mask or no productive choice. No private paths or raw map extracts are needed in the results.

Review the surface-belt boundary, evidence required before exporting connectors and acceptable search budget in the [plan](GFOE_V0.3_IMPLEMENTATION_PLAN.md). Sustained delivery, real mode costs and the benefit of broader consolidation remain open. No save test or deployment was performed.

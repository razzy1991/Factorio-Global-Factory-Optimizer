# Proposed v0.3 implementation · unload to smelter

**Approved for Pass 2.** See the [implementation report](GFOE_V0.3_REPORT.md) for results and limitations. Which fitted banks can be connected to the selected unloading stations by separate surface belts, and what remains blocked? Deliver one offline GFOE review containing inspectable routes, costs, conflicts and any safe partial smelter export.

[Research](GFOE_V0.3_RESEARCH.md) · [Shared contracts](GFOE_UNIFIED_ARCHITECTURE.md)

## Exact boundary

- Existing `user` and `imported` Nauvis fixtures, base automation science at 720 and 900 modeled SPM, catalog 0, two iron modules and one copper module. Keep existing prior and protection semantics. No arbitrary save import.
- Fixed v0.15.2 forward 1–4 proposals. For each active ore inlet choose a distinct matching wagon output. One continuous, dedicated ordinary surface belt per inlet. No splitting, merging, side loading, crossing, underground routing or shared tiles. Both lanes must have an unobstructed through connection at each seam.
- The prototype models the final leg of a hybrid chain. A local belt can be studied when its upstream circuit is blocked. Label it conditional and exclude that service from complete-chain credit. Direct mine belts and new rail alternatives remain outside this slice.
- Keep the current CLI and v0.2 fields. Add a versioned transfer review and a small local route overlay, for example an SVG drawn from the reviewed tiles with owner, direction, station, inlet and conflict labels. Preserve the existing smelter-only Construction v1 and blueprint subset. Connector paths are review data only.

## Reuse and new work

| Reuse unchanged where possible | Small addition inside GFOE |
|---|---|
| `extract.py`, `model.World`, `integrate.load_inputs` | Index source blockers and ownership separately for local transport queries. Leave the conservative placement screen intact. |
| `physical.cjs`, `service_review`, `access_tile`, fitted modules and export checks | Normalize station centers and catalog faces into typed endpoints. Verify the real belt entity, orientation, wagon, service, item and dataset. |
| `model.limits`, `allocate`, `solve.search` and `Feedback` | Send consistent fitted pairs into a bounded transfer check. Retain separate modeled, locally connected and partial incumbents. |
| Existing accounting and partial export | Add an independent route and quantity checker, rejection log, resource counters and overlay. Keep station, coal, plate and spare access protected. |

### Minimal calls

1. `endpoints(review, banks) → ports, dependencies`. Include IDs, item, direction, access cell, active demand, nominal limit, owner and parent service. Use existing installed-first filling. At 720 the iron loads are 900 and 540, copper 720. At 900 all three are 900 items/min. Leave idle and spare inlets unassigned.
2. `route(pair, assignment, occupancy, limits) → paths | conflict`. An ordered path includes the first and last new cells and each belt direction. Record source and sink, touched regions, owner grants, preparation, search counts and status. Return scoped reasons such as occupied approach, conflicting path, blocked service, capacity bound or budget exhausted.
3. `check_transfer(snapshot, trial) → validated segments, violations, quantities`. Independently replay adjacency, entry and exit direction, turns, neighboring feeds, exclusive cells, reservations, policy and rate accounting. A stale revision or missing physical evidence prevents promotion.
4. `review(incumbents) → local JSON, overlay, existing partial export`. Separate requested rate, v0.2 model, local conditional ceiling by ore, missing amounts, selected circuit and entire overlay status, unknown train capacity and null verified delivery and sustained SPM. Show attempted alternatives and termination. Keep approval and deployment false.

### Search and costing

- Validate the existing rail overlay once. Keep 32 sites per branch and at most 64 ranked physical pair attempts. Restrict the grid to the existing 512 × 512 window. Use deterministic tie breaks by existing rank, owner, wagon and tile.
- For each selected port check a straight outward approach through its own margin against original collision shapes, neighboring equipment, other reservations and protected terrain. Grant only the required verified cells. Never remove an owner's entire overlay. If geometry is insufficient, return an unresolved approach. A catalog inlet needs the matching inward last step. Block incidental connections to other belts.
- Enumerate up to `4 × 3 × 4 = 48` injective assignments per fitted pair at these targets. Rank by approach distance, then try constrained inlets first. Use four-neighbor A* with heading, unit new-tile cost and Manhattan lower bound. Reserve successful paths within the trial. Release on rejection. Try another assignment or order, then a different bank pair. This heuristic can miss simultaneous routes.
- Proposed initial limits are 64 assignment/order trials and 250,000 expanded search states **total per review**, in addition to the pair cap. Count retries and cache hits separately. Permit smaller test limits. Record elapsed time by phase. These are tunable work limits, with no promised latency. Report exhaustion separately from a proven conflict.
- Return a blocked combination only to its owners. Reuse a proven capacity bound across assignments sharing that resource. Never infer one from a failed walk. For a partial result report connected nominal demand by item and missing flow. Use `min(floor(iron/2), copper, modeled SPM)` only as a conditional local bound with other inputs assumed. Preserve the best independently checked subset on exhaustion.
- For equal evidence and scope maximize supported modeled rate first. Replace the estimated hub-to-inlet term in [v0.2 costs](GFOE_MATHEMATICAL_MODEL.md) with new belt counts for construction and actual route lengths times assigned flow for haul. Retain the downstream estimate and unchanged upstream assumptions. Count only incremental builds, reapply the hard budget, and display old and revised estimates separately. Do not rank missing legs as free. A shortlist pruned on estimates cannot establish global optimality.

## Acceptance matrix

| Scenario | Required evidence |
|---|---|
| Controlled clear and obstructed grids | Exact known straight and bent paths, rotated and negative-coordinate faces, two distinct iron feeds, and a three-connection success. Reject reversed seams, side joins, shared cells, intrusions, missing endpoints and overcapacity. Independently corrupt a returned tile and require rejection. |
| Reservation and terrain controls | Own approach permitted only after shape checks. Foreign lock, spare, ghost, water, unknown and default cliff each block. Explicit cliff opt-in changes only eligible cliff checks. Tree and rock preparation costs zero. |
| Developed 720 and 900 | Reproduce original model and selected clear circuits, retain the uranium warning. Resolve every active inlet to a checked path or explicit reason. Demonstrate at least one independently checked real connector on a developed case including the restricted variant. Otherwise report a blocked milestone and diagnose the first obstruction. |
| Developed restricted 900 and tiny budgets | Replay `[0,50,90,138)`. Compare default and alternate banks against the [walk diagnostic](experimental/gfoe/probe_v03_results.json). Preserve copper-only review with one physical attempt. Exhausting a route budget must preserve valid work and emit no unverified connector. |
| Lightly built 720 and 900 | Keep both ore services blocked under default cliffs, report local paths independently and never bridge components. No claim about the effect of infrastructure from comparing the two seeds. |
| Controlled coordination and incremental edit | Reproduce the narrow, reserved and capped choices in the [synthetic probe](experimental/gfoe/probe_v03.py) as reference cases for feedback. Use an analogous capped port in the prototype. Verify a changed bank invalidates its own routes, a disjoint route can be reused and an approved spare remains locked. |
| Regression and reproducibility | Run `python -B -m unittest experimental.gfoe.test_integration experimental.gfoe.test_gfoe` plus focused transfer tests. Repeat the matrix with identical decisions apart from timings. Record IDs, assumptions, validated paths, violations, units, shortfalls, attempts, cache hits, expansions, runtime and stop reasons. Keep detail private. |

Success means a useful checked local transfer or an honest partial diagnosis under the gates above. The 597-step copper walk is a warning about cost, never an expected belt path. No acceptance criterion requires delivery at 900 SPM.

## Dependencies, risks and review decisions

The current pin set needs Python 3.11, Node 22, local replay sidecars and the original neighboring releases. A hash change requires explicit revalidation. Coarse margins may hide real exits. Inspect a failed endpoint against its entities before adding more search. Sequential routing may strand the third path. Compare one reversed order under the same budget before considering a richer solver.

Harry's review should confirm the surface-only scope, review-only connectors and initial work limits. If surface routes are too restrictive, the next targeted comparison would add one validated underground pair to a blocked corridor while holding the map and banks fixed. Any sustained-transfer test needs separate approval and an isolated test surface with measured input, output, inventory change and simultaneous service over a defined tick interval.

Exclude runtime consolidation, standalone packaging, FRO or smelter edits, new catalogs, mine feeds, coal and plate distribution, power, assembly placement, dispatch, fluids, robots, interplanetary planning, advanced utilities, Bridge execution and save changes. Stop after review of this proposal.

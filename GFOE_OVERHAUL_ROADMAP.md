# GFOE overhaul roadmap

## Active roadmap · prototype first

Harry approved this three-milestone sequence after #20, later added 2.1, and then split the production engine (3A) from the interface that uses it (3B). Land a usable planning workflow first. Let gameplay problems determine which [V2 architecture](GFOE_ARCHITECTURE_V2.md) ideas, advanced optimization and larger benchmarks to revisit. Each milestone needs its own implementation approval and review.

1. **Practical Factory Planner v0.1** (merged #21). Edit, rotate and lock districts, choose ore on the map, recover simple placement conflicts and reopen decisions safely. Use existing catalog dimensions for exact matches. [Instructions and checks](experimental/gui/README.md).
2. **Entity-Based Factory Preview** (merged #22). Show the existing catalog banks and schematic rows. [Export one checked plate bank](experimental/gui/README.md#try-one-plate-bank-in-factorio) for Harry’s first test. Test its actual construction in Factorio **before expanding the module catalog**. Harry confirmed this test was completed. No measurements were recorded, and newer layouts are not covered by it. Check placement, orientation, access and interfaces against the preview. Record failures and resolve them before adding more layouts.
   - **2.1 Application Usability & Planning Workflow** (merged #23). One launcher, app identity and connection status, stricter saved plans, redo. No planner changes. [Instructions](experimental/gui/README.md#run).
3. **Production-driven planning.** Targets decide the districts. Each step needs separate approval.
   - **3A Production-Driven Planning Engine** (merged #24). Net targets to upstream production, repeated districts, catalog layouts, sites and explicit gaps, behind a new endpoint. Backend, fixtures and documentation only. [Design and limits](GFOE_PRODUCTION_ENGINE.md).
   - **3B.1 Production-driven graphical workspace** (merged #27). [Plan from goals](experimental/gui/README.md), inspect capacity and gaps, edit sites and restore decisions. The twelve gallery layouts are schematic references only.
   - **3B.2 Spatial production layout catalog integration** (merged #29). Match recipe, selected machine and available inputs. Check ingredient-limited rates and machine ratios before counting capacity. Calculate module repetitions, partial use and surplus installed capacity. Reserve the entire repeated footprint, access and growth space **before** placement. Rotate entities, input/output ports and repeat offsets together. Preserve compatible checked banks. For incompatible layouts, explain the mismatch and fall back to the existing estimate and schematic rows. Test both orientations, supply constraints, locks and protected-land rejection. Keep preview-only recipes outside production and export.
   - **Belt Routing v0.1 · Throughput-aware point-to-point routing** (merged #36). Route allocated flows between exposed ports with bounded surface search.
   - **Belt Routing v0.2a · Module pass-through, route ordering, underground crossings** (merged #37). Join repeated modules with bridge belts, try several link orders and tunnel under belts.
   - **Belt Routing v0.2b · Splitters, merging and belt tiers** (merged #38). Merge several sources into one chain and use one logistics tier, fast by default, for routes, module belts and bridges. `policy.belt` stays basic. [Rules, limits and results](experimental/gui/README.md#belt-routing-v02b).
   - **3C.1 Manual district management and production reconciliation** (merged #39). The engine accepts an operation and the prior client-held state. It reconciles capacity, ingredients, upstream requirements and target gaps with held decisions.
   - **3C.2 Interactive Factory Expansion** ([draft #40](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/40), Harry's review). [Add, duplicate and remove districts in the workspace](experimental/gui/README.md#interactive-factory-expansion-3c2). Review placement gaps, deficits and surplus, then regenerate affected routes using the existing belt workflow.
4. **Validated Construction Exports and in-game testing.** Validate each proposed construction group and its dependencies, require player approval and test imports and operation in Factorio. Keep geometry, connectivity and observed sustained delivery separate.

### Blueprint Library

**Blueprint Catalog Importer v0.1** ([draft #44](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/44), in review) adds [private import, identity, geometry, browsing and original export](experimental/gfoe/BLUEPRINTS.md). It leaves production layouts and construction decisions unchanged. Blueprint Intelligence requires separate approval.

### Future belt milestones · each requires separate approval

- **Second feed points along a module chain** — deferred from v0.2b.
- **Distribution networks** — split one output between destinations and allocate loads across districts and parallel chains.
- **Shared logistics corridors** — reserve lanes and account for shared capacity.
- **Routing-aware placement** — compare access and congestion while protecting manual positions and locks.
- **Validated blueprint export** — verify complete entity groups, seek player approval and test import and operation separately.

### Deferred

- **Mining Patch Planner research** — deferred by Harry. No agent should start it without a new approval.

## Historical V2 schedule · reference only

The original sequence below is superseded. Free clearing, output destinations and Step 3a shipped in #18–20. Later steps, approval requests and performance gates below are historical proposals.

Design base `b300358e7d99626e77928fa9ebd9d79774e2ec6d`. Replaces [the earlier roadmap](GFOE_ROADMAP.md). Only the design milestone is active. Each row below is a reviewable player outcome, subject to separate approval. Start each from then-current main and record its actual baseline. Follow [TASKS.md](TASKS.md) with one owner and one draft PR at a time.

## 1. Free trees and rocks in the graphical preview

**Approval requested for Codex · small · depends on merged design only.** Import the synthetic forest, request 900 iron plates/min and select the bank. The player should see the bank in the grove close to the ore. The inspector should explain the work needed even when clearing has no cost.

### What to change

- In [preview_map.py](experimental/gfoe/preview_map.py) keep the free mask and normalized terrain. Give [spatial.py](experimental/gfoe/spatial.py) only consented cliffs for the construction penalty. Keep unapproved cliffs blocked. Trees and rocks affect neither ranking, tie-breaking nor legality. Retain the four weights, sampling, diagonal, patch logic and placement order for this step.
- In [the GUI](experimental/gui/src/app.mjs) use the imported normalized terrain and selected placed rectangle. Add a **Clearing** line to [district detail](experimental/gui/src/inspector.mjs), for example “60 tree cells · 0 rock boxes · 0 cliff boxes. Trees and rocks cost zero.” Count each intersecting terrain entry once per footprint, using positive-area half-open intersection, including growth allowance. Disclose that tree cells may contain several trees. Show cliffs separately and identify consent when applicable. Do not count a touching edge, unplaced estimate or previous map. No whole-map rescan per animation frame.
- Keep 0.1 request, response, validation, export shape and demo labeling intact. Update the scoring description in [API.md](experimental/gfoe/API.md) when the behavior changes. No sink controls, new solver, rock-removal simulation or cliff toggle in this PR.

### Demonstration and acceptance

Generate a local synthetic import from [grove](experimental/gfoe/engineering/cases.py) with `spacing=4`, then repeat without trees. Use steel furnaces, assembling machine 2, zero headroom and idle capacity, and raw ceilings of 900/min per ore. Keep the same viewport. Show before/after map and selected details in the PR. Exercise keyboard selection as well as clicking.

| Check | Baseline | Target for this PR |
|---|---|---|
| `forest` haul, item-tiles/min | 121,950.83 | Same as bare grove, about **32,853.08**, down 73.1%. Other 11 complete cases unchanged. |
| Distance to ore center | 135.501 tiles | 36.503 tiles. Match bare placement, 39×19 at (−20,27) on this base. |
| Tree and padding pairs in `stable()` | 0/2 | **2/2**. Add a rock-only pair, a mixed pair and boundary-touch coverage. |
| Inspector | No separate preparation count | Forest 60 tree cells, bare 0, both 0 rock and cliff boxes. Check a rock intersection, an edge touch and map replacement. |
| Consent and safety | Cliffs blocked by default | Test blocked, opted-in penalty and overlap with free scenery. Preserve zero collisions, correct labels, reuse and all nine example verdicts. |
| Growth | Forest moves 6.5 tiles at +50% | Still ≤8. Report all existing growth checks and outstanding failures. |

**Basis for the target.** The [throwaway sensitivity check](GFOE_ARCHITECTURE_V2.md#scoring-and-calibration) isolated free clearing with the diagonal retained. The forest ratio falls from 444% to about 120% of the approved reference. The nearest legal distance is still about 24.505 tiles, so 36.503 misses the +10 rule by about two tiles. Expect the old combined count to stay at 3/12. The measurable wins here are haul and invariance. Keep the outstanding proximity failure visible until step 3.

**Known padding failure until step 5.** Step 1 covers only the audit pairs in `stable()`. Claude’s simulation at `6291afa` passed both, yet widening only the bounds of `protected` from 1024 to 2048, 4096 or 7936 moved a district by up to 283 tiles with identical chunks and objects. This also happens before free clearing. Fixing the diagonal at 200 stabilized the 4096 probe. The other 11 complete cases and `chambers` stayed fixed. Replay these probes and report the failure separately.

Run focused preview, engineering and inspector tests, then the [Python and Node workflow](.github/workflows/tests.yml). Compare `python -B -m experimental.gfoe.engineering.run`, `.probe` and `.gates` on parent and branch. Preserve historical scores and use a separate comparison for new results. Show named deltas and failures in the PR. Verify the real local GUI against the backend, including partial, infeasible and demo panels. Report available private-map checks separately. Stop for Harry's review.

## Remaining work in order

Complexity is relative. S is a local change, M crosses an existing boundary, L adds a new validation or search problem. Rows with letters split a step into independently reviewable parts. Targets are proposed acceptance tests, never measured improvements. Codex owns search, evidence and cross-layer contracts where indicated. Claude owns focused player interaction work. No row assigns concurrent edits.

| Step and usable result | Needs | Owner · size | Benchmark target |
|---|---|---|---|
| **2. Mark output** per product, move or clear it, show the destination and explain the fallback to located supply. Remove origin bias everywhere. | 1 | Claude · M | Translate the circuit mines by 600 tiles on open land. With no fixed consumer the group follows them, beating 333,988 and aiming for ≤59,539. Add a fixed receiver variant and score its extra leg separately. |
| **3a. Refine and turn** estimated sites, including the closest legal ore-side choice. Show chosen orientation. | 2 | Codex · M | Fit `turned` 1/1. Match the 256² tiny optimum in `sampling`, report gaps at 1024² and 4096². Clear the four original proximity failures. |
| **3b. Retry a conflicting pair** and show why a site lost. Recheck whole-chain haul. | 3a | Codex · L | `chambers` 1/2 → 2/2 without a hint, **13/13** placeable cases complete. Compare small cases to enumeration. Target ≤1 s median and ≤2 s p95 provisionally for interactive replans. Propose a new reference for the recovered case. |
| **3c. Replan from a prior** with built locks, unbuilt movement limits and owner spares. Show the movement overlay. | 3b | Codex · M | Original unbuilt moves over eight tiles 5/12 → 0/12. Built moves zero. Run both variants on every map, recording blocked or unsupported cases. |
| **4. Show ore life and reject unusable patches** with adjustable warning hours and a reason per source. | 3c | Codex · M | Covered and water-ring claims 2/2 → 0/2. Nine million beats 910 units. Test shared draw, unknown stock and just below/at ten hours. All original complete fixtures still warn at default. |
| **5. Calibrate local distance** and show haul by link. Replace both diagonal terms, keep 20/35/15/30. | 4 | Codex · M | Start at 200 and run the [scale comparison](GFOE_ARCHITECTURE_V2.md#scoring-and-calibration) after search changes. Require padding invariance on all maps. Recover the 5.73% `protected` loss, aiming for no increase versus step 4 and ≤93,401. Publish worst and median changes. |
| **6a. Locate existing ports** and distinguish reusable output from connected supply. | 5 | Codex · M | Map both existing endpoints in `established` and `expansion`. Preserve 225/225 reused and account for both legs. Moving the annotated furnace output must change the scored distance. |
| **6b. Inspect flows, drag, lock and undo** with a reason for refused moves. | 6a | Claude · M | Show every mapped external link in `science` once. Reject drops on each `protected` blocker. Replan without moving any lock. |
| **6c. Compare alternatives and trace shortages** from a selected consumer. | 6b | Claude · M | Display ore and total haul separately for the central/distributed pair. Show the 28/60 science deficit and its copper limit. Unknown feeds stay unverified. |
| **7. Offer optional main-bus alignment** on a player-marked corridor. | 6c | Claude · M | Preserve the six-tile `bus` corridor, show widening room and orient `mall` access. Claim zero verified taps. Dedicated feeds stay suggestions. |
| **8a. Fit a checked plate bank** and show estimated versus checked dimensions. | 7 | Codex · M | Match the catalog's 55×11 and 58×11 plate variants, including transformed faces and reserved access. Report steel separately. |
| **8b. Preview a parametric circuit cell** with internal belt or inserter checks. | 8a | Codex · L | Account for 450 copper plates → 900 cable → 300 circuits/min plus 300 iron plates. Reject a broken handoff and flag unverified external feeds. |
| **8c. Export validated construction blueprints** with player approval. | 8b | Codex · L | Export independently validated production modules, including partial selections. Check footprints, protection, internal connections, anchors and remapped IDs. Preserve Construction v1, blueprint strings and matching partial exports from [earlier prototypes](MASTER.md). Round-trip the selection and reject broken dependencies. List omitted groups, unresolved routes, external feeds and delivery assumptions alongside each export. |
| **9a. Offer optional blocks** sized around actual modules and interfaces. | 8c | Claude · M | Show a repeatable adjacent copy on an open fixture. Keep `chambers` feasible in irregular mode. No forced grid. |
| **9b. Preview distributed rail cells** against read-only railway evidence after separate integration approval. | 9a, approved interface | Codex · L | Check both 1-4 and 2-4 envelopes. Reject disconnected or one-way journeys. `rail` and `unloading` gain no unverified throughput. |
| **10. Recommend a smelting strategy last** with manual override and player approval. | 9b, comparable feeds | Codex · M | Compare beside-ore and marked central candidates at identical output and endpoints. Retain a legal manual winner, explain ties and abstain where service evidence is missing. |

## Review rules for each milestone

**Step 3b calibration.** Time warm requests from submission to rendered preview on recorded hardware. Repeat each fixture 30 times at widths 16 and 32, including pair retries. Report median and p95 by case alongside baseline, search counts, completion and haul. Use measured results to propose permanent limits for separate approval.

Use the [V2 acceptance rules](GFOE_ARCHITECTURE_V2.md#acceptance-and-reference-layouts) and [approved references](GFOE_ARCHITECTURE_V2.md#approved-haul-references). Report ratios for every comparable case. Enforce 125% only against a matching Harry-approved reference. Track placement, protection, labels, declared idle, stability, growth, warnings and room separately. Keep failures assigned to later steps visible. A new regression needs investigation before handoff.

Keep the 20 original scenarios and adversarial examples, adding small witnesses where the old fixtures lack evidence. Check the developed and lightly built private fixtures locally when available. Record runtime, search limits, skips and what was actually tested in Factorio. Submit a single reviewable draft with updated handoff, then stop.

Oil, power planning, Space Age, train service, bus tapping and automatic redevelopment remain out. A protected rail corridor, estimated footprint or nominal rate never establishes delivery. No future implementation or sibling repository edit is authorized by this document.

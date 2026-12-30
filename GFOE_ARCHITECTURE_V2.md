# GFOE architecture V2

**Design for review · [Roadmap](GFOE_OVERHAUL_ROADMAP.md) · [Handoff](MASTER.md)**

Base `b300358e7d99626e77928fa9ebd9d79774e2ec6d` (main after #15). No runtime changes. This replaces the [experimental](GFOE_ARCHITECTURE.md) and [unified](GFOE_UNIFIED_ARCHITECTURE.md) proposals. The [0.1 API](experimental/gfoe/API.md) still describes the running preview. The merged production and district stages also serve the [production-driven engine](GFOE_PRODUCTION_ENGINE.md), which repeats districts as demand requires and keeps search and site choice unchanged.

**Keep the production plan. Let the site chooser reconsider a decision.** Give the player a place to mark demand, start near credible supply when demand has no position, then move a district or a conflicting pair and recheck all affected flows. Protect the working factory throughout. Explain each choice in player terms, such as “The other room fits the furnaces, but only this one fits assembly.”

### What needs to change

| Evidence from the [audit](GFOE_SPATIAL_AUDIT.md) and [benchmarks](GFOE_ENGINEERING_BENCHMARKS.md) | Design response |
|---|---|
| 28/28 districts clear, 22/22 new ore labels correct on complete cases, both reuse cases consume 225/225 idle plates/min | Keep validation, exact production, district grouping, masks, bitset fits, patch components and independent checks. |
| Trees move a bank 99 tiles farther from ore. Padding alone moves one 84 tiles. | Separate preparation from cost. Make distances and candidate sampling independent of unseen bounds. |
| Moving mines 600 tiles leaves circuits at the origin. The whole chain costs 333,988 against 47,631 translated with the mines. | Locate consumers explicitly. Score individual legs, including supply to as-yet unplaced neighbors when seeding the group. |
| `chambers` fits both only after reconsideration. `turned` needs rotation. A sampled site misses by 6.15% even at 256². | Replace irreversible site choice. Retain the current optional second pass as a candidate during comparison. It cannot recover a missing consumer. |
| A covered field, a water ring and 61 seconds of stock can all win. The existing furnace can move 600 tiles without affecting its customer. | Check source access and life, then give existing capacity identifiable endpoints. |
| 5/12 unbuilt growth cases move over eight tiles. One moves 600.04. | Start a replan from prior identities, locks and spares. Constrain movement before search. |

## One plan and one owner

Keep one offline review surface and one coordinator writing a versioned proposal. Use the [current preview](experimental/gfoe/api.py) for the integrated path. The [physical replay](experimental/gfoe/integrate.py) remains separate evidence. Retain Python and the pinned Node worker behind private adapters where already used. No engine rewrite, new service or database is needed.

```mermaid
flowchart TD
    A[Immutable capture + policy + prior] --> B[Validate identity and lock land]
    B --> C[Production rates and idle reuse]
    C --> D[District estimates and typed links]
    D --> E[Propose sites and sources]
    E --> F[Allocate flows and check access]
    F -->|conflict or cheaper move| E
    F -->|candidate| G[Independent whole-plan audit]
    G -->|failed check within budget| E
    G -->|best result and unresolved work| H[Player review]
    H -->|approved overlay for next revision| B
```

The save and matching capture own built facts. Key a revision by capture digest, dataset, surface, tick, game/profile, request, policies, prior, catalog and engine versions. Include fixture and overlay digests for replay. Never join by seed alone. Reject stale deltas atomically. Reconcile a new capture explicitly against planned, ghosted and built IDs, surfacing uncertain matches. A simulated prior stays labeled as such. Approval locks land and dependencies. A ghost occupies land and provides zero production. Lower demand idles equipment and preserves its owner's spare slots.

Start from generated, observed land. Keep water, unknown terrain, resources under buildings, defenses, structures, ghosts, rails, stops, vehicles, zones, corridors and approved reserves protected with current margins. Only a named owner can release its spare for its intended use. A user-approved redevelopment must name the affected assets and revision and open a separate proposal. Normal planning never moves a built district. No proposal edits a save.

## Knowledge that changes a decision

Use small JSON records around [recipes](experimental/gfoe/recipes.py), [production](experimental/gfoe/production.py) and [district links](experimental/districts/planner.py). This illustrative slice is a proposed internal representation, independent of any pending data PR. It models one nominal 900/min bank at the proposed forest site.

```json
{
  "version": 2,
  "profile": "base-2.1.23",
  "stage": {"surface": "nauvis", "phase": "expanding", "enabled": ["steel-furnace", "belt"]},
  "materials": [{"id": "iron-ore", "unit": "item"}, {"id": "iron-plate", "unit": "item"}],
  "recipe": {"id": "iron-plate", "seconds": "16/5", "in": {"iron-ore": 1}, "out": {"iron-plate": 1}, "category": "smelting"},
  "nodes": [
    {"id": "mine", "kind": "patch", "anchor": [-15,-15], "center": [0,0], "item": "iron-ore", "stock": 9000, "miningPerMin": null},
    {"id": "bank", "kind": "district", "recipe": "iron-plate", "machine": "steel-furnace", "speed": "2", "count": 24, "state": "proposed",
     "footprint": {"topLeft": [-20,-40], "size": [39,19], "turns": 0, "basis": "estimate", "slots": []}},
    {"id": "order", "kind": "demand", "item": "iron-plate", "perMin": "900", "position": null}
  ],
  "flows": [
    {"from": "mine", "to": "bank", "item": "iron-ore", "perMin": "900", "mode": "belt", "path": null, "evidence": "nominal"},
    {"from": "bank", "to": "order", "item": "iron-plate", "perMin": "900", "mode": null, "path": null, "evidence": "nominal"}
  ],
  "policy": {
    "game": {"machineCategory": "smelting", "allowOverlap": false},
    "user": {"cliffConsent": false, "lockedIds": [], "oreWarningHours": 10},
    "soft": [{"id": "near-supply", "recipe": "iron-plate", "prefer": "long-lived-ore"}],
    "architecture": {"mode": "hybrid", "approval": true, "smelting": "beside-ore"},
    "exceptions": [{"rule": "near-supply", "when": "approved-served-hub", "action": "compare-hub"}]
  }
}
```

Rates are exact rational strings in items/min. Each furnace makes `60 × 2 ÷ (16/5) = 37.5` plates/min. Round machine counts up, keep ingredient rates exact and account for reused output's inputs. The mine holds ten minutes at this draw. Warn even though the machine count fits. Fuel, delivery and power remain unverified.

**Precedence.** Game facts constrain possible recipes, collisions and movement. Player limits further restrict technology, land, commitments, demand and consent. Report contradictory limits. Architecture preferences select candidate families. Soft preferences rank choices within them. A named exception can relax only its named preference under evidenced conditions. A player-marked central zone can supersede ore adjacency. Later a compatible unloading hub with evidenced incoming supply and lower complete cost may win. A rail line or stop alone cannot trigger that exception. Record which rule fired, its evidence and the runner-up's cost or reason for exclusion. Stage is player-declared context for enabled equipment and expansion intent. Never infer unlocks or spare output from a building.

Keep source IDs stable within a capture. Patches use material and lexicographically first member tile. Existing outputs, modules and marked sinks get distinct node IDs even for the same item. A located port adds owner, entity, medium, item, in/out, exact face, normal, access tile and capacity evidence. A connection joins compatible ports by ordered segments and shared resource IDs. Unlocated demand remains in production balance. It earns no invented trip to (0,0).

At each node and item, incoming plus production and external supply equals outgoing plus ingredients and consumption. Record any finite buffer draw and its horizon separately. Subtract committed use once per shared lane, machine or terminal, then allocate residuals across all flows. Track requested, allocated and unmet rates with reasons. Unknown capacity is distinct from zero. Nominal arithmetic, physically checked capacity and observed transfer over a stated tick window are separate fields. A chain inherits its weakest link.

## Optimizer decision

**Iterate between placement, source assignment and logistics.** Keep exact rate expansion upstream. Compare whole plans at equal output, revisiting sites when an assignment changes or a path fails. The [older two-bank experiment](GFOE_RESEARCH_REPORT.md) is the only timing evidence here for solver alternatives. At 32 candidates enumeration typically took about 2 ms. Repair matched reference output and cost on 24/28 cases versus greedy's 20/28, but once lost 90 packs/min. These numbers do not predict interactive preview latency.

| Approach | Quality and failure mode | Work for D districts, K sites each | Maintenance and decision |
|---|---|---|---|
| Current ordered placement with optional replay | Fast starting proposal. Misses `chambers`, fixes the first circuit cell too early. | One or two passes, roughly D × K site scores plus mask searches | Smallest change, keep for comparison. |
| **Bounded local search with exact pair retry** | Refines `sampling`, fits rotated strips and can swap the two rooms. Three interdependent moves can trap it. | Per sweep D × K trials plus K² per retried pair, each with affected checks | Reuses fits and scorer. Log each rejected move and cap retries. Choose this. |
| Enumerate shortlists jointly | Best combination in the lists, including tightly coupled choices. Misses sites absent from the lists. | K to the power D, already 1,048,576 combinations at 32⁴ | Simple small-case oracle. Keep exhaustive single-site tests too. |
| Joint candidate selection and flow by integer programming | Can enforce site conflicts and shared capacities together. Route geometry still needs external validation. | D × K choices plus up to K² pairs per linked edge and conflict cuts. Solver time variable. | New dependency, model and diagnostics. Reconsider for recurring shared bottlenecks. |

### Search contract

1. Audit the input, fixed reservations and declared idle use. Preserve partial and infeasible responses with deficits. Keep the same recipe graph, machine sizing and district boundaries throughout a comparison.
2. Seed from prior sites and owner spares, then player reuse, expansion and open land in that order. Respect explicit locks. A preferred window is tried first, a required zone cannot be escaped. Use marked sinks and located suppliers as weighted anchors. With no sink, seed the chain at each plausible supply cluster and its rate-weighted center. With no located links use eligible land in stable world order and warn. Never use map origin or unseen bounds as a tie-break.
3. Try the existing area order and the most constrained district first. Find legal starts with bitset fits for each allowed orientation. Include the exact nearest legal beside-ore candidate, room and obstacle edges, anchors and the incumbent. Refine promising starts one tile at a time, including diagonals. Preserve candidates from distinct rooms before truncating. Sort equal trials by stable ID, orientation, y, x and source ID.
4. Tentatively release only the moving owner's flexible footprint. Reassign affected supply, test connected land, shared limits and later port fit. Recompute all incident costs, including downstream links. If a district cannot fit, release one conflicting flexible neighbor and enumerate their legal pairs, trying the scarce room first. In `chambers`, put the 37×19 bank at (−32,0) and 24×21 consumer at (−26,−32). Reject the whole change if either fails. Also try pairs when neither single move improves a linked chain.
5. Start experiments with 16 candidates per district, widen to 32 on failure, at most four sweeps and one retry per distinct pair per width. These are test budgets, not performance claims. Keep the best audited proposal, including the initial one. Accept strict improvements only. Stop on no improvement or budget exhaustion. Report evaluations, rejected constraints, unresolved IDs, runtime and termination. Exhaustion means unresolved, never proof of impossibility.
6. Recompute balances, masks, overlaps, labels, movement and haul independently before review. Preserve a failing case if a known feasible witness was missed. Cache only within one revision and policy. Changing a fit invalidates its ports, intersecting routes and affected allocations. Never reuse an exhausted search as a permanent exclusion.

**Strongest objection.** The mine, smelter and consumer can all need to move together. A partial result may survive every single and pair retry despite an available complete plan. Compare against enumeration on tiny maps with the same candidates, then against exhaustive starts to distinguish shortlist loss from search loss. If a feasible witness is still missed after widening, retain it as a blocker and try bounded enumeration of that connected conflict. If these conflicts recur across maps, or capacity cuts repeatedly reverse assignments, compare joint selection on the same inputs before adding a solver. Record cold and warm median, p95, evaluation counts and quality at equal time on the same host. Include the two private fixture types when available.

### Scoring and calibration

Reject violations first. Maximize feasible output and complete placement before comparing cost. Preserve the reuse order and hard player choices. For complete peers use the following dimensionless loss, smaller is better. The local scale arrives at step 5.

```text
H = sum over located directed links of (items/min × Euclidean tiles)
loss = 0.20 × consented cliff area fraction
     + 0.35 × H / (sum of located rates × L)
     + 0.15 × mean distance to group center / L
     + 0.30 × mean blocked fraction of each eight-tile collar
```

Use occupied footprint area as the cliff denominator. Measure the collar after all other sites are placed. Use the arithmetic mean of placed group centers for compactness. A singleton has zero spread. A group is a connected set of new districts. Empty terms contribute zero with missing evidence disclosed. Never reward dropping a required link. A weighted center is a seed only. Two equal flows to ±100 still average 100 tiles at zero. The collar is a ranking hint. Whole-copy expansion room is reported separately. Count tree cells and rock boxes for preparation only, including in ties.

**Throwaway sensitivity check, design only.** At this base, in an isolated Python process, filter tree and rock rectangles from the input to [spatial.masks](experimental/gfoe/preview_map.py) only, retaining cliff policy. In [cost](experimental/gfoe/spatial.py) substitute each L for `diagonal` in both terms. Leave all other scoring and site choices as in 0.1. Run [suite and check](experimental/gfoe/engineering/gates.py) with their scorer-only endpoints. This isolates scale on today's heuristic. It does not test the proposed whole-plan score.

| L in tiles | forest | protected | separate | stock | distributed | expansion |
|---|---:|---:|---:|---:|---:|---:|
| Diagonal, free clearing | 32,853 | 93,401 | 65,706 | 31,953 | 375,652 | 192,080 |
| 100 | 26,554 | 92,832 | 70,465 | 35,232 | 316,628 | 179,052 |
| 150 | 26,554 | 92,832 | 70,465 | 37,569 | 322,679 | 179,052 |
| **200** | 32,853 | **98,756** | 65,706 | 31,953 | 375,652 | 179,052 |
| 250, 300 or 400 | 32,853 | 98,756 | 65,706 | 31,953 | 375,652 | 179,052 |

Rounded item-tiles/min on selected cases from the 12-map sweep. At 200, `protected` increases **5.73%**. Science shifts five tiles south and the copper bank's top left jumps from (32,−118) to (−119,−106). This crosses the approved 95,612 ceiling. Shorter scales recover it but hurt `separate` and `stock`. Start at 200 after steps 1–4, retain the previous layout among trials, and retest all scales. Discard variants losing a hard pass. Compare worst per-map haul regression then median paired change, including growth. Inspect any remaining loss on `protected` before adoption. Never tune by map name or hide a loss in a sum across workloads.

## Acceptance and reference layouts

Harry's review governs V2. The [published marks](GFOE_ENGINEERING_BENCHMARKS.md#approved-pass-marks) and [runner](experimental/gfoe/engineering/gates.py) remain historical controls. The runner supplies a best-known comparator automatically and knows no approval state. Its 3/12 headline includes that comparison. Do not present it as the V2 release verdict.

| Measure | Decision rule |
|---|---|
| Completeness and protection | Place every district for every feasible request, including known witnesses. Require zero protected overlaps and zero new collisions. Report unsupported objectives, production deficits and unresolved search separately. |
| Reuse | Use `min(required, max(0, installed − committed))` first for eligible declared capacity. Preserve its ingredient demand. Report missing delivery evidence. |
| Source and land | Require the correct material, anchor and center for the nearest suitable patch at the final site. Reject fully covered or cut-off sources. Check four-connected generated land excluding water between linked endpoints using real member tiles for ore. This is necessary but cannot certify a route through structures. |
| Customer unknown | Hold other footprints fixed. For an unmarked smelter with no located customer, require ore-center distance ≤ minimum legal center distance + **10 tiles**, using the same suitable sources, footprint and allowed orientations. Check all legal starts as in [beside](experimental/gfoe/engineering/score.py). Keep the explicit player-marked central exception. The old 110% ratio is withdrawn. |
| Haul | Require **H ≤ 1.25 × approved H** per matched case only. Compare each matching case independently. Any legal layout meeting the ceiling qualifies regardless of coordinates. Report unmatched cases separately. Missing required endpoints make the comparison unavailable. Count unknown final destinations separately and exclude symmetrically. |
| Stability | Adding unseen padding, trees or rocks must preserve sites, orientation, patch IDs, output and rank. Only preparation and visualization may change. Track the known `protected` padding failure through step 4 and require full invariance at step 5. |
| Growth | Raise targets and matching raw ceilings by 50% with commitments fixed. Run each map twice, once with the prior unbuilt and once frozen as built. No lost district. Built bodies, orientations and ports stay fixed, **0 tiles**. Each continuing unbuilt center may move **≤8 Euclidean tiles**. Add capacity in spare slots or new IDs. Never disguise movement by renumbering. |
| Reports | Warn below an adjustable **10 hours**, separately flag unknown stock. Report how many sites fit a full adjacent copy after placement, with competing slots disclosed. Neither a warning nor lack of room fails a layout by itself. |

Compute ore hours as accessible stock divided by `60 × aggregate assigned ore/min`, including competing draws. Prefer reachable known long-lived patches. When none lasts, use the best evidenced remaining life, then distance within that tier. Keep unknowns provisional when no known supply is available. Recheck after every reassignment. A stock warning does not prove a throughput deficit. A required operating horizon, if specified, separately bounds allocation. Retire the one-minute fallback in both selection and comparison when implementing step 4. Record changed eligibility alongside the old scorer.

The growth matrix covers all 12 complete cases including `expansion` 90→135, plus `chambers` and the seven unsupported cases. For a partial baseline use a complete legal witness if available. Record infeasible growth or unsupported objectives explicitly, never as stability passes. Exercise added probes and both private captures locally when available. Today's [shift](experimental/gfoe/engineering/gates.py) covers only the 12 unbuilt cases without prior locks. The built test needs a prior overlay.

### Approved haul references

Harry approved all **12** [BEST layouts at b300358](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/blob/b300358e7d99626e77928fa9ebd9d79774e2ec6d/experimental/gfoe/engineering/gates.py#L14-L27). No new offline search. Coordinates are top-left world tiles, with six tiles of ore feed clearance in the reference search. Use [cases](experimental/gfoe/engineering/cases.py) and `arrange` for dimensions, links and assignments. P1 and P2 are processing-1 and processing-2. P1 is iron in single-bank cases and copper otherwise. The other district is the named product group.

| Case | P1 | P2 | Other | Reference H | 125% ceiling |
|---|---|---|---|---:|---:|
| separate | −120,−40 | −420,−40 | — | 54,907 | 68,634 |
| competing | −20,−40 | −370,−40 | — | 54,907 | 68,634 |
| stock | −180,−40 | — | — | 27,454 | 34,317 |
| forest | −20,−40 | — | — | 27,454 | 34,317 |
| distributed | 65,−10 | −105,−10 | — | 306,005 | 382,507 |
| central | 33,−10 | −72,−10 | — | 306,006 | 382,508 |
| protected | 104,−16 | −149,−8 | science −149,−58 | 76,490 | 95,612 |
| circuits | −174,25 | −172,−38 | manufacturing −173,−10 | 47,631 | 59,539 |
| mall | 279,−10 | 221,−10 | mall 244,−20 | 25,925 | 32,406 |
| science | 370,−10 | 221,−10 | science 248,−26 | 66,003 | 82,504 |
| established | −170,66 | −189,−3 | science −183,16 | 55,448 | 69,310 |
| expansion | −172,81 | −212,21 | science −185,16 | 81,376 | 101,720 |

Display rounded item-tiles/min, compare unrounded. Keep (0,0) as the declared receiver only in `central` and `distributed`. For the last two use existing ore input (−145,0) and plate output (−108,10). Freeze case, revision, coordinates, assignments, endpoint scope, restrictions, rates, partitions, metric and Harry's approval together. A better candidate, moved sink, new module geometry or growth request requires a new comparison and approval. A prior approved reference stays fixed for its matching inputs. The three illustrated alternatives are separate. Add a reference when `chambers` becomes complete.

Keep [all nine fixed verdicts](experimental/gfoe/engineering/gates.py) independent of live reference approval. Their explicit test comparators exercise the math. **Must pass** circuits by ore, nine-million deposit, cleared forest feed and marked central bank. **Must fail** far corner and origin with shifted mines (haul), copper across lake (land), one-minute and drill-covered patches (ore and proximity). Also preserve `turned`, `sampling`, water-ring and padding probes. Avoid moving expected answers to follow the planner.

## Base styles and player control

Use a common set of candidate generators and constraints. [Player research](FACTORIO_ENGINEERING_RESEARCH.md) supports conditional choices. The player selects the smelting strategy until the final roadmap step.

| Style | What changes | Evidence and boundary |
|---|---|---|
| Hybrid, assisted default | Preserve the starter factory, combine selected policies by zone and present changes for approval. | `established` and `expansion` retain the old 225/min feed. No autonomous redevelopment. |
| Irregular | Search real openings and rotated modules near supply. Prefer long-lived beside-ore smelting where selected. | `chambers` and `turned` need freedom from a grid. |
| Centralized | Put banks in the marked yard. Locate the consumer separately and protect access. | `central` spends more on ore movement yet saves about 69,645 total versus `distributed`. |
| Optional main bus, next | Align rows perpendicular to a marked trunk, reserve widening land and record side, direction and spare lanes. | `mall` and `bus`. Suggest a dedicated feed only where a heavy consumer warrants comparison. No tap or throughput claim. |
| City blocks, later opt-in | Fit repeated modules and access to a player grid, preserving streets and one possible next copy. | Research on repeated interfaces is weak. Never impose default blocks or fixed dimensions. |
| Distributed rail cells, later | Group local chains by flow, reserve terminals and compare against shared processing. | `rail` and `unloading` lack service proof. Hold the furnaces-facing-unloaders rule. |

In every style favor cable beside green circuits. At 300 circuits/min, bring 450 copper plates/min to make 900 cable locally alongside 300 iron plates/min. Prefer direct insertion only where reach and rate check out. Keep shared cable or belt alternatives available. Do not infer train savings from item-distance. Wagon loads and the cost of relocating a depleted mine can favor opposite choices.

## From rectangles to modules

```mermaid
flowchart LR
    A[District demand] --> B[Estimated rectangle and growth]
    B --> C{Exact checked catalog match?}
    C -->|yes| D[Transform pinned blueprint]
    C -->|no| E[Size repeated rows and end pieces]
    D --> F[Validate entities and interfaces]
    E --> F
    F -->|conflict| G[Retry site or retain estimate]
    F -->|pass| H[Geometry checked]
    H --> I[Check connected paths and shared limits]
    I --> J[Observe under load separately]
```

1. Keep estimated core, access allowance and growth distinct. Record legal turns and input/output sides in local coordinates. A district owns modules, their internal transfers and future slots. At world placement use east +x, south +y, half-open tile boxes and floor for negative coordinates. Preserve exact entity positions, secondary boxes, directions, wires and groups.
2. Match the pinned, read-only Smelter catalog by product, machines, recipe, rate, transport and allowed rotation. Preserve blueprint identity and validate after transforming once. The [physical size audit](GFOE_SPATIAL_AUDIT.md#physical-size-check) found 55×11 or 58×11 plate cores, versus a 55×11 estimate. Keep access space. Compare steel separately against 55/58×18 direct-transfer banks instead of shrinking all 55×24 estimates.
3. For gaps, generate repeated parametric rows from recipe ratios, inserter reach and throughput, belt lanes, underground spans, end turns and clearances. Check the same collision shapes, allowed transforms, item direction, lane capacity, pickup/drop timing and input/output faces as for catalog modules. Verify every internal link hidden by district grouping. Invalid fits return the conflicting tiles or port and retry. An estimate can remain visible only with its status.
4. Reserve actual expansion slots by owner, transform, capacity and required corridor. Include fuel faces, station approaches, queues and exits where needed. Future fluid modules need fluid kind, pipe sockets, direction, network reach and byproduct exits. Power needs pole positions, wire reach, coverage, network ID and spare supply. Record missing prerequisites. Oil, power planning and Space Age stay outside this scope.

**Additional inputs.** Beyond [Bridge v2 terrain](experimental/gfoe/API.md), request capture-local entity IDs, orientations, recipes, modules, technology and bonuses, prototype collision/interaction geometry, belt side and speed, splitter settings, inserter hand positions and stack limits, actual patch occupancy and extraction rates. Ask for player demand coordinates, port ownership and commitments, approved corridors, prior locks and intended growth. Route validation needs connection graphs, per-lane residuals and terminal data. Sustained claims require warm-up, production, consumption, buffer changes and outages over multiple cycles. Keep private captures local.

## Railway boundary

The Railway Optimizer (FRO) owns track geometry, station design, directed traversal and signals. Its repository stays read-only. This is a future data exchange, with no integration or train service in this milestone.

| Direction | Data and obligation |
|---|---|
| GFOE → FRO | Capture, surface, revision and pinned engine identity, policy and budget, terrain and protected shapes, existing rail and station IDs, candidate district envelopes, legal approach cells, origin/destination ports, item and requested rate, train and station envelope. |
| Rail policy | Modern ground rails, right-hand dual track, forward **1-4 and 2-4**. Preserve cardinal spacing 6 and diagonal spacing 4√2, directed seams, bypasses, full rail directions and signals. Validate each consist's length, wagon offsets, stops and queues independently. Do not extrapolate 1-4 evidence to 2-4. |
| FRO → GFOE | Matching revision, fitted shapes and reservations, component IDs, station, wagon and entity bindings, approach, exit, directed outbound and return paths, signal and network findings, shared resources, dependencies, clearing and construction cost, capacity basis or unknown, conflicts and stop reason. |

Keep rail sockets separate from belt ports. For a station belt step one tile outward from its center. For a transformed smelter face floor the face plus half its normal. Input travel opposes the outward normal. Open only an explicitly permitted access cell, never a station envelope. Recheck all other blockers. The [physical replay](experimental/gfoe/test_integration.py) distinguishes placement from network and operational validation.

A proven collision, disconnected component or missing directed return excludes that rail option for those inputs. Retry a different approach, site or permitted belt alternative. An exhausted search or missing service stays unresolved. Keep full-network warnings even when the chosen segment checks out. Compare equal-rate chains including feeder and distribution belts, transfers and shared construction counted once. No theoretical headway or geometry earns delivered rate. A changed fit requires re-audit of joint reservations and dependent flows.

Retain separate construction approval, export and deployment decisions. Only checked new groups with closed internal dependencies, valid remapped IDs and preserved anchors may export at step 8c. Exclude captured entities and empty spares. Keep external prerequisites visible and preserve Construction v1 through adapters. Fail closed on mismatched release hashes. Any future engine extraction needs parity on locks, transforms, journeys, signals and exports. Deployment requires distinct authorization and verification on an isolated copy.

## Review interface by player value

The [GUI](experimental/gui/README.md) already imports a map, accepts rates and idle capacity, pans, zooms, toggles layers, selects districts, lists machines, inputs, outputs, belt estimates, deficits and warnings, and exports JSON. [The inspector](experimental/gui/src/inspector.mjs) labels estimated footprints. Drag currently pans. A placement reason in the response does not explain rejected alternatives.

| Rank | Addition | Player decision |
|---|---|---|
| 1 | Mark, move or clear an output per product and see its incoming leg. | Correct the misplaced first consumer in `circuits`. |
| 2 | Explain the selected site, ore, clearance, life and nearest rejected alternative. | See why `forest` can be cleared or a covered patch was skipped. |
| 3 | Explicit drag mode with live exclusions, lock, undo and replan from prior. | Preserve the working bank and spot changes beyond eight tiles. |
| 4 | Highlight upstream and downstream rates, shared loads and evidence on selection. Use dashed estimates and text labels for checked geometry, checked paths and observed delivery. | Distinguish `established` idle credit from a working feed. |
| 5 | Compare two equal-output proposals with changed footprints, haul by leg, preparation, movement and spare slots. | See why the central yard can win despite longer ore trips. |
| 6 | Trace a deficit from the sink to the first known limiting input, lane or machine. Mark missing evidence explicitly. | Separate a declared ore cap from a possible service bottleneck. |

**Residual risks.** A center-distance winner can have no belt path. Keep the route boundary above and never upgrade evidence automatically. Synthetic references may select unrealistic feed clearances or overfit one scale. Keep the [matched player comparison protocol](GFOE_ENGINEERING_BENCHMARKS.md#comparing-with-real-players-later) for unseen maps. Shared masks can hide a common collision error. Preserve fixed adversarial layouts, tiny independent checks and eventual in-game verification. A player can accept a proposal without certifying its sustained rate.

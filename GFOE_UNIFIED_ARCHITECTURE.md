# One local GFOE application

> **Superseded by [GFOE architecture V2](GFOE_ARCHITECTURE_V2.md).** Retained for the v0.3 design history.

**Design proposal for review.** GFOE owns one versioned factory plan. The specialist engines answer questions about that plan and return proposals or evidence. The player decides what to preserve or approve. The save and its captures remain authoritative for what exists.

[Evidence and alternatives](GFOE_V0.3_RESEARCH.md) · [v0.3 implementation boundary](GFOE_V0.3_IMPLEMENTATION_PLAN.md)

## Runtime decision

| Approach | Benefit | Cost and decision |
|---|---|---|
| Keep pinned engines behind private adapters | Existing Python coordinator and Node worker already exchange JSON. Reuse validated geometry, fittings and export behavior. | Two runtimes, release hashes and fragile HTML extraction. Use now. Load a checked release once per planning session, fail closed on mismatch. |
| Progressively share a runtime | An approved extraction of pure JS entry points can remove HTML slicing. Later move a measured hot boundary or package both runtimes behind one launcher. | Maintain cross-runtime replay parity during migration. Prefer this path when packaging or profiling warrants it. No language rewrite required for one application. |
| Consolidate source and rewrite engines together | Direct calls and one build become possible. | Would couple railway, geometry, UI and catalog regressions before resolving material delivery. Defer unless adapters demonstrably prevent distribution or correctness. |

**Target** — one offline install, local project files and one review surface. A single coordinator is the only writer. Workers are internal implementation details. No network service, separate logistics program or shared mutable database is required.

**v0.3** — extend the existing offline CLI review in GFOE. Keep the read-only sibling releases and local fixtures as development dependencies. This is a step toward standalone distribution. It still requires Python, Node and the pinned inputs. Do not bundle the current map-bearing HTML or private fixtures for distribution.

## Authority and engine boundaries

| Owner | Reads | Returns |
|---|---|---|
| Import and state | Format 2, patch membership, matching physical preview, Construction v1, catalog, explicit prior and policies | Immutable capture, proposal overlay, approved locks, provenance and spatial indexes |
| Production and allocation | Target, recipe coefficients, horizon, stock, eligible offers and port limits | Rate bands, demands, source assignments, limiting resources and unmet items |
| District planner and smelter adapter | Ranked sites, catalog transform, frozen land and preparation policy | Fitted entities, bank envelopes, access faces, spare slots or a specific conflict |
| Railway adapter | Fixed plan and preview, terrain, traversal evidence | Components, directed journeys, stop and wagon identities, signal audit, dependencies and conflicts. Later ask FRO for new alternatives. |
| Belt planner | Selected oriented faces, residual capacities and reservations | Ordered tile proposals, touched owners, cost, bottlenecks or search outcome |
| Coordinator and independent audit | Candidate deltas against one revision | Consistent incumbent, rejected reasons, unresolved work, dependencies and evidence |
| Review and construction | Audited proposal and selected scope | Local review, authorized subset for blueprint generation and separate plan manifest. Future deployment consumes a separately confirmed artifact. |

Use the existing [extractor](experimental/gfoe/extract.py), [model](experimental/gfoe/model.py), [solver](experimental/gfoe/solve.py), [physical review](experimental/gfoe/integrate.py), [worker](experimental/gfoe/physical.cjs) and [audit](experimental/gfoe/audit.py) at these boundaries. The table assigns responsibilities without requiring new processes or one package per row.

## The shared state

Keep the capture immutable. Attach a plan revision to its dataset ID, raw map hash, surface, tick, fixture digest, plan and catalog hashes, engine versions, policy and request. Seed alone never joins data. A trial refers to a base revision and contains additions, changed allocations and rejection reasons. Discard failed trial edits together. Check the base revision and all locks before accepting a delta. A different capture requires explicit reconciliation.

Use world tile coordinates with east +x and south +y. Preserve fractional entity positions and Factorio directions. Grid cell `(x,y)` occupies `[x,x+1) × [y,y+1)`. Use floor for negative positions and conservative rasterization for broad checks. Keep exact boxes, secondary boxes, rail sockets, station rectangle unions and group references for detailed checks. Only belt normals use cardinal directions 0, 4, 8, 12. Preserve the complete rail direction space.

Minimal logical records follow. They may reference existing records by ID. Do not duplicate the construction entity list or treat a derived bitmap as authority.

| Record | Required meaning |
|---|---|
| Entity | Dataset or proposal namespace + stable local ID, prototype, position, direction, occupied shape references, group and origin. Preserve source IDs and wires. Use a snapshot-local ID if no unit number exists. |
| Node | ID, role, owner, ports, optional recipe or supply/demand bound. Represent a patch, wagon transfer, buffer, module or consumer only where needed. |
| Port | ID, node, input/output, allowed solid item, physical medium, face position, outward normal, external access cell, entity and optional wagon reference, capacity reference and evidence source. An unlocated demand has no routable port. |
| Connection | ID, directed port pair, mode, ordered path or service references, shared resource IDs, construction prerequisites, status and capacity evidence. A hybrid is a chain with explicit transfers. |
| Flow | Item, ordered connection IDs, requested and allocated items/min, basis, shortfall and limiting reason. Each split is accounted for once at its branch. |
| Reservation | Owner, geometry, purpose, revision, lock status and any permitted port approach. Distinguish occupied shape, placement clearance, protected zone, service corridor and spare. |
| Build group | Owner, new entity IDs, prerequisite group IDs, existing references, preparation, validation and export eligibility. Keep dependency order and external prerequisites visible. |
| Review | Base revision, assumptions, rate and cost by scope, selected groups, unresolved demands with reason and affected IDs, violations, budgets, runtime, termination and evidence. |

Keep origin (captured built, captured ghost, imported proposal, new proposal) separate from player approval. Approval locks land and dependencies. Installation requires observation or an explicitly labeled prior simulation. A ghost protects its site without producing anything. Only its owner can activate a spare. Protected assets, previous approvals and reserves survive lower demand. Redevelopment requires explicit new authority.

### Connecting unlike engines

A port works at the boundary of a mine feed, wagon belt, buffer or module because each has a direction, an item and a place to attach. A rail socket remains railway geometry. A recipe transforms items inside a node. Storage needs an inventory and horizon before it can count as supply. Do not turn an inferred patch center, coal face or abstract demand into a verified belt endpoint.

For a station use `stationPorts.entityId`, station and wagon with the matched component. Its position is a belt center. Step one tile along the outward facing to obtain the access cell. Loading belt travel is opposite the normal. For a smelter the catalog point is on a boundary. Apply the bank transform once and floor the face plus half the outward normal, as in `integrate.access_tile`. An inlet receives flow opposite its normal. Preserve each engine's original anchor for round-trip checks.

For example, at 900 modeled SPM two iron inputs each need 900 ore/min. Bind different unloading wagons to those two inlets. The other two outputs do not increase either inlet's limit. Retain the producing service as a separate upstream dependency even if the connector fits.

### Capacity and conservation

Record separate nullable evidence for every resource, with units and scope.

- **Nominal** gives a catalog, recipe or explicit scenario bound with its assumptions.
- **Physically supported** gives a conditional design bound for a validated path and endpoints. Record what geometry, directions, lane feed and shared resources were checked. Leave it unknown if those checks are incomplete.
- **Observed** gives measured transfers over a specified tick interval, game configuration, load and concurrent services. An individual cleared-surface journey is journey evidence only.

Unknown is distinct from zero. A known block disqualifies that path under the current policy. An unknown rail rate can appear in an explicitly hypothetical model. Neither supplies verified delivery. Report partial segments separately. A complete chain inherits the weakest applicable evidence and its bottleneck, subject to shared limits.

For each item at a steady node, incoming flow plus recipe output and external supply equals outgoing flow plus recipe use and final consumption. Limit extraction by stock divided by horizon and assumed feed. Track any buffer drawdown explicitly. For each shared resource, sum allocations converted to that resource's units once and subtract locked use before assigning residual capacity. Never add together standalone maxima on one shared line. Unknown train headways prevent a supported common train rate.

Use the current [base recipe slice](GFOE_MATHEMATICAL_MODEL.md) for v0.3. At target `q` require `2q` iron and `q` copper ore, one plate per ore, `q` gears and `27q/125` coal per minute. Round machine counts up. Preserve fractional fuel demand. Later represent recipes by input/output coefficients, craft time, machine speed and enabled profile when a second chain needs them.

## Planning cycle

1. Validate identities, terrain and policy. Index captured and locked geometry. Audit the fixed rail overlay once. Preserve full-network warnings independently of the selected services.
2. Bound production, allocate eligible sources and enumerate the current shortlist. Rank feasible modeled output first and comparable incremental costs at equal output. Fit promising banks. Keep separate mathematical and physically checked incumbents.
3. Match ports, reserve candidate routes temporarily and check exact seams and conflicts. Recompute capacity, actual construction quantities and affected costs. Recheck budget and balances. A lower evidenced rate stays visible alongside the target.
4. Return failures with scope. A blocked seam rules out that port under that occupancy. A collision excludes the conflicting combination. A proven shared cap constrains every affected assignment. Move a flexible bank or change modes before reducing target when budget permits. A timeout provides no infeasibility proof.
5. Retain the best consistent trial and any independently valid groups. Report method, bounds, attempts, explored states, cache hits, costs, shortfalls and stop reason. Present changes for review. No automatic installation or deployment.

Cache the fixed rail audit by dataset, overlay, release and policy. Cache bank fits by the same identity plus catalog, transform and local locks. Track tile regions, endpoints and shared resources read by each route. A changed bank invalidates its ports and intersecting routes. A changed capacity invalidates dependent allocations, while unchanged geometry can be checked again. A negative search depends on the explored area, options and budget. If that dependency is unknown, discard it. Revalidate reused results before export. Keep caches session-local initially.

## Physical and mode decisions

Keep the conservative district mask. A belt may enter a reserved approach only through an explicit grant from its owner, verified against actual shapes and every other blocker. Never erase a whole station envelope for routing. Block water, unknown terrain, protected land, resources under current policy, installed entities, ghosts and locked expansion. Cliffs require explicit opt-in. Record trees and rocks as preparation at zero penalty. Preserve modern ground rails, right-hand dual track, forward 1–4, cardinal spacing 6, diagonal spacing `4√2`, directed seams, bypasses and signal dependencies. A service cannot jump between components.

For future mode comparison, fix the same source, sink, demand, horizon and locked assets. Compare direct belts, an existing rail service between compatible terminals, and hybrid feeder–train–distribution chains. Reject invalid paths and show unknown-capacity options separately. Count new belt tiles, stations, track, signals and handling equipment once per shared build. Price marginal use of approved capacity only when evidenced. Include routed distance, utilization, transfer complexity, dispatch burden and expansion clearance. Keep uncalibrated burdens visible separately from construction units. Report alternatives when preferences change the winner. A longer existing connection may beat a new short one. No universal distance cutoff follows from these fixtures.

## Construction and migration gates

Export only checked new groups with stable ID remapping, valid directions, wires, anchors and dependency references. Omit spares, captured assets and unrelated proposals. A separately placeable group can carry open supply prerequisites. A broken internal dependency prevents export of that group. Preserve the original Construction v1 and blueprint contracts through adapters. Keep review metadata alongside them.

First validate the narrow transfer slice. Later, with approval, replace release text extraction with versioned pure entry points one engine at a time. Require identical port transforms, reservation decisions, journeys, signals and exported entities on pinned replays before switching. Keep the old adapter for rollback until parity. Package clean assets and local runtimes behind one launcher only after a clean offline fixture test without sibling directories. Reconsider runtime consolidation using measured startup, serialization and maintenance costs.

Future import reconciliation must distinguish planned, ghosted and built entities against a fresh capture. Any Bridge action remains separately authorized on an isolated copy with preflight, explicit selection, confirmation and reload verification. Construction approval never implies deployment permission or sustained operation.

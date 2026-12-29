# Factorio Factory Master Plan

**Version:** 0.1.0 | **Date:** 2026-12-27 | **Status:** Forward-looking design specification

## 1. Purpose and authority

Develop a practical, adaptive factory planning assistant for Factorio: Space Age, beginning with a reliable railway optimizer and progressively integrating station, production district and factory planning. Improve the player's actual factory without automating away creative gameplay.

This specification consolidates the December 26–27 design discussions. It is a reference for future work, not an implementation authorization or a replacement for MASTER.md (current release status) or PROTOTYPE_HANDOFF.md (development strategy). Preserve the earlier Station & Factory Architecture specification where available; reconcile any conflicts before implementation. Current routing reliability work remains the immediate priority.

## 2. Standing engineering principles

- Adaptive and hybrid solutions are preferred over rigid or fully autonomous alternatives. Use this as the default for routine decisions rather than repeatedly asking the user to select adaptive options.
- Assisted planning is the default: propose, allow adjustment, approve, then preserve. Support manual and automatic modes where useful, independently for different subsystems.
- Standardize infrastructure and interfaces, not production district sizes or player creativity.
- Protect existing and approved infrastructure by default. Optional redevelopment may propose demolition or reconstruction, with estimated costs and benefits; never apply without explicit approval.
- Plan for growth, but build only what is needed or explicitly approved.
- Prototype first: reuse working code, perform focused tests, preserve rollback, and prioritize playable results over exhaustive architectural work.
- Admit features only when they solve a real problem, are useful to the player, preserve creative control, have no simpler adequate alternative, and are needed at the current milestone.

## 3. Railway planning

### 3.1 Network and geometry

Use adaptive hybrid topology with a strong preference for continuous shared backbones, short branches and straight mainlines. Permit direct connections, loops, bypasses and secondary corridors when their benefits justify their construction. Share infrastructure across resource types and unloading districts; distinguish strategic overlap from legal physical reuse and actual directed connectivity.

Retain modern ground rails, dual-track right-hand traffic, 6-tile cardinal spacing and 4√2 diagonal spacing. Preserve exact rail geometry, reciprocal connectivity, clearance, terrain protections, dataset isolation and approved infrastructure. No legacy/elevated rails or landfill unless separately approved. Trees and rocks may be cleared without routing penalty; record clearance. Cliffs remain configurable, avoided by default. Preserve the 1–4 forward train default; forward 2–4 is a future primary profile requiring measurement. Opposed 2–2 is a specialized alternative.

### 3.2 User-selectable planning controls

| Control | Options | Preferred default |
|---|---|---|
| Topology | Direct, backbone-first, adaptive hybrid | Adaptive hybrid, strong backbone preference |
| Planning horizon | Current demand, balanced expansion, future-oriented | Balanced expansion (proposed default) |
| Future corridors | Reserve, selectively construct | Reserve; user promotes selected corridors to construction |
| Hierarchy | Manual, assisted, automatic | Assisted |
| Layout | Organic, city-block, hybrid | Context-dependent; city-block for megabases |

Future reservations should be visually distinct from buildable/exported rails. Do not export reserved-only corridors. Exact weighting controls and UI details are deferred.

### 3.3 Capacity and hierarchy

Two tracks are the standard, including substantial megabases. Reserve extra width selectively on important corridors rather than routinely constructing four tracks. SPM alone does not determine rail capacity. Prefer station throughput, signaling/junction improvements, appropriate train lengths and bypasses before four-track upgrades. Four-track construction is deferred until demonstrated demand warrants it.

Classify corridors as primary mainlines (long-distance, straight, shared, limited interruptions), secondary corridors (district distribution), and local station branches (access and maneuvering). The optimizer proposes hierarchy; the player may edit, approve and lock it. Keep station queues and maneuvering away from mainlines where practical.

## 4. City-block and production district planning

Support organic layouts for developing factories and structured city-block layouts for megabases. A hybrid industrial core with terrain-adaptive external mining railways is preferred where appropriate.

Use a uniform modular base grid with variable production districts occupying one or more contiguous cells. Internal rail boundaries may be omitted when unnecessary. Exact base-cell dimensions remain undecided pending station geometry and train profile validation. Do not assume illustrative 96, 128 or 192 tile examples are certified designs.

Use an adaptive intersection grid: favor T-junctions, use four-way intersections where major corridors justify them, and omit unnecessary connections. The grid defines potential corridors, not mandatory track placement. Evaluate redundancy for travel distance, congestion and expansion benefits rather than redundancy alone.

## 5. Stations and factory integration

Carry forward the earlier hybrid station/factory direction: dedicated material stations by default, fixed blueprints for standard cases combined with parametric modules, assisted placement with manual and automatic alternatives, and demand-driven modular capacity. Maintain stable district identity and expansion reservations. Preserve the previously discussed infrastructure classification and future circuit-controlled train limits; detailed contracts belong in the station architecture specification.

Ore unloading should feed a buffer and distribution layer, nearby modular smelting, then output distribution. Allow production districts to grow across grid cells. Avoid premature station, fluid, signaling or capacity redesign. Signaling and safe operation must be established before concurrent automatic train operation; geometric connectivity alone is insufficient.

## 6. Progressive master planning

Support a user-adjustable long-term science production target with incremental construction phases. Preserve an incremental mode for players without a fixed target. Derive material and machine requirements from recipes and relevant production settings (machine tiers, modules, productivity, quality, etc.) when the production engine is implemented. Reserve space and infrastructure for future growth, but construct only approved phases.

Re-import the evolving factory, compare actual construction with the plan, and recalculate unbuilt development while protecting existing and approved assets. The user can adjust targets, manually design districts, reject recommendations or approve redevelopment. Do not interpret a target such as 1,500 SPM as a fixed requirement or as proof of a particular railway capacity.

## 7. Factory data and diagnostics

Support two complementary export modes:

- Snapshot (default): terrain, resources, entities, recipes/configuration, logistics and rail infrastructure as available; no simulation advance required for a static capture.
- Observation (optional): collect production, inventory, utilization and train activity metrics over simulated time on a disposable save copy, without modifying the live save. Exact metrics, collection overhead and reliability require investigation. Illustrative profiles of 1, 5 and 30 simulated minutes plus custom intervals are proposals, not fixed requirements.

Distinguish installed/theoretical capacity from actual measured throughput. Diagnose supply, production, transportation, distribution, demand and power constraints with evidence and uncertainty. Start with simple, actionable diagnostics; do not require exhaustive telemetry or continuous monitoring.

Compact historical summaries, ranked improvement recommendations and mathematical benefit estimates are optional enhancements. Advanced traffic simulation and virtual testing of proposed factory changes are deferred until a concrete need is demonstrated.

## 8. Conceptual application boundaries

A future master planner may coordinate production planning, district placement, railway routing, production layout optimization and logistics/station planning. These are conceptual responsibilities, not a mandate to split repositories, rewrite working code or introduce a new framework. Integrate existing tools incrementally when useful.

## 9. Delivery priorities

| Milestone | Deliverable | Scope boundary |
|---|---|---|
| 1. Working railway optimizer | Reliable physical routes, shared networks, functional stations, signals and in-game blueprint validation | Current focus; resolve actual routing failures before adding unrelated features |
| 2. Expandable railway planner | Incremental expansion, corridor reservations, assisted hierarchy, infrastructure protection | No mandatory four-track system or comprehensive traffic simulation |
| 3. Modular factory planner | City-block grid, demand-driven districts, material requirements, manual placement controls | No mandatory full-factory automation |
| 4. Integrated factory optimizer | Railway and production planning with basic diagnostics | Optional features remain backlog items |

Every milestone should deliver something usable in Factorio. Fully autonomous factory design is out of scope. Historical dashboards, advanced simulations and virtual improvement testing are not prerequisites for a useful release.

## 10. Current checkpoint and resume guidance

The latest reviewed v0.12.1 reports show imported seed 2079941852 at 5/5 connected services, one component, six junctions and 142 shared rails; built-in seed 2538765433 at 4/6, three components, one junction and 53 shared rails. Built-in copper routes 64 and 67 remain blocked. No fresh Factorio runtime validation of v0.12.1 was reported; the prototype is unsignaled. These are reported results, not independent verification by this specification.

The proposed v0.12.2 task is routing reliability: investigate copper approaches, routing-order sensitivity, adaptive corridor recovery and component linking; preserve the imported success and geometry/terrain protections. Use focused tests and a browser smoke test, preserve rollback, update MASTER.md and stop for review. Check the latest local repository before assuming this task is still pending.

When resuming future work, read the current MASTER.md and PROTOTYPE_HANDOFF.md first, then this specification for relevant design constraints. Select only the next useful increment. Do not treat this entire document as an approved implementation backlog. Ask the user before higher-effort or allowance-consuming execution; keep routine discussion lightweight.

## 11. Deferred decisions and evidence limits

Exact grid dimensions, station layouts for forward 2–4 trains, numerical objective weights, traffic thresholds, production model details, observation metrics and durations, and future UI controls remain open. The diagrams and example production numbers from the design discussion were illustrative, not measured or certified. Earlier station architecture details are summarized from the available conversation context rather than independently reconciled against its complete separate document.

# GFOE - Current handoff

## Status - 2026-12-29 · v0.3 Pass 1 research
[Research](GFOE_V0.3_RESEARCH.md), [unified architecture](GFOE_UNIFIED_ARCHITECTURE.md) and [proposed implementation](GFOE_V0.3_IMPLEMENTATION_PLAN.md) are ready for Harry's review. Keep one local GFOE coordinator, the pinned adapters and bounded enumeration. Add scoped physical feedback for unloading belts only after approval.

- The [diagnostic](experimental/gfoe/probe_v03_results.json) found station-owned exclusions on both first tiles at all 16 default unloading outputs. Individual outer-grid walks reached 1/3 inlets on each default map and 3/3 on restricted user, with a 597-step copper minimum. No connector or delivery rate is verified.
- Two attempts with capacity feedback matched bounded joint choice on five synthetic cases. Plain retry missed the capped case. All 12 existing tests passed. Reproduce with `python -B -m experimental.gfoe.probe_v03` or append `--synthetic-only` without private fixtures.
- Stop for review of surface-only routing, review-only connectors and trial limits. Default cliff protection remains in force. No optimizer, capture or save changes.

## Previous checkpoint - v0.2
GFOE v0.2 physical integration is ready for review. The [report](GFOE_V0.2_REPORT.md) links all four local previews and the eight-case results. No stable optimizer or Factorio save was modified.

- Both Nauvis captures fitted two iron and one copper smelter modules at 720 and 900 modeled SPM. Each partial export has 1,044 entities. The catalog ceiling is 900 SPM.
- FRO v0.15.2 directed circuits and cleared-surface journeys match both pinned plans. Under default cliff protection, the selected ore circuits clear on `user`. Uranium service 81 crosses 12 cliff-hit rail pieces. On `imported`, services 8 and 27 cross seven and one respectively. Explicit cliff removal cleared both overlays in separate tests.
- A restricted 900 SPM search rejected four pairs against a station equipment envelope and fitted the fifth. A one-attempt run retained a copper-only review export. Twelve focused tests passed.
- Mining, belts, fuel, power, assembly and concurrent train operation remain unresolved. No verified delivery rate or deployment authorization. Stop here for Harry's review.

## Research baseline

- Two Nauvis fixtures: developed user map (seed 2538765433) and lightly built imported map (seed 2079941852).
- 28 cases: coordinated repair matched bounded enumeration on rate and cost in 24; greedy matched in 20. Six focused tests passed.
- Bounded enumeration is preferred at the current two-district scale. Transportation capacity and sustained production remain unverified; disconnected railway components are unresolved.

## Current implementation
Experimental prototype under experimental/gfoe/. Physical integration uses Python 3.11, Node 22 and the pinned offline railway and smelter releases in the neighboring FRO directory. Keep local fixtures and previews private.

Test: python -B -m unittest experimental.gfoe.test_integration experimental.gfoe.test_gfoe
Physical replay: python -B -m experimental.gfoe.experiments --out repeat-v02
Benchmark: python -B -m experimental.gfoe benchmark --out repeat.json

## Reference documents
- GFOE_ARCHITECTURE.md
- GFOE_MATHEMATICAL_MODEL.md
- GFOE_RESEARCH_REPORT.md
- GFOE_ROADMAP.md
- experimental/gfoe/results.json
- GFOE_CHECKPOINT.md (historical extraction checkpoint)
- FACTORY_MASTER_PLAN.md (broader vision, not active work order)

## Review boundary
Keep FRO and the smelter optimizer read-only. No v0.3 implementation, cliff removal or deployment is authorized by the research pass.

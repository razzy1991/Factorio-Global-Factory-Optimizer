# GFOE - Current handoff

## Status - 2026-12-29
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
Confirm the cliff policy and the scope of material transfer validation before another milestone. Keep FRO and the smelter optimizer read-only pending approval.

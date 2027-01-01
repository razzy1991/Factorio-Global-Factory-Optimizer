# GFOE - Current handoff
## Current checkpoint · Saved annotation revisions

[Draft PR #52](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/52) from `9d9e176`. Code checked at `874186a`. [Backend contract](experimental/gfoe/API.md#blueprint-library-v01) · [Picker and replay](experimental/gui/README.md#blueprints-that-count-toward-production).

- `GET /api/blueprints/{id}/{ref}/annotations` lists saved keys newest first for the exact source copy. The server checks each against active game data using the placed production rules. Stale or blocked revisions have `usable:false` and null product and rate. The GUI can use this for a picker.
- Select a placed blueprint and open **Saved revision**. Choose the product and rate or paste a key. **Original settings** clears the revision. Replan to apply. The HTTP handler now sends valid JSON for an empty list.
- Passed 37 focused Python tests and 266 GUI tests. Chrome with the running app, stand-in banks and a disposable library exercised loading, empty results, a simulated failure, retry, disabled rows, manual entry, selection, clearing, replan, belts, copies and save/reopen. The iron revision cut new production by 75/min. Private inputs and Factorio were outside this check. Harry to review.

## Previous checkpoint · Blueprints count toward production in the GUI

[Merged PR #51](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/51) from `73c478d`. Code checked at `d05aa81`. [Use, limits and replay](experimental/gui/README.md#blueprints-that-count-toward-production) · [Counted](experimental/gui/screenshots/production-counted.png) · [Belt to a district](experimental/gui/screenshots/production-belt.png)

- Generate and Replan send placed `blueprints`. The page shows each one's rate and needs, or why it reserves space only. Only `experimental/gui/` changed.
- A saved annotation key can be pasted per blueprint. Belts connect to the verified ports it names.
- Other edits and reopened saves keep counting exactly what the plan counted. Saves gain optional `annotation` and `counted_blueprints` fields. Older saves still open with the same plan.

**Verified.** 265 GUI tests, 7 of them new. A new Chrome check uses the live engine's own reports on synthetic data: one annotated two-furnace column cuts new iron plate production by 75/min and two by 150, with ore use unchanged. A hand-drawn belt connects its verified output to a district. The six existing browser checks pass, two with updated expectations.

**Not verified.** Advanced circuit blueprints in the page, private maps and blueprints, sustained delivery, or anything in Factorio. Python is unchanged and left to CI. Keys must come from the annotation CLI, because no route lists them.

## Previous checkpoint · Manual belt placement (PR 2 of 2)

[Merged PR #50](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/50) from `339c531`. Code checked at `4898021`. [Use, keys, limits and replay](experimental/gui/README.md#draw-belts-by-hand) · [District to blueprint](experimental/gui/screenshots/manual-blueprint.png) · [Statuses](experimental/gui/screenshots/manual-diagnostics.png)

- Basic, fast and express belts with underground pairs can be drawn, selected, changed and deleted on the map. Only `experimental/gui/` changed.
- Planning and automatic routing never change them. Routes avoid or cross them, skip links they already serve and may continue an open end that carries a needed item.
- Factory health tells disconnected, wrong-way, incompatible, illegal and capacity-limited belts apart. Connection follows tiles and directions, never distance.
- Saves with belts use `gfoe-planner/0.5`. Older saves still open.

**Verified.** 258 GUI tests, 31 of them new. A new Chrome check with the live engine on synthetic data covers all ten acceptance cases. The existing diagnostics, belt, placement, library and management checks still pass. The port reader also accepted real reports from #49 at `0e8f3f3` in all four orientations.

**Not verified.** The browser check adds its blueprint port report itself, because `main` has none. **Hand-drawn belts cannot connect to blueprints in normal use until the GUI sends `blueprints`.** #49 has merged, with `main` merged in at `7ff6bd1`. No private maps or blueprints, touch input, sustained delivery or in-game check. Python tests were left to CI, as no Python changed.

## Previous checkpoint · Blueprint Production Integration v0.1

[Merged PR #49](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/49) from `339c531`. Code checked at `12e8ed5`. [Placement and port contract, example and replay](experimental/gfoe/API.md#blueprint-production-integration-v01).

- Send the planner save's `blueprints` array to `/api/engine/plan`. Keep `options.reserved` for independent reservations. Select a saved annotation key on each instance that needs one. The engine rechecks the local copy and game data. Missing or incompatible entries reserve space with a reason.
- At 150 iron plates/min, zero, one and two annotated electric columns need eight, four and zero new stone furnaces. Iron ore stays at 150/min. Two productive furnaces in the snapshot test make 72 plates from 60 ore/min. With an ore limit of 90/min the same target reaches 102/min.
- The response includes world belt positions and normals, material, capacity and annotation status. Candidates need confirmation. The current GUI sends only rectangles. Claude can use the documented contract when wiring the planner and belt tools.
- Passed 332 Python tests including 10 placement regressions in 64.6 seconds. All eight generated engine fixtures matched the committed bytes. Synthetic endpoint runs took about 10 ms each on the 128² example. Private inputs, Windows launcher, GUI and Factorio were outside this run.
- Ready electric iron and copper columns and advanced circuit assemblers are supported. Snapshot data enables supported modules. Power, connections and sustained output remain unverified.

## Previous checkpoint · Factory Diagnostics Overlay v0.1

[Merged PR #48](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/48) from `9bf403e`. Code checked at `1d247f2`. [Use, screenshots and replay](experimental/gui/README.md#factory-diagnostics-v01).

- Factory health locates districts, belt links and placement failures. The six placed reference districts meet modeled targets. Basic belts connect 1,800 of 2,250/min, with one 450 copper plate/min gap affecting two districts. Fast belts connect all 2,250/min. Results use the existing engine and router.
- 214 GUI and 309 Python tests passed. 16 Python tests skipped. Chromium 156 passed diagnostics, workspace, management, belt and temporary Blueprint Library checks. A temporary combined GUI with #47 at `8ae92dc` also passed its placement check. Screenshots use synthetic terrain and stand-in banks.
- Production assumes construction. Connectivity covers proposed internal links. No private map, pinned bank, sustained delivery or in-game check. Rejected sites use backend messages and districts without coordinates can only be listed.

## Previous checkpoint · Manual blueprint placement (PR 1 of 2)

[Merged PR #47](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/47) from `e11edbc`. [Use, keys, limits and replay](experimental/gui/README.md#place-blueprints-by-hand) · [Beside a factory](experimental/gui/screenshots/placement.png) · [Estimated footprint](experimental/gui/screenshots/placement-estimated.png)

- Blueprint Library entries can be placed, dragged, turned in four directions, copied and deleted on the planner map. They are space only. Only `experimental/gui/` changed.
- Each rectangle goes to the planner and router as `options.reserved`. The backend adds reserved areas to managed plans for good, so the page keeps its own out of the saved management state. A moved or deleted blueprint frees its old ground.
- Refusals mirror the planner's rules. On the synthetic map they agree with the routing grid on every sampled rectangle, with and without cliff consent.

**Verified.** 220 GUI tests on Harry's PC, 13 of them new. A new Chrome check with the live engine, stand-in banks and synthetic blueprints covers placing before and after a plan, refusals, dropped and rerouted belts, all keys, drag, undo, managed edits, save, reopen, a missing blueprint and an older save. The same targets gave identical production with and without a blueprint. The existing library, management and belt checks still pass.

**Not verified.** Harry's private blueprints and maps, touch input, and anything in Factorio. Estimated footprints can be wrong. No buildability, power or connection is checked.

## Previous checkpoint · Blueprint annotations

[Merged PR #46](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/46) from `e11edbc`. Code checked at `fa87e66`. [CLI, Python API and Factorio replay](experimental/gfoe/intelligence/README.md#blueprint-annotations).

- Save local revisions by blueprint ID, source copy, analysis schema, prototypes hash and notes. Pass saved keys explicitly to the planner. It reanalyzes the original against the plan's game data and uses importer geometry for matching `blueprint-backed` districts.
- One plain electric plate column and one plain advanced circuit module are supported. The latter needs declared external plastic supply. One whole module must fit the district. Managed edits, hand placement and construction approval remain outside this path.
- Synthetic CLI replay preserved both decoded originals. Two furnaces modeled 75 iron plates/min. Six assembling machine 2s modeled 45 advanced circuits/min. Doubling the recipe time in a synthetic snapshot reduced that to 22.5/min. The GUI validator accepted the opted-in plan. All eight ordinary engine fixtures matched.
- Across runs, 329 Python tests passed and 16 skipped for absent private maps, captures or pinned catalogs. The rerun with pinned jsonschema and Windows CIM access passed all 48 affected tests. All 207 GUI tests passed.
- Harry confirmed both synthetic blueprints, `electric-iron` and `advanced-circuit`, worked as intended in Factorio. The rates above are modeled.

## Previous checkpoint · Blueprint Intelligence v0.1

[PR #45](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/45) from `2d43935`, with `main` merged at `85e2aa5` (#44). [Contract, results, limits and next step](experimental/gfoe/intelligence/README.md).

- A separate engine module reads one normalized blueprint and reports its purpose, installed rates, candidate ports, internal belt findings and readiness for the production catalog. It imports, stores, registers and places nothing. Existing code is unchanged.
- Module and beacon effects, left open by the Rate Calculator extraction, now match nine machines measured in Factorio 2.1.23.
- The checked schematic layouts give back their own ports in both orientations, their machine ceilings, and the known 180 circuits/min and 900 cable/min limits.
- Both private libraries ran locally, 1,402 entries without a failure, also through the importer in #44 at `4c7b795`. None is ready alone, 50 need annotations and 118 are partial. Of 18 smelting and circuit modules annotated by hand, 14 became ready.
- Passed 324 Python and 207 GUI tests on Harry's PC after merging `main`. 12 more Python tests were skipped without private inputs. The 40 new tests run in the `fresh-clone` CI job. No imported blueprint was built or run in Factorio.

Harry approved the merge. No independent Codex review was recorded. Integration with the importer is a separate step.

## Previous checkpoint · Blueprint Catalog Importer v0.1

[Merged PR #44](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/44) from `2d43935` (merged #40–43). Code checked at `f302267`. [Import, storage and engine read contract](experimental/gfoe/BLUEPRINTS.md) · [Browser](experimental/gui/screenshots/library-assembly.png) · [Geometry warnings](experimental/gui/screenshots/library-footprints.png).

- Open **Blueprint Library** with the local backend running. Imported copies persist separately from planner layouts and saved plans. The library groups duplicates by content and retains source-specific originals.
- Passed 296 Python and 207 GUI tests across runs. The 11 Windows launcher tests needed CIM access. Six physical checks used temporary LF copies matching both pinned release hashes. Chrome 159 exercised file and paste imports, filtering, navigation, zoom, pan, export and reload. Screenshots are synthetic.
- Both private books were tested locally, including a decoded comparison of every exported original. No private inputs or imported catalog records are included. Unknown sizes use marked 1×1 estimates. No in-game, placement, collision or production verification.

## Previous checkpoint · Cable beside circuits (v0.3b)

Follows v0.3a on `claude/district-count-v03b`. [Rule](experimental/gfoe/PRODUCTION_LAYOUTS.md#cable-beside-circuits) · [Results](experimental/gui/README.md#results-against-earlier-versions).

- Large plans moved cable into its own districts, which left every circuit district without ports. The planner now keeps cable beside its circuits whenever the paired module fits.
- 18,000 iron plates and 9,000 circuits/min need 55 districts instead of 85. Fast belts connect 22,500 of 22,500/min on the synthetic map. The search limit was reached, so this does not extend to larger plans.
- Of 144 single-product plans 7 changed, all with fewer districts and less flow without ports, and up to 1.4% more machines. Fixtures changed only in one stated reason.
- Passed 279 Python tests, 16 of them skipped without private inputs, and 204 GUI tests. No API, layout size or save format change. Large unlocked plans regenerate with different districts. **Not run with the pinned bank catalog, private maps or in Factorio.**

Independent Codex review, then Harry.

## Previous checkpoint · Belt routing v0.3a

[Draft PR #42](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/42) from `5ee6abe` (merged #40) and the design in #41. [Rules, limits, comparison and replay](experimental/gui/README.md#belt-routing-v03a).

- One output can feed several districts or entries through splitters, and routes keep every linked port's exit clear. [One bank feeding two circuit districts](experimental/gui/screenshots/belt-branch.png).
- Fast belts connect 11,250 of 11,250/min with 28 districts, up from 8,550, and 6,750 of 49,500 with 85, up from 2,250. The other 36,000 with ports missing goes to circuit districts without any port, a planner matter for v0.3b. The reference stays at 2,250 of 2,250.
- Even splitters would starve districts with unequal rates, so the report and entities name each splitter's priority side.
- Passed 204 GUI tests, 3,000 random networks, the live belt check with a doubled plan and the live 3C.2 management check, all on synthetic maps with stand-in or schematic banks. **Not run with the pinned bank catalog or private maps. No in-game check.** No API, engine, planner or save change.

Independent Codex review, then Harry.

## Previous checkpoint · Interactive Factory Expansion (3C.2)

[Draft PR #40](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/40) from `fb313fc` (merged #38 and #39). Code checked at `84c02a5`. [Workspace instructions and browser replay](experimental/gui/README.md#interactive-factory-expansion-3c2).

- The reference factory held the original locked iron site while two 900/min explicit districts replaced automatic capacity. Duplicating circuits created 900/min surplus and raised iron and copper ore needs from 2,700 and 1,350/min to 3,600 and 2,700. Removing the copy restored the prior rates. [Production balance](experimental/gui/screenshots/management-surplus.png).
- Chromium exercised site movement, rotation, route regeneration, history, save and reopen, stale-response rejection, HTTP 400, HTTP 422 and partial placement. [Route report](experimental/gui/screenshots/management-routes.png), [supply deficits](experimental/gui/screenshots/management-shortages.png) and [partial plan](experimental/gui/screenshots/management-partial.png).
- All eight shared engine fixture files regenerated byte-identical. Passed 195 GUI and 222 Python tests. Fourteen Python tests skipped for absent private maps, pinned banks or Windows PowerShell. The actual backend used schematic banks in the browser. They lack routable ports. The separate existing belt regression connected 2,250/min with synthetic bank ports.
- Managed saves use 0.3 and the older formats still open. The API adds a way to release fixed positions and search again, with declared guards kept. Production reconciliation and route search use the existing engines.

Stop for Harry's review.

## Previous checkpoint · Manual district management 3C.1 backend (merged #39)

[PR #39](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/39) from `4bc9b13` (merged #37). Code checked at `b3367ff`. [API and replay](experimental/gfoe/API.md#manual-district-management-3c1).

- The synthetic 1,800 plate and 900 circuit/min net plan held iron-plate-1 across two additions, duplication and removal. Each 900/min addition replaced automatic work. Copying the circuit district raised iron and copper ore from 2,700 and 1,350/min to 3,600 and 2,700. Removal restored both. All five plans placed completely.
- 196 tests passed including 12 focused tests. Four skipped for absent private maps and pinned banks. The existing GUI schema and belt allocation reader accepted all five responses. No construction or sustained delivery check.
- [Claude confirmed the existing contract](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/38#issuecomment-8258120206). Unequal circuit districts at 900, 450 and 90/min used five, three and one modules with final utilization of 100%, 50% and 50%. The GUI allocation reader reported 450, 225 and 45/min at half copper supply using one product-wide factor. No routing or GUI changes.

## Previous checkpoint · Belt routing v0.2b (merged #38)

[PR #38](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/38) from `4bc9b13` (merged #37). Code checked at `7cb1b49`. [Rules, limits, comparison and replay](experimental/gui/README.md#belt-routing-v03a).

- Reference target met. Fast belts connect 2,250 of 2,250/min. [Two copper banks merge through one splitter](experimental/gui/screenshots/belt-splitter.png). Basic belts still connect 1,800, and [the report explains the other 450](experimental/gui/screenshots/belt-tiers.png) as belt capacity that fast resolves. Express also connects 2,250.
- One logistics tier, fast by default, covers routes, tunnels, splitters, schematic module belts and bridges. Checked banks keep basic belts, 900/min per port. `policy.belt`, the planner's own unit, stays basic. District sizes, identities, locks and saves do not depend on the tier.
- Unmet throughput is split into belt capacity, unchanged basic belts, module capacity, ports, blocked ground, search limit and supply. Only belt capacity gets a tier recommendation, taken from a complete routing in that tier.
- 28 districts went from 7,200 to 8,100 (basic) and 8,550 (fast) of 11,250. 85 districts stay at 2,250 of 49,500, mostly for missing ports. Routing the reference takes about 100 ms in Node, up from 26. The page kept its frame rate while the largest plan routed.
- Passed 189 GUI tests, 264 Python tests (16 skipped without private inputs) and 20,000 random merge maps. The three live Chromium checks ran in a cloud container with stand-in bank drawings. **Not repeated with the pinned bank catalog or private maps.**
- Splitters only merge. No split outputs, second feed points, route export or in-game check. No shared contract changed.

**In-game status.** Harry confirmed that the earlier plate bank test in Factorio was completed. No measurements were recorded here. It covers that one bank. Newer layouts, bridges, routes and splitters are not validated in the game.

## Previous checkpoint · Belt routing v0.2a (merged #37)

[PR #37](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/37) from `01913f6` (merged #36). Code checked at `83b2a39`. [Comparison](experimental/gui/README.md#results-against-earlier-versions).

- Reference target met. 1,800 of 2,250/min connect (iron 900, copper 900), up from 270. The other 450 copper is reported as needing a merge. [Two routes](experimental/gui/screenshots/belt-routes.png), [one tunnel](experimental/gui/screenshots/belt-crossing.png), [24 bridge belts](experimental/gui/screenshots/belt-bridges.png). No constraint was relaxed.
- By step: joined modules 900, route order 1,800 with 438 belts, tunnels 1,800 with 309. The v0.1 cap of 24,000 steps per search was too low for the surface-only result. It is now 60,000, and 240,000 for a whole proposal.
- Routing takes 21 ms on the reference and about 0.5 s on an 85-district synthetic map, where it hits the search limit and says so. It runs in a worker, and the longest frame there was 7.1 ms.
- Passed 171 GUI tests, 289 Python tests (11 skipped, 9 of them for a missing jsonschema) and, in a separate Python that has it, all 24 game-data and catalog tests. All ran on Harry's PC with the pinned bank catalog and private maps. The three live Chrome checks passed on synthetic maps. The default and `--spatial` checks timed out once while a stress test ran beside them, then passed alone.
- A seeded stress run outside the repo routed about 49,000 random maps and found no broken pairing, overlap or protected tile.
- No splitters, merging, route export or in-game check. Nothing here shows sustained delivery.

v0.2b followed above.

## Previous checkpoint · Belt routing v0.1 (merged #36)

[PR #36](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/36) from `1521472` including merged #29. Code checked at `3d4a1b7`. [Comparison](experimental/gui/README.md#results-against-earlier-versions).

- Chrome 159, synthetic 1,800 iron plates and 900 circuits/min net. One 127-tile route in 4.2 ms. One exposed module connects 270 copper plates/min on a nominal 900/min belt. Across three internal links, 1,080 copper and 900 iron plates/min remain unmet. [The second copper bank lacks a free input and the iron approach is blocked](experimental/gui/screenshots/belt-failure.png).
- Clean archive with pinned bank catalog. Passed 206 planner/district, 24 game-data/catalog, 8 Windows launcher and 145 GUI tests. Skipped 14 private-map tests. The targeted live check used ports 8865/8866 because another workspace used the defaults.
- Bounded, ordered surface proposals only. No splitting, merging, underground crossing, route export or in-game verification. The existing production result is independent of connected throughput.

## Previous checkpoint · Spatial production layout integration (3B.2 merged)

[PR #29](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/29) from `3f0f1ce` (merged #24–28). Code checked at `eecc11c`. [Replay](experimental/gui/README.md#verify-3b2) · [Layout accounting](experimental/gfoe/PRODUCTION_LAYOUTS.md).

- The synthetic 1,800 iron plate and 900 circuit net plan placed all six districts. [Five paired modules](experimental/gui/screenshots/spatial-repeats.png) install 1,350 circuits/min nominal, with 450 surplus and 900 achievable after cable. [Machine mismatch](experimental/gui/screenshots/spatial-fallback.png) retained estimated rows. Screenshots predate the header bump. One local engine call each took 135 ms before and 143 ms after, excluding map file loading and GUI.
- Whole repeats, growth, access and ports turn together. Checked banks retain priority. Saved format 0.2 is unchanged. A changed locked footprint rejects replay. Unsupported recipes stay outside production and export. No in-game, routing or sustained throughput verification.
- Clean archive plus pinned bank catalog. 180 planner/district, 135 GUI, 8 Windows launcher and 10 game-data tests passed. The game-data module alone was retried with local jsonschema. 14 private-map tests skipped.

3C followed in the checkpoints above.

## Previous checkpoint · Production-driven factory workspace (3B.1 merged)

[PR #27](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/27) from `f4c3149` (merged #24–26). Code verified at `0a25d0a`. [Start](experimental/gui/README.md#run) · [Replay and timings](experimental/gui/README.md#verify-3b1) · [Workspace](experimental/gui/screenshots/workspace.png) · [Held site rejection](experimental/gui/screenshots/workspace-lock.png).

- Live catalog and engine planning, repeated districts, net/gross goals, supply, idle capacity, gaps, installed and placed capacity. The inspector reads twelve independent schematic examples. No planner or export algorithm changes.
- Sessions use `gfoe-planner/0.2`. Old IDs cannot safely map to repeated sites. Opening 0.1 checks the map and asks before restoring inputs without old sites, locks or source overrides. Replans hold manual and locked sites and report rejected IDs.
- Passed 189 planner/district, 134 GUI, 10 game-data and 8 Windows launcher tests. Physical checks used temporary LF copies with verified pinned hashes because the local Smelter release has CRLF. The pinned blueprint catalog was available.
- External headless Chrome with both live services placed the six reference districts on the sample and both private maps. Synthetic checks exercised edits, lock rejection, recovery, real 0.2 downloads, a synthesized 0.1 save, incomplete and infeasible results. Median HTTP/render times in ms were 497/7 for 6 districts, 2,052/13 for 28 and 3,061/50 for 200. Pan and zoom p95 was 7.0 ms in these runs.
- No Factorio import, construction, connection or sustained delivery checks. Construction-ready covers pinned bank geometry, ports and wiring. Achievable rates ignore upstream placement failures. Only synthetic screenshots are included.

Spatial catalog integration followed in 3B.2 above.

## Previous checkpoint · Production-Driven Planning Engine (Milestone 3A merged)

[PR #24 (merged)](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/24) from `ac17368` (merged #23). Code verified at `8d1391b`. [Design, performance, limits and frontend handoff](GFOE_PRODUCTION_ENGINE.md) · [API](experimental/gfoe/API.md#post-apiengineplan).

- `POST /api/engine/plan` turns net or gross targets into upstream production, as many districts as demand needs, catalog layouts and sites. It lists shortfalls, unsupported products, missing layouts, unplaced districts and unmodeled fuel, power, mining and transport. `GET /api/catalog` feeds a target picker.
- Reference scenario matches the approved figures: 2,700 iron plates/min gross in three 900/min banks, 1,350 copper, 2,700 cable, 900 circuits. All 6 districts placed on the synthetic maps and on both private captures. The private placements had no protected conflicts or overlaps.
- `/api/plan` returned byte-identical results to `ac17368` on 17 synthetic cases. The page still uses it, and saved plans are unaffected.
- 185 planner and district tests (42 new), 8 launcher tests, 10 game-data tests and 128 GUI tests passed on Harry's PC. A fresh clone without private inputs passed with 16 skips. Engine calls took 0.2 to 0.6 s on typical synthetic maps and 2.8 s at the 200-district limit.
- No Factorio check. Construction-ready means the pinned bank passed its geometry, port and wiring checks. Everything outside stone-furnace banks is a schematic estimate.

The interface followed in 3B.1 above.

## Separate checkpoint · Production layout catalog (merged)

[PR #25 (merged)](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/25) from `ac17368`, verified at `421b104`. [Gallery, checks and deferred integration](experimental/gfoe/PRODUCTION_LAYOUTS.md).

- Twelve schematic modules reuse preview rows and add explicit ports, recipe ceilings and repeat offsets. Advanced circuits and processing units are preview-only. Milestone 3A and existing export paths are unchanged.
- 86 focused Python tests and two GUI entity tests passed. Geometry checked at 0° and 90°. Chrome rendered the synthetic gallery. No map placement, Factorio construction or throughput verification.
- The engine does not use these modules yet. Any integration needs separate approval in a fresh session.

## Previous checkpoint · Application Usability & Planning Workflow (Milestone 2.1 merged)

[Draft PR #23](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/23) from `ad50280` (merged #22). Code verified at `921032a`. [Start and use](experimental/gui/README.md#run) · [Restored session](experimental/gui/screenshots/session-restored.jpg).

- `Start-GFOE.ps1` checks Python and ports, starts both services, waits for each to answer, opens the default browser and stops only what it started. The header shows milestone, commit, branch, mode and backend status, rechecked every ten seconds.
- Save, locks, single-step drags and rejection messages already existed. Added redo, keyboard shortcuts, named history steps and no history entry for a drag under one tile. Saved plans stay `gfoe-planner/0.1`. Damaged, newer or wrong-map files name the problem and change nothing. Reordered JSON keys no longer cause a refusal.
- 143 planner and district tests, 8 launcher tests, 10 game-data tests and 127 GUI tests passed on Harry's PC. The launcher ran under Windows PowerShell 5.1, including Ctrl+C and a path with spaces and brackets.
- Claude's built-in Chromium browser against the live services on the synthetic planner map: generate, drag, rotate, undo and redo both, reject a drop on rails, lock, replan at a new headroom, save, reload and restore. The restored file was rebuilt from the saved JSON because the pane's save dialog is not scriptable. The launcher opened the page in the external browser, but the editing steps were not repeated there. No private map or Factorio check this time.
- Known limitation: Harry found that entity rendering, moving and rotating did not work correctly in ChatGPT's internal browser, while external Chrome worked. Cause unverified, not investigated.

## Previous checkpoint · Entity-Based Factory Preview (Milestone 2 merged)

[Draft PR #22](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/22) from `66bd659` (merged #21). Code verified at `bff9894`. [Start, screenshots and local export](experimental/gui/README.md#entity-preview) · [API](experimental/gfoe/API.md).

- Entity view adds catalog positions and schematic rows within the existing site and growth envelopes. Missing or changed local banks fall back to schematics. Only the original #0 bank passes the separate plate export path. The downloaded report and saved decisions are not construction exports.
- Chrome against both live loopback servers showed two 348-entity banks at 900 iron and copper plates/min each, cable and circuits, both sciences and a construction mall. Switched views, dragged a bank inland, rotated it, undid the turn and reopened its saved lock. A turn too close to the map edge was rejected by the backend. The developed private map placed 3/3 at 60/min each science with steel furnaces and zero growth.
- 140 planner and district tests including both private maps, 10 game-data tests and 110 GUI tests passed. Physical checks used a hash-matched temporary LF copy of the pinned Smelter release. The locally exported string decoded identically to the original bank. Only synthetic screenshots committed.
- Validation covers module geometry, belt ports and pole wiring. Factorio import, construction, connections and sustained production are untested. No new construction catalog entries. Stop for Harry’s review. Start Milestone 3 only after separate approval in a fresh session.

## Previous checkpoint · Practical Factory Planner v0.1 (Milestone 1 merged)

[Draft PR #21](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/21) from `5af83cb` (merged #20), verified at `1afa289`. [Start and use the planner](experimental/gui/README.md) · [Selected source](experimental/gui/screenshots/planner-source.png) · [Rejected overlap](experimental/gui/screenshots/planner-rejected.png) · [Reopened lock](experimental/gui/screenshots/planner-reopened.png). The [three-milestone roadmap](GFOE_OVERHAUL_ROADMAP.md) replaces the remaining V2 schedule. Prior steps below retain their historical instructions.

- Recovery improved `chambers` from 1/2 to 2/2. Holding the original greedy site leaves a usable 1/2. At 60/min each automation and logistic science with default GUI settings, the synthetic and developed maps both fit 3/3. These three automatic cases had zero protected conflicts and zero overlaps. Single local planning calls with inputs loaded took 3, 110 and 1,197 ms respectively.
- Chrome exercised generation, drag, rotation, undo and repeat, overlap rejection, lock and replan, map ore override and replan, unlock, undo, save and reopen on both maps. Saved decisions matched on re-export. Synthetic checks also rejected a different map and incompatible request and verified explicit repositioning. Browser loopback timed out, so the harness served local files and routed API bodies to Python `dispatch`. HTTP tests ran separately.
- Passed 137 planner and district tests including both private maps, 10 game-data tests and 108 GUI tests. As in #20 the physical checks used a temporary LF copy matching the pinned Smelter release hash. No private artifacts committed.
- Single matching stone banks use catalog bounds plus four tiles per side. Other layouts remain estimates. Full map rechecks on edits can take seconds. Saved maps must match the original export text. No Factorio construction, routing or delivery verification. Earlier optimization gaps remain outside scope.

Stop for Harry's review. After merge and separate approval, start Milestone 2 in a fresh session with one existing validated plate bank export and early Factorio construction test.

## Previous checkpoint · Site refinement and rotation (Step 3a merged)

[Draft PR #20](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/20) from `6f182ba` (merged #19 and #18), verified at `e55f11a`. [Comparison, screenshots and replay](GFOE_SITE_REFINEMENT.md). The preview now shows 0° or 90° and refines legal sites around ore and linked districts. All Step 3a targets pass. `turned` fits 1/1, sampling gaps are 0% at 256², 1024² and 4096², and all four proximity failures clear.

- All marks pass on 11/12, up from 4/12. No overlaps, 22/22 correct ore links. Circuits still exceed 59,539 at 71,629. `chambers` stays partial. Seven growth failures and the `protected` padding failure remain.
- Synthetic median/p95 rose from 39/70 to 65/216 ms. Both private maps fit 4/4. Mapped haul rose 20.5% developed and 3.9% lightly built. Developed copy room grew from 2/4 to 4/4.
- Python 132 passed with a temporary hash-matched LF release and both private maps. GUI 102 passed. Chrome verified both orientations through the local Python dispatcher after loopback HTTP timed out. No Factorio verification.

Stop for Harry's review. Step 3b needs separate approval in a fresh session.

## Previous checkpoint · Output destinations (Step 2 merged)

[Draft PR #19](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/19) from `2ede171` (merged #18). [Results, screenshots and limitations](GFOE_OUTPUT_DESTINATIONS.md). Players mark, move or clear a delivery point per product. Unmarked groups start from their located ore, and the map origin is no longer used.

- Circuits follow mines moved 600 tiles exactly. Chain 80,179 against 333,988 before. **The 59,539 target is missed** until sites are reconsidered together (Step 3).
- Haul passes 8/12 (was 7), all marks 4/12 (was 3). **Growth fails 7/12 (was 5)**: `circuits`, `science` and `established` are new, `separate` is fixed. Step 3c limits movement.
- Mapped haul fell 36% on the developed private map and 34% on the lightly built one. No overlaps.
- Python 128 passed with both private maps, none skipped. Node 101 passed. Checked in a browser against the real backend. No Factorio verification.

Stop for Harry's review. Step 3a needs separate approval.

## Previous checkpoint · Free clearing (merged)

[Draft PR #18](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/18) from `141577940f0dc83615e7ef7786f866dad890072a` (merged #17). [Benchmarks, screenshots and limitations](GFOE_FREE_CLEARING.md). Tested `224a9ea`. Forest haul fell from 121,950.83 to 32,853.08 item-tiles/min. Both stability pairs pass. Live inspector showed 60 tree cells and zero after bare map replacement. Python 103 passed, 14 skipped for private inputs. Node 95 passed. No Factorio verification.

Haul passes 7/12, combined 3/12. Four proximity and five growth failures remain. Keep the protected padding failure until Step 5.

## Separate checkpoint · Game Intelligence Foundation (merged)

[PR #16](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/16) · [Exporter and verification](GAME_INTELLIGENCE.md). Factorio 2.1.23 exported 217 base and 662 Space Age recipes. All 12 planner recipes and six machine speeds matched. No planner integration.

## Previous checkpoint · Factory architecture V2 (merged)

[Draft PR #17](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/17) from `b300358e7d99626e77928fa9ebd9d79774e2ec6d` (merged #15). [Design](GFOE_ARCHITECTURE_V2.md) · [12 approved haul references](GFOE_ARCHITECTURE_V2.md#approved-haul-references) · [Roadmap and first milestone](GFOE_OVERHAUL_ROADMAP.md). Keep production and replace irreversible site choice with bounded local search. Harry approved the search direction, sequence and all 12 benchmarks. Enforce 125% per comparable case. Step 1 needs separate authorization after merge in a fresh Codex session.

Claude’s simulation found a known padding failure on `protected` until step 5. Step 3b timing targets await calibration. Step 8c covers validated partial blueprint export. Design only. At `6291afa`, Python 101 passed, 14 skipped for missing private inputs. GUI 94 passed. No application changes or Factorio verification. Stop for Harry's review before free clearing.

## Previous checkpoint - 2026-12-29 · Factory engineering research (merged)

[Draft PR #15](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/15) from `8ed3e34` (merged #14). Codex wrote the research and benchmarks. Claude reviewed them and, at Harry's request, fixed the [review findings](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/15#issuecomment-8203793063). [Spatial audit](GFOE_SPATIAL_AUDIT.md) · [Player research](FACTORIO_ENGINEERING_RESEARCH.md) · [Benchmarks and pass marks](GFOE_ENGINEERING_BENCHMARKS.md). Replay with `python -B -m experimental.gfoe.engineering.run`, `.probe` or `.gates`.

**Approved by Harry.** The [fix order](GFOE_SPATIAL_AUDIT.md#approved-fix-order) and the [pass marks](GFOE_ENGINEERING_BENCHMARKS.md#approved-pass-marks).

Of 20 synthetic cases, 12 give complete previews, one is partial and seven objectives are unsupported. The current planner meets the per-layout pass marks on 3 of the 12, and 5 of 12 move more than eight tiles at +50% demand. No behavior changes or in-game verification. All 115 Python tests, including both private maps, and 94 GUI tests passed locally. Stop for Harry's review.

## Previous checkpoint - 2026-12-29 · Ore patch targeting (merged)

[PR #14](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/14) from `5b3ff6a`, tested at `8868b7d`. Both 900/min plate cases failed on main and now put both smelters closer to their own ore. Replay with `python -B -m unittest experimental.gfoe.test_preview.OreTests`.

At 60/min each automation and logistic science, the first map improved from 187,466.05 to 105,001.88 item-tiles/min (43.99%). Both layouts use the same sum of link rate times Euclidean center distance, using the nearest matching patch for ore and excluding unmapped final targets. The [API notes](experimental/gfoe/API.md) describe provisional assignments and the one-minute stock screen. Mining throughput, delivery and in-game operation remain unverified.

All 107 Python tests passed with both private exports and a temporary LF copy of the pinned Smelter release. All 94 GUI tests passed. Stop for Harry's review.

## Previous checkpoint - 2026-12-29 · Graphical Preview 0.1 backend (merged)

[Draft PR #11](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/11) · [Backend report and replay](GFOE_GRAPHICAL_PREVIEW_V0.1_BACKEND_REPORT.md) · [Shared API](experimental/gfoe/API.md). Codex from `0467ca7`, verified at `ceb2b1d`. Run `python -B -m experimental.gfoe.api` on localhost port 8765. Claude Code owns the frontend separately.

Both private captures fitted four estimated districts for the feasible science request with zero protected overlaps. The original request retained 28/60 per pack and its deficits on HTTP 422. The small partial case placed one district and preserved two unplaced rows. All 102 tests passed with private inputs and a temporary LF copy matching the pinned Smelter release. Without private inputs 88 passed and 14 explicitly skipped. Frontend and in-game operation remain unverified. Stop for Harry's review.

## Previous checkpoint - 2026-12-29 · Production Planner v0.1 (merged)

[PR #8](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/8) · [Report, example and replay](GFOE_PRODUCTION_V0.1_REPORT.md). Solo Codex milestone from `67ee79f` after PR #7 merged. The roadmap recipe deferral was lifted for this scope only. The standalone planner uses declared capacity and 12 base recipes. Idle capacity now draws ingredients for all reused production. Copper ore alone limits the example to 28 of 60 nominal packs/min for each science type (7/15).

PR #8 correction from `47d8b8e`. All 15 planner tests and all 52 workflow tests passed with private fixtures and a matching pinned release. S1, S2, S3, S5 and S6 matched the checked planner fields. All 500 seeded balance checks passed. No Factorio verification. Stop for Harry's review.

### Approved direction for Production Planner v0.2

Use hierarchical districts of expandable modules. Weights are cost 20, logistics 35, space 15 and expandability 30. Prefer reuse, then expand, construct and finally redevelop. Redevelopment requires player approval. Direction only. Implementation needs separate approval.

## Previous checkpoint - 2026-12-29 · fresh-clone test trial finished

[PR #6](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/6) (Claude Code) was merged. PR #5 (Codex) was not merged. A synthetic test now fails if `locks()` stops checking `fixture_sha256`: it uses the same dataset name with different replay contents, and was seen to fail with the check removed. All 37 GFOE tests passed with the private inputs, none skipped. No production code changes. Stop for Harry's review.

## Previous checkpoint - 2026-12-29 · Claude Code fresh-clone test trial

[PR #6](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/6), from `5521197`. Synthetic counterparts of the 12 private-input tests run in a fresh clone: 24 passed, 12 original tests skipped with a reason. With the private inputs all 36 passed. Nine counterparts give full coverage and three (`both_maps`, `feedback_and_partial`, `cliff_opt_in`) partial, because a scripted adapter stands in for `physical.cjs` and the pinned releases. Not tested in Factorio.

## Previous checkpoint - 2026-12-29 · ore routing trial finished

The ore routing trial is finished. [PR #3](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/3) (Codex) was merged and PR #2 (Claude Code) was closed. No task is active. Further work needs Harry's approval.

## Previous checkpoint - 2026-12-29 · Codex ore routing trial

[PR #3 and comparison](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/3). Imported 720 and 900 each reached 3/3 in both modes with separate iron banks and the original spare capacity. Use the transfer districts and matching partial export. Copper and iron lengths were 103, 64 and 45 tiles with no underground pairs. Each used three physical attempts, one trial and 8,398 surface or 8,446 mixed states including placement search.

All 24 tests passed. The default comparison reproduced all ten configurations twice apart from timing. Mixed reached 15/15 and surface 13/15. Developed surface searches exhausted the budget at 2/3 each. Impossibility is unproven. Rail records stayed unchanged and imported services 8 and 27 remain cliff-blocked. Not tested in Factorio. Delivery and sustained operation remain unverified.

## Previous checkpoint - 2026-12-29 · v0.3.1 belt connectivity and construction export

[Comparison and replay](GFOE_V0.3.1_REPORT.md). All 23 tests passed. Five cases in both modes reproduced twice apart from timing. Use `--underground` for mixed routing or `--transfer` for surface only. Checked connector groups include Construction v1 and blueprint strings. Keep private outputs local.

- Mixed routing connected 11/15 versus 9/15. Both developed defaults reached three local connections with one underground iron crossing each. Restricted copper stayed at 623 tiles. Both lightly built cases still exhausted the budget with only copper connected and both ore services blocked.
- Stop for review. In-game import, material delivery and sustained operation remain unverified. No save or sibling optimizer changes.

## Previous checkpoint - v0.3 Pass 2 physical distribution

[Report and replay instructions](GFOE_V0.3_REPORT.md). The opt-in transfer review checks dedicated surface belts and preserves the v0.2 fit and smelter-only export. All 19 tests passed. Seven cases reproduced twice apart from timing.

- Developed 720 and 900 each retained two checked connectors after alternate placement, supporting a conditional local 450 SPM. Restricted developed 900 connected all three with 763 tiles. Selected circuits clear on this capture. Uranium still hits cliffs.
- Lightly built 720 and 900 each retained one copper connector. Both selected services remain blocked. The four default cases exhausted the state budget. Delivery and sustained throughput remain unknown.
- Keep private output local. Stop for review before comparing targeted underground crossings or testing throughput. No changes to sibling optimizers or saves.

## Previous checkpoint - v0.3 Pass 1 research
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
Keep FRO and the smelter optimizer read-only. Default cliff protection applies. Further development and deployment require separate approval.

## Graphical Preview 0.1 frontend (Claude Code) - 2026-12-29 (Review)

[PR #12](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/12) · [Launch, use and limits](experimental/gui/README.md). A local web page for importing a map export, editing a v0.1 production request and reviewing proposed districts. Start `0467ca7`. All code is under `experimental/gui/`. Planners, backend and CI are unchanged.

- Checked end to end against Codex's backend at `d4f93cb` ([PR #11](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/11)) with both private captures. 200 varied requests were all accepted by the response checks: 39 complete, 26 partial and 135 infeasible. PR #11 is merged, and this branch includes it. If the backend is not running, only the labeled demo mode works.
- After merging `main` at `410da9e`, all 94 frontend tests and all 102 Python tests passed. The frontend tests are not in CI.
- Dragging the developed map (211,367 entries) kept the full 144 Hz at seven zoom levels.
- Plans are nominal rates with estimated footprints. Nothing was checked in Factorio. Stop for Harry's review.

## GUI tests in CI (Claude Code) - 2026-12-29 (Review)

[PR #13](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/13). A separate `gui` job in `.github/workflows/tests.yml` runs `node --test` in `experimental/gui/` on Node 22 for every pull request. All 94 tests passed in a fresh LF clone, and adding a product to `recipes.py` there made them fail as intended. Stop for Harry's review.

## Separate checkpoint · RC5 plan with exported data (Review)

[Draft PR #35](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/35), baseline `1521472` (merged #34). [Design](docs/RATE_CALCULATOR_INTEGRATION_DESIGN.md).

- `Start-GFOE.ps1 -GameData <file>` plans with [exported game data](GAME_INTELLIGENCE.md#plan-with-it). Without it, GFOE uses the built-in tables and all 160 saved responses are unchanged.
- One `Catalog` is passed from the API to every calculation, so a plan never mixes sources. A test scales every recipe and speed without changing any rate, and the plan must stay the same.
- An unusable file stops the launcher with the reason. No request can choose or name a file.
- The plan's assumptions name the version and SHA-256. The page shows the version beside the connection status.
- A checked smelter bank is used only while its rates, ingredients and belt still hold. Otherwise the plan gives the reason and uses an estimate.
- Harry approved running the exporter. Base and Space Age exports from the installed 2.1.23 match all 12 recipes, six machine speeds and the ordinary belt. With the base export, all 160 responses differ only in the source line.
- Fuel and power estimates and the two preview-only recipes stay built in. Saved plans do not record their source. Nothing was built or run in Factorio.

Stop for Harry's review. RC1 to RC5 are then complete. The deferred mechanics (D1 onward) need separate approval.

## Separate checkpoint · RC4 exported data check (merged)

[PR #34 (merged)](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/34), baseline `0773b7c` (merged #33). [Design](docs/RATE_CALCULATOR_INTEGRATION_DESIGN.md).

- `gfoe/game_catalog.py` loads a `gfoe-game-data/1` snapshot into planner types and lists every difference from the built-in tables. [How to run it](GAME_INTELLIGENCE.md#compare-with-the-planner).
- Numbers become exact fractions once, by their shortest decimal. 3.2 seconds still gives 144 furnaces, not 145. All conversion cases in the design are tests.
- A snapshot is accepted whole or refused with every reason. Nothing falls back, and recipes the planner cannot represent are never approximated.
- Planners do not import it by default, and the planner still runs without `jsonschema`. A test checks both. All planner responses are unchanged.
- Tests use a handwritten snapshot. RC5 compared a real export.

## Separate checkpoint · RC3 belt equivalents and port loads (merged)

[PR #33 (merged)](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/33). [Design](docs/RATE_CALCULATOR_INTEGRATION_DESIGN.md).

- `recipes.BELT` derives 900/min from the ordinary belt's speed, and the engine passes it to the district policy. A test keeps the policy default and research `LINE` equal to it.
- Matched schematics gain `schematic.ports_required`, and the inspector shows it as **Belt load per port**. Loads are requirements. They never change capacity or achievable output.
- Difference from the design: each row has a planned and a full-use load. Only the cable strip outruns a belt at full use, 1,080 against 900/min, and district splitting keeps plans at or below 900.
- Of 160 baseline responses, 142 are identical and 18 differ only by the new field. Three engine examples were regenerated. No existing test expectation changed.
- All Python modules and 137 GUI tests pass. The inspector was checked in a browser for circuits and cable. Inserters, uneven lanes, fuel and belts between modules are not modeled. Nothing was checked in Factorio.

## Separate checkpoint · RC2 module capacity (merged)

[PR #32 (merged)](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/32), baseline `a474969` (merged #31). [Design](docs/RATE_CALCULATOR_INTEGRATION_DESIGN.md).

- `rates.module_capacity` gives one module's nominal rate, its ingredient-limited rate and the bottleneck. The cable and circuit module is 270 nominal and 180 limited by cable. The minimum is a GFOE rule, not one from Rate Calculator.
- Schematic matching compares recipe time and machine rate exactly, without the former tolerance. `production_layouts.module_steps` supplies the exact values. Layout responses keep their shape.
- Planning results are unchanged. The same 160 responses as in RC1 still match the pre-RC1 baseline byte for byte. No fixture or existing test changed.
- All Python modules and 135 GUI tests pass, plus 7 new tests. Checked-bank matching keeps its rounding. Inserter limits are not modeled. Nothing was checked in Factorio.

## Separate checkpoint · RC1 shared rates (merged)

[PR #31 (merged)](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/31), on main with #30 merged. Code baseline `64d55fe`. [Design](docs/RATE_CALCULATOR_INTEGRATION_DESIGN.md).

- `gfoe/rates.py` is the only source for machine rates, ingredient ratios and round-up. Production, engine, schematic layouts and matching all use it. It accepts exact numbers only.
- Planning results are unchanged. 160 responses from the committed, engineering and seeded requests matched the baseline byte for byte. No fixture or existing test changed.
- All Python modules and 135 GUI tests pass, plus 11 new tests. These include guards on the typed-in bank, research and coal rates.
- Module bottlenecks, belts and exported data are untouched. Nothing was checked in Factorio.

## Separate checkpoint · Rate Calculator integration design (merged)

[PR #30 (merged)](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/30) from `64d55fe` (merged #27, #28, #29). [Design, milestones and first implementation prompt](docs/RATE_CALCULATOR_INTEGRATION_DESIGN.md). Documentation only.

- Proposes one pure module for machine rates, recipe ratios and round-up. The production planner keeps demand, supply, limits and utilization. Layouts keep installed and ingredient-limited capacity. Verified delivery has no owner yet.
- In the planning code, the machine rate formula exists twice and the ingredient ratio four times, one of them new in 3B.2. The first proposed milestone, RC1, removes the copies with identical results. Exported game data comes later and separately.
- All 88 inventoried fields are classified. Module, beacon, research and quality effects stay deferred, with no formulas reconstructed. The inserter stack-size and lab-rate questions are still open.
- No tests were written or run, and nothing was checked in Factorio. The existing engine was run unchanged on its four committed examples to see which number types reach the layout matcher.

Harry approved RC1 to RC5, with a check-in after each one.

## Separate checkpoint · Rate Calculator extraction (merged)

[PR #28 (merged)](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/28) from `f4c3149`. [Implementation reference](docs/RATE_CALCULATOR_EXTRACTION.md) · [Data requirements](docs/rate_calculator_data_requirements.json). Documentation only.

- Production formulas from Rate Calculator 3.4.2 (MIT, raiguard), with units, source lines and GFOE integration points. The maths is taken as the reference and was not audited.
- The mod reads module, beacon, research and most quality effects already computed from the game. They are listed as gaps, not reconstructed. It embeds no production dataset.
- 88 fields inventoried. The current exporter writes 18, writes 11 only in part, lacks 38 prototype fields, and 21 are force, built-entity, surface or map state. Runtime names were checked against the local 2.1.23 API docs.
- Settle before porting: the mod's inserter path divides by stack size twice, and the author's TODO says lab rates are wrong. No tests were run because no code changed. No Factorio check.

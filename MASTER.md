# Railway Optimizer — current handoff (v0.15.2 Compact stations and routing)

## Global factory research checkpoint, 2026-12-28

The offline automation science experiment is complete for review. Across 28 cases on two Nauvis captures, repair matched bounded enumeration on rate and cost in 24 cases and greedy matched in 20. Transport capacity remains assumed. Six focused tests passed. No stable optimizer or save changed.

See the [research report and CLI](GFOE_RESEARCH_REPORT.md), [benchmark JSON](experimental/gfoe/results.json), [architecture](GFOE_ARCHITECTURE.md), [mathematical model](GFOE_MATHEMATICAL_MODEL.md) and [roadmap](GFOE_ROADMAP.md). The [earlier checkpoint](GFOE_CHECKPOINT.md) preserves extraction history.

## Railway handoff

This is the active handoff. Earlier milestone reports and the old 70 KB MASTER are preserved in [the pre-cleanup Git snapshot](https://github.com/razzy1991/Factorio-Railway-Optimizer/tree/37d29c976ced8ea972dd4f4876abd7c5deee4de7); their proposed next steps are historical. Keep development prototype-first: address actual failures with focused tests, then let Harry review before expanding scope.

## v0.15.2 for Harry's review

Open the [offline optimizer](dist/railway-optimizer-v0.15.2.html). Standalone strings are available for [loading](dist/compact-loading-v0.15.2.txt), [unloading](dist/compact-unloading-v0.15.2.txt) and [through unloading](dist/through-unloading-v0.15.2.txt). Supply electricity and attach four belts at the outer ends of the splitters. The through module requires a complete circuit. These pieces contain no network signals. Keep [v0.15.1](dist/railway-optimizer-v0.15.1.html) for rollback. Factory Bridge v0.15.1 already supports the entities and copper links.

### Footprints and equipment

| Forward 1–4 station | Outer span | Reserved tiles | With one-tile fit margin | Rails | Turn track centres |
|---|---:|---:|---:|---:|---:|
| v0.15.1 | 39 × 76 | 2,964 | 3,198 | 68 | 32 tiles |
| Local return | 39 × 57 | 1,299 | 1,589 | 46 | 28 tiles |
| Through district | 16 × 46 | 736 | 864 | 23 platform + 23 bypass | No turn |

The local reservation shrank **56.2%** by following the measured curve and diagonal return with eight non-overlapping rectangles. The fitter checks the union including the full platform, equipment and both throats. With the same one-tile margin the reduction is 50.3%. The enclosing rectangle shrank only 25%, and its width is unchanged because the cargo array reaches farther out. The new turn starts immediately past the stop. No forward 1–4 station uses the 68-piece design. Zero fallback uses.

Each stop serves four wagons. The build decodes AutoPick and AutoDrop from Station Examples Blueprint.txt. Each wagon gets six chest rows, twelve fast inserters, seven belts, one splitter and a port. Adjacent wagons share boundary poles, giving five medium poles and four copper links per stop. Neither reference page includes underground belts. No dispatch logic was copied.

### Focused comparison

[Measurements and dataset IDs](results/v0152-stations.json) use shared corridors, cliffs set to avoid, one forward locomotive and four wagons. Distances average each of the four input ports' nearest ore tile over every requested mine, including unresolved sites. Rail totals count exported rails only.

| Seed and selection | Services | Components | Exported rails | Mean port distance | Total station reservation |
|---|---:|---:|---:|---:|---:|
| 2538765433 · 9, 81, 103, 106 | 2 → 4 | 2 → 2 | 938 → 1,167 | 17.81 → 14.08 | 20,748 → 8,530 |
| 2079941852 · 51, 27, 57, 21-22, 8 | 5 → 5 | 1 → 3 | 2,175 → 1,515 | 35.55 → 29.25 | 23,712 → 9,266 |

The four-service replay used the matching pre-deployment map at tick 17738166, origin (0, 0), radius 512 and no zones. The downloaded v0.15.1 plan and preview showed #103 exhausted its corridor and #106 hit the search limit. A compact local-only trial left #103 without a compatible junction. Pairing the iron district's opposite ends recovered both services. Two junctions and 200 shared rails connect them to #81. Copper #9 is separate. This demonstrates a routing limitation on the original map. It does not establish that every construction site is clear. The earlier Bridge report recorded 191 blocked and 11 skipped ghosts.

The imported replay used reference (−5.4921875, 0). Coal and copper each use a through platform. Relocating the iron district put its approach on the source side of a competing line. All five routes passed, but the three districts are separate networks. Connector searches hit their limits. There is no proof that terrain forces this separation. Individual distances increased for #57 and, on the other map, #81.

For two mines sharing a district the worker trials both directed track pairs together. The paired mainlines stay right-handed. The two mines' turns close the circuit around the district's platform and bypass. Some journeys pass the other mine. A failed pair releases its track reservations. Other districts retain the local return and junction fitter. The through search currently needs an initial local site and applies only to two-source unloading districts with sharing enabled. Strategic guides can differ from the final physical alignment. Use the physical preview and component warnings.

### Verification and limits

Factorio 2.1.23 imported all three standalone strings. In the [prototype](results/traversal152-prototype.json) all 96 arms held ore during the test. One external electric energy interface per station supplied the pole chain. Chrome checked single blueprints, numbered spatial books, Construction JSON v1, belt references, copper links and track dependencies. Factorio imported both exported network strings and separately placed the construction entities on cleared test surfaces. Every signal attached to its expected rail. The [four-service replay](results/traversal152-user.json) placed 1,977 entities with 40 signals and returned by tick 9,948. The [five-service replay](results/traversal152-imported.json) placed 2,451 with 56 signals and returned by tick 15,387. Each train loaded all four wagons and emptied them to output belts. A lone item can remain in the splitter, so the test feeds both lanes over multiple ticks.

These are individual trips using iron ore as a test item. Concurrent traffic, deadlock safety, sustained throughput, actual factory power, robot construction and v0.15.2 Bridge deployment remain unverified. Neither replay qualifies for single-component approval. Smelting and expansion were not separately replayed.

Rebuild from the repository root with Python 3 and Node.js. Keep the pinned HTML and supplied blueprint book in place. The browser tests use local Chrome and the original local maps. The comparison also reads the original captures in runs/ and Downloads. Pass the downloads directory as the optional argument to measure152.py.

```powershell
python scripts/build152.py
python scripts/runtime152.py E:/Games/Factorio/bin/x64/factorio.exe prototype
node scripts/replay152.cjs --user
node scripts/replay152.cjs
python scripts/runtime152.py E:/Games/Factorio/bin/x64/factorio.exe user
python scripts/runtime152.py E:/Games/Factorio/bin/x64/factorio.exe imported
python scripts/measure152.py
```

## v0.15.1 Compact Station Architecture

Open the [standalone optimizer](dist/railway-optimizer-v0.15.1.html) and extract [Factory Bridge v0.15.1](dist/factory-bridge-v0.15.1.zip) for deployment. This package adds fast-inserter support. The v0.15.0 ZIP and HTML remain available for rollback. Harry confirmed a v0.15.0 deployment and in-game load. Rebuild with `python scripts/build151.py` against the pinned v0.15.0 HTML. Package only Export-Factory.ps1, README.txt, the companion mod folder and map-exporter ZIP from bridge/. Exclude exports.

The supplied AutoPick and AutoDrop pages use a two-tile offset and six transfer rows for one wagon. The forward 1–4 layout uses one powered row per measured wagon center. Two fast inserters transfer between the belt, steel chest and wagon. A medium pole sits beside each row. Orange tiles identify ports. Construction plan v1 adds stationPorts with belt entity ID, station, wagon, position, input or output and outward facing. Existing station track dependencies apply to all equipment. Loading scores include mean distance from each port to its nearest ore tile and a penalty for facing away. Unloading favors ports near the factory reference. The original cargo fit is a fallback when no powered candidate fits. Existing terrain and zone checks cover the full reservation.

**Footprint target unresolved.** The reference siding needs a continuing route beyond the platform. The current fitter requires both directions at the same end and the imported case has no compatible return path. The measured 68-rail turnaround therefore remains on every station. The powered row adds one tile to the reservation, from 38 × 76 to 39 × 76. A smaller through station needs a different directed connection model and validation. No new turnaround or 2–4 work was undertaken.

### Focused measurements

[Results](results/v0151-stations.json) for imported seed 2079941852, shared corridors, cliffs avoided, services 51, 27, 57, 21-22 and 8. Both releases connected five of five. Total rails fell from 2,487 to 2,175 and signals from 78 to 69. Mean port-to-nearest-ore distance fell from 56.59 to 35.55 tiles. All five improved. Chrome verified the single export, numbered book, world coordinates, 32 port references and station dependencies.

Factorio 2.1.23 placed 2,412 entities on a cleared test surface and checked all 69 signal attachments. Five separate forward 1–4 trips returned by tick 12,436. Each wagon received ore from an input belt and unloaded onto an output belt. The harness supplied inserter energy directly. External power delivery, sustained throughput and concurrent operation remain untested.

On a disposable save copy Factory Bridge placed 2,011 ghosts, blocked 310 and skipped 91 for missing dependencies. Only three of eight stops were placed. All placed ghosts matched the reload and Format 2 map with zero discrepancies. The source hash matched. This partial deployment is unsuitable for train operation. Stop for Harry's review.

## v0.15.0 Factory Bridge

Open the [standalone optimizer](dist/railway-optimizer-v0.15.0.html). Set the factory reference, generate a proposal and open **Construction export**. Choose a scope, optionally enter a name prefix and export **Construction JSON**. Spatial books expose numbered regions. The anchor selector, overlay and blueprint use the same one-based number and label. Compass directions use the anchor relative to the factory reference, with Central within eight tiles. At low zoom only numbers show. World anchors remain in descriptions and JSON. Plan v1 adds only region number and label.

Extract [Factory Bridge](dist/factory-bridge-v0.15.0.zip) and follow the [Windows instructions](bridge/README.txt). In PowerShell run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Export-Factory.ps1 -Deploy`. Pick the original save and plan. Review the preflight report before typing **DEPLOY**. Use `-Region 16` for one page or omit for all. Without -Deploy or -Plan the v1.1 map-export workflow remains available.

The utility extends Factory Exporter v1.1. It retains the loopback RCON, isolated mod and save copies, discovery, diagnostics and unchanged map-exporter 0.5.0. The temporary factory-bridge mod accepts numbered UTF-8 chunks of at most 3,400 payload bytes, acknowledges each and checks the assembled length. Plan text is parsed as JSON. It checks Nauvis, seed, prototypes, grid alignment, generated chunks, existing entities and ghosts, dependencies and engine placement rules. Stops and signals may remain conditional until their rails exist. Placement checks run again after confirmation. Only ghosts are created. The bridge saves the disposable copy, stops the server, publishes a uniquely named ZIP and reloads the same saved bytes in another process. The output folder includes preflight, deployment, reload and summary reports plus a fresh Format 2 map. Check the summary before using the ZIP.

### Focused results

[Measured results and input hashes](results/v0150-bridge.json) from local Chrome and Factorio 2.1.23 with installed mods, a disposable copy of seed 2079941852 and the imported 51, 27, 57, 21-22, 8 replay. Shared corridors, forward 1–4, cliffs avoided.

- Chrome exported 2,669 railway entities and a book with one 348-entity smelter. At 64, 128 and 256 tiles the 45, 18 and 6 decoded pages matched v0.14.1 after removing page labels. Custom labels matched region data. Single blueprint text matched the download. Rectangle, component and invalidated geometry checks passed.
- The 128-tile plan transferred 1,058,746 bytes in 331 packets per pass. Of 3,017 requests, 2,629 ghosts were placed, 352 blocked by terrain or infrastructure and 36 skipped for missing dependencies. There were 305 incomplete groups. All 2,629 matched after reload and in the 2,000-chunk export, with zero coordinate or direction discrepancies. Five named stops, 50 signals, 18 chain signals and all 37 requested copper links were verified. The source SHA-256 stayed unchanged.
- A repeat on a modified copy detected 2,629 existing ghosts and produced no additional save. Region 16 of the v0.14.1 book placed 554 of 558 with 37 wires. Region 13 of v0.15.0 placed eight of eight. Both passed reload and map checks. Wrong seed and surface were rejected. Separate checks recognized a completed belt and blocked occupied building and ghost sites, an off-grid position, an unknown prototype and an unsupported field. Export-only radius 2 scanned 25 chunks.
- Rebuild with `python scripts/build150.py`. To repeat the independent comparison on a completed deployment run `python scripts/verify150.py source.zip construction-plan.json deployment-folder`. Package the contents of bridge/ at ZIP root. Keep saves and raw captures local.

### Limits and review

Only the player force on Nauvis, normal quality and current optimizer prototypes are supported. Configuration covers stop names, underground belt ends and catalog copper connections. Existing pairs are never rewired. Automatic pole connections may add links. A matching seed cannot establish save lineage. The bridge checks current occupancy and explicit plan dependencies but cannot establish the intent of a different same-seed factory. Trees and rocks can block construction. Partial groups and missing tracks can leave unusable lines. No terrain edits, demolition, live synchronization or completed construction. Factorio may advance the copy during RCON commands and run mod migrations. Reload was tested with the isolated mod set, without a separate interactive client load. Robot completion, material consumption, power delivery, production and train operation were not tested. Stop for Harry's review.

## Previous v0.14.1 prototype and evidence

Open the [v0.14.1 standalone build](dist/railway-optimizer-v0.14.1.html). Generate a railway proposal and use **Construction export** before approving the network. Choose the entire network, a spatial book, one connected railway component or a drawn rectangle. Select railways and junctions, station groups, attached signals and optionally approved smelting. A component covers only its railway assets. The JSON and Factorio buttons use the same selection.

## v0.14.1 construction exports

Construction requires audited physical geometry. Unresolved routes, disconnected components, incomplete signaling and operational issues produce warnings. The worker validates the physical fit before the export panel records each component. If its geometry changes, the panel excludes that component. Fitted stations and shared rails appear once. Signals follow their parent rails. Full railway approval has a separate completeness, connectivity and signaling check. An approved strategic plan alone cannot reconstruct a physical export.

**Placement.** Choose 64, 128 (default) or 256 tiles. The overlay shows boundaries and numbered anchors. Select an entry and use **Locate anchor** to zoom. Place each unrotated blueprint at the labeled world point. Each page subtracts its even anchor from world coordinates and uses the positive remainder of the anchor divided by grid size for the absolute grid offset. The grid repeats, so the correct grid cell still matters. Station groups, junction additions, attached signals and wired smelting modules stay together. Groups use their center for book assignment and may extend across page edges. A rectangle includes whole groups when any member center lies inside. Its cut edges can interrupt railway connections.

**Construction JSON.** Format railway-construction-plan version 1 records dataset, surface, seed, scope, grid, validation, warnings, exclusions, components, regions, anchors, entities and wires. Positions are original world coordinates. Each entity has a plan-local ID, classification, group, component where applicable, region, dependencies and Factorio configuration. Wire tuples use plan IDs and connector numbers. Blueprint pages remap to local entity numbers. Deployment and live conflict checking are deferred.

[Focused validation](results/v0141-export.json) used shared corridors, cliffs set to avoid and forward 1–4 stations.

- Chrome exported built-in seed 2538765433 at 4/6 with 1,948 entities, seven stops and 54 signals. It reported routes 64 and 67 and two components of 814 and 1,134 entities. Imported seed 2079941852 exported 5/5 with 2,669 entities, eight stops and 78 signals. Both decoded plans matched preview world positions, directions and station names. Downloaded strings matched the selectable text.
- Moving one audited rail by a tile in a test excluded its component and retained 1,134 built-in entities. With signaling removed and a simulated failed operational audit, 1,894 built-in and 2,591 imported entities remained available for construction while approval failed.
- Both maps passed rectangular selection and book checks at all three sizes. Adding one approved smelter preserved 37 wire records and all 348 module entities. Coverage checks found no duplicate or missing entities across pages.
- Factorio 2.1.23 imported the single railway blueprint and representative books on disposable cleared surfaces. Requesting placement two tiles off the anchor on both axes produced the expected snapped ghost coordinates. The imported single placed 2,669 ghosts. Imported 64 and 256 books placed 3,017 each, and the built-in 128 book placed 2,296. No live deployment, train operation or electrical test was performed. Stop for review.

## v0.14.0 smelter placement

Open the [v0.14.0 standalone build](dist/railway-optimizer-v0.14.0.html). Expand **Smelting**, select a catalog entry, product and quantity, then find sites. Assisted placement favors the compatible ore unloading district and falls back to the factory reference. Pick a search center on the map or use manual top-left coordinates. Review the yellow proposal, change the candidate or regenerate, then approve. Approved groups appear in teal and export together as a separate Factorio blueprint. Save planning JSON to retain approved modules and zone permissions across sessions.

The eight designs and their internal wire records come from [the original catalog](smelter-blueprint-catalog.json). The planner adapts the footprint normalization and rotation approach from smelter-map.html. It checks occupied tiles during the build and reserves the complete group rectangle, including two-tile gaps. Groups support 1–32 modules. Automatic placement samples an eight-tile grid within 160 tiles per axis, considers quarter turns and compact row arrangements, then ranks up to six choices. Room to grow indicates a nearby free footprint at search time. It reserves no additional land.

For a factory zone, check **Allow smelting** and apply. Groups must fit inside any designated zone they intersect. All zones and approved modules exclude railway construction. The planner checks station reservations, strategic corridors, physical rails, signals, structures and terrain. New railway approvals retain physical bounds. Older strategic approvals only provide their saved corridors and stations.

The integrated railway export requires a complete audited signaled proposal before railway approval. Chrome reproduced a valid v0.13.1 download. The old handler gave no success feedback and returned silently when blocked. v0.14.0 shows eligibility, errors, a temporary download link and a selectable blueprint string. Browser file delivery outside Chrome remains unverified.

[Focused results](results/v0140-smelting.json) on imported seed 2079941852 with shared corridors and cliffs set to avoid:

- Chrome connected 51, 27, 57, 21-22 and 8. The 2,669-entity railway export matched v0.13.1 byte for byte, and the selectable string matched the download. A forced encoding error displayed a failure message. A copper proposal 48 tiles from unloading cleared fitted infrastructure. Manual station overlap was rejected.
- Route 51 alone remained connected after approving an iron module at (-85, 135). Recalculation reduced intersecting rail bounds from 11 to zero. Chrome also checked duplicate rejection, removal, zone permission, plan restoration and map isolation.
- All 32 catalog and rotation combinations passed two-copy tile alignment, collision and wire reference checks. Factorio 2.1.23 placed 1,253 entities at their requested positions on a disposable cleared surface for two standard modules and one steel module rotated 90 degrees. The export contained 99 wire records. Runtime electrical connectivity and production were not tested.

Catalog rates assume adequate feed. Standard modules have a theoretical 15 iron or copper plates/s and steel modules an estimated maximum of 3 steel/s. Ports are candidates only. Belt connections, fuel supply and sustained throughput remain outside this build. Stop for review.

## v0.13.1 preview and protected factory zones

The v0.13.0 HTML included signaling, but its worker skipped every incomplete network. Markers shared the corridor toggle, inherited the rail stroke width and drew before hub and station overlays. The new final canvas pass has independent visibility and fixed screen sizes. It reads the same signal array as diagnostics and export. The existing planner receives fitted stations and retains all station footprints as exclusions.

Choose **Draw protected zone** and drag on the map. Edit the name, minimum X/Y and width/height in whole tiles, then apply. Hiding the purple overlay keeps exclusions active. Zone changes clear proposals and require regeneration. Zones follow their dataset during map switching. Export and import the planning JSON to retain them across sessions. Older plans load with no zones. Overlaps with existing structures or approved corridors show warnings and retain existing infrastructure.

Zones exclude strategic corridors, hub and station footprints, physical rail and junction bounds, and signal tiles. Rail checks use conservative axis-aligned bounds. Failed searches list active exclusions for review. They cannot establish which obstacle made a connection infeasible.

[Chrome validation](results/v0131-preview.json) used shared corridors and cliffs set to avoid.

- Imported seed 2079941852 connected 5/5 with 58 ordinary and 20 chain signals. The decoded blueprint matched v0.13.0 byte for byte. Built-in seed 2538765433 retained 4/6, displayed 40 ordinary and 14 chain signals and blocked export. Both marker colors remained visible with corridors hidden and disappeared when signals were hidden.
- On imported route 51, a 14 × 24 rectangle at (-80, 163) intersected 15 original rail bounds. Replanning with the overlay hidden moved the guide around the exclusion, preserved both station positions and left zero rail or signal overlaps. A 2 × 2 corner overlap excluded the original hub. A larger exclusion prevented station placement and blocked export.
- Chrome exercised drawing two zones, editing, deletion, preview invalidation, planning JSON restoration, map isolation and an existing-structure warning. Runtime evidence below belongs to v0.13.0. No new Factorio or concurrent traffic test was performed. Stop for review.

## v0.13.0 basic signaling

The [operations specification](RAILWAY_OPERATIONS.md) guides the new layer. The worker traces directed connections from the station rails through the existing geometry catalog. It checks signal tiles against rails, station equipment, reservations and terrain. The socket table comes from Factorio 2.1.23 placement probes on all 24 catalog entries. The app retains the approved-plan lock. The v0.12.3 alternate fit now requires an explicit worker replay flag, and the original HTML remains available for rollback.

**Signal spacing** exposes provisional defaults of 40 tiles for holding and 64 for mainline blocks. Changing them invalidates the preview. The planner sums endpoint chords along the route as a conservative lower bound on curved travel. It protects T-junction rails and forks as a unit, uses chain signals on approaches and keeps short connectors inside the protected region. Ordinary exits require clearance to the next stopping point. Compact stations have ordinary entrances and chain departures. The current platform approach provides 40 tiles, so a larger holding requirement can block export.

[Validation results](results/v0130-signaling.json) cover shared corridors with cliffs set to avoid. Chrome needed a fresh profile outside the sandbox because its crash handler failed during startup.

- Imported seed 2079941852, selection 51 27 57 21-22 8. Chrome connected 5/5 in one component with six T junctions and 142 shared rails. The decoded export matched the preview with 2,487 rails, eight stops, 58 rail signals and 20 chain signals, 2,669 entities total. Fifteen signals used curved rails. Sixteen short stretches had no intermediate signal. Clearing disabled export.
- Built-in seed 2538765433, selection 67 149 117 64 116 166. Chrome retained 4/6, three junctions, 53 shared rails and two components. Route 64 exhausted its corridor and 67 reached the search limit. No reconstruction or signal plan ran. Export stayed disabled.
- Both previews passed the adapted terrain, reservation, directed seam and component checks. Focused checks covered protected plans, blocked sockets, unsupported profiles, insufficient platform clearance and invalid spacing. A 128-tile block setting reduced the imported plan to 57 signals in a worker check.
- A disposable Factorio 2.1.23 scenario placed every exported entity and checked all 78 signals against their intended rails. Five separate automatic forward 1-4 round trips finished by tick 12,537 in a 30,000-tick benchmark. Each train was removed before the next started. The test used a cleared surface and temporary schedules.

These results establish placement and individual traversal for this network. Simultaneous traffic, station queues, stopping under contention and deadlock behavior remain untested. The export has no schedules. Stop for review before operational validation.

## Historical release evidence
- Imported seed 2079941852: **5/5**, one component, six junctions, 142 shared rails; copper 27 uses the coal corridor and station 57 moved automatically. Chrome export contained 2,487 rails and eight stops. [Browser summary](results/v0121-imported-browser.json).
- Built-in seed 2538765433: **4/6**, one junction, 53 shared rails, three components (116 + 117, 166, 149). Route 64 exhausted its corridor and 67 reached the search limit. Export blocked. Neither failure proves geometric impossibility. [Browser summary](results/v0121-builtin-browser.json).
- [v0.12.1 regression](results/v0121-regression.json) verified both directed station movements, terrain, reservation audits and component reachability against those supplied maps. No fresh Factorio runtime test of v0.12.1 was performed.
- [v0.12.0](dist/railway-optimizer-v0.12.0.html) remains the rollback and build input. On the embedded map, coal 17-18 and copper 64 + 60-61 passed; coal 14 + 13-15 was partial. The copper case had 716 rails, three stops and 755 total entities. [Factorio 2.1.25 traversal](results/v012-traversal.json) placed those entities on a disposable base-only surface and each 1–4 train completed its round trip separately. [Browser summary](results/v012-browser.json), [regression](results/v012-regression.json), [sample blueprint](results/v012-copper.txt). No live-save import or simultaneous operation was tested.

## v0.12.3 final routing experiment

The active worker rolls back failed fits and connector reservations. The older embedded branchPlans/prepare6 optimizer expects failed entries in the order and separate junction reservations. The integrated planner records only successful fits. The experiment reuses that planner for one extra private proposal when two failed services share a destination and one shares a continuous guide of at least 64 tiles with a fitted service to another district. It tries the strongest overlap first. The original remains available on error or rejection. Adoption requires more connections, every original component intact and no increase in component count. Search limits per fit are unchanged. Approved plans remain locked by the app.

Local Node worker replays used the saved planner inputs in runs/cases1.json and cases2.json, shared corridors enabled, cliffs set to avoid and station alternatives enabled. The retained networks passed the worker audit and the adapted verify121 checks for terrain, reservations, directed station movements and component reachability. [Results](results/v0123-regression.json).

- Built-in seed 2538765433, selection 67 149 117 64 116 166. The 408-tile overlap promoted 64 ahead of 116. The trial connected 64, 166 and 149 together with 116 isolated. It lost 117, left 67 unresolved and used 1,829 external rails. The worker rejected it. The retained 4/6 plan has 116 + 117 and 166 + 149, three junctions, 53 shared rails and 1,327 external rails. Route 64 exhausted its corridor and 67 reached the search limit. Export remains blocked. The extra fit increased work without increasing coverage.
- Imported seed 2079941852, selection 51 27 57 21-22 8. All five connected in one component with six junctions, 142 shared rails and 1,943 external rails. Station 57 moved to [254, 42], rotation 2. No reconstruction triggered.

Chrome failed to create DevToolsActivePort for both smoke runs. Browser export, live dataset switching and Factorio traversal remain unverified for this build. After starting the replay I added an exception fallback for the alternate fit and checked it with a simulated audit error. The replay used the preceding build with identical normal fitting logic. The result shows that changing priority alone can displace an existing service. Coordinating the physical approaches of both districts would require further design. This concluded the dedicated routing phase.

## v0.12.2 routing review

The Cloud investigation used the actual planner inputs from the embedded Nauvis seed 2538765433, selecting `67 149 117 64 116 166` with shared corridors enabled and cliffs set to **avoid**. Running each copper route separately with the same ten station footprints and no other fitted routes succeeded at the original station positions. Route 64 expanded 15,828 states and route 67 expanded 1,791. Both passed the directed station seam and terrain checks. The solo results establish that the two station pairs are individually viable on this map. Comparing their solo rail footprints with the fitted v0.12.1 network found intersections with route 116 on 33 rails for route 64 and 24 for route 67. Route 64 and 116 also share 408 tiles of strategic guide. The initial source-side T-junction fits for 64 hit their search limits. With other tracks reserved, wider reverse approaches from the copper district exhausted after 1,468 and 1,318 states for routes 64 and 67 respectively. Further work should focus on source socket placement for a shared 64/116 approach and access out of the copper district around 116.

Recovery tries wider shared approaches and can revisit a failed route when another service establishes a corridor to its district. The component pass runs again after service recovery, including when the first pass joined nothing. Previously tried directed socket pairs are filtered before shortlisting. The second connector pass also skips pairs with both endpoints within 24 tiles of a prior attempt on the same trunks, so the search can reach different junction approaches. Connector reservations are committed only when the geometry audit passes and mutual reachability reduces the component count.

The v0.12.1 worker reproduced 4/6 connections, one junction, 53 shared rails and three components. The final v0.12.2 Cloud Chromium replay also connected 4/6 services. Its second connector pass joined stone route 149 and uranium route 166 without changing the four fitted service lanes. The plan then had two components, `116 + 117` and `166 + 149`, with three junctions, 53 shared rails and 1,327 external rails. The replay passed the terrain, unique reservation, directed station seam and mutual component checks. Route 64 still reports corridor exhaustion and 67 reports the search limit. With both copper routes unresolved, the six-route plan blocks export.

The existing copper selection `64 60-61` passed the Cloud Chromium 156 smoke test with 2/2 services, one junction, one component and 239 shared rails. Export decoded to 714 unique rails, three stops and 753 total entities. Clearing the preview disabled export again. All three rollback HTML hashes matched the manifest. A focused worker replay of services `64 166` joined two corridors through a pair of T junctions. The result had one mutually reachable component and 884 external rails. Both station movements, terrain and unique reservations passed the replay checks.

The original imported seed 2079941852 map, integrated previews, and ignored case captures are absent from Cloud. The Factorio runtime is also unavailable. Re-run the imported 5/5 case locally and check its one component, directed movements, terrain/reservations, dataset isolation and export before accepting the milestone. Use a disposable save for placement and separate 1–4 round trips on representative exports. Review is required before beginning signaling.

## Requirements and limits

- Modern ground rails only; dual track with right-hand traffic, spacing 6 cardinal / 4√2 diagonal; use measured geometry, exact directed sockets, reciprocal connectivity, non-overlap and clearance. No legacy/elevated rails or landfill unless explicitly approved.
- Default forward 1–4 train, eventual forward 2–4 support (not yet measured). The station prototype uses compact turnaround stations, one solid-cargo unloading platform per resource, and lacks fluid stations. Opposed 2–2 is a measured alternative, not the default.
- Manual resource-patch selection and assisted placement, incremental expansion, map import/dataset isolation. Respect approved geometry and expansion locks, existing infrastructure reservations and protected terrain. Trees/rocks may be removed (zero routing penalty, record clearance); cliff policy configurable.
- Prefer continuous straight shared mainlines; balance coverage, unique construction cost, travel length and curves. Distinguish strategic overlap, legal physical reuse, valid junction movements, and actual bidirectional station connectivity. Do not relax correctness checks to increase coverage.
- The current prototype is experimental and lacks schedules and operational capacity/deadlock validation. Physical fitting is for new plans; approved expansion remains strategic. Earlier unsignaled exports must stay out of concurrent automatic service.
- Station/factory design direction: hybrid architecture (dedicated stations by default), assisted placement, modular demand-driven production capacity, and future expansion. The separate Station & Factory Architecture document is not in this GitHub snapshot; preserve it wherever it exists locally or in project sources. Do not treat this summary as approval to implement signaling or factory integration.

## Rebuild and verify

Eleven exact HTML versions are deliberately retained:
| File | Role |
|---|---|
| [v0.15.1](dist/railway-optimizer-v0.15.1.html) | scripts/build151.py patches pinned v0.15.0 for powered wagon modules |
| [v0.15.0](dist/railway-optimizer-v0.15.0.html) | scripts/build150.py patches pinned v0.14.1 for Factory Bridge |
| [v0.14.1](dist/railway-optimizer-v0.14.1.html) | scripts/build141.py embeds src/export141.html and src/export141.js into pinned v0.14.0 |
| [v0.14.0](dist/railway-optimizer-v0.14.0.html) | scripts/build140.py embeds src/smelting140.html, src/smelting140.js and the root blueprint catalog into pinned v0.13.1 |
| [v0.13.1](dist/railway-optimizer-v0.13.1.html) | Preview and zones built by scripts/build131.py with src/layers131.html and src/layers131.js |
| [v0.13.0](dist/railway-optimizer-v0.13.0.html) | Basic signaling built by scripts/build130.py with src/signals130.js and src/signal-sockets130.json |
| [v0.12.3](dist/railway-optimizer-v0.12.3.html) | Immediate rollback and pinned base for scripts/build130.py |
| [v0.12.2](dist/railway-optimizer-v0.12.2.html) | Immediate rollback and pinned base for scripts/build123.py |
| [v0.12.1](dist/railway-optimizer-v0.12.1.html) | Immediate rollback and pinned base for scripts/build122.py |
| [v0.12.0](dist/railway-optimizer-v0.12.0.html) | Tested rollback; pinned base for scripts/build121.py |
| [Stage 9](dist/railway-optimizer-v0.11.0-stage9.html) | Pinned base for scripts/build12.py and stage10a/catalog.cjs |

The SHA-256 manifest records the expected source hashes from the existing build scripts/checkpoint. Each build script checks its base hash. v0.12.2 uses scripts/build122.py and src/worker122.js. v0.12.1 was built with scripts/build121.py, src/worker121.js, src/app121.js. v0.12.0 uses scripts/build12.py, src/worker12.js, src/app12.js, src/station12.js, Stage 10A measurements and Stage 10B layouts/generator. Retain src/profiles9.js and the measurement and station libraries.

Run from the repository root.
```powershell
python scripts/build141.py
$env:RAILWAY_VERSION = "0.14.1"
$env:RAILWAY_TIMEOUT_MS = "600000"
# Built-in Chrome replay
node scripts/smoke121.cjs 67 149 117 64 116 166
# Imported Chrome replay (requires local map.json)
node scripts/smoke121.cjs --import 51 27 57 21-22 8
```

For Cloud Chromium, set CHROME to the Chromium launcher and RAILWAY_URL to the release HTML served on loopback if file URLs are blocked. The replays write runs/preview141-builtin.json and runs/preview141-imported.json. The replays decode runs/blueprint141-builtin.json and runs/blueprint141-imported.json. Unset RAILWAY_VERSION to rerun v0.12.1 and produce the original runs/preview121.json. Tests may rewrite generated regression summaries; preserve originals before rerunning. The browser scripts need a usable local Chrome installation and their original configuration. For an independent v0.12.1 audit run node scripts/verify121.cjs only after restoring the original integrated-preview.json, integrated-preview (1).json, map.json and both saved captures. scripts/run121.cjs also requires runs/cases1.json or runs/cases2.json. The referenced root maps/previews and ignored runs/ outputs were not present in the published tree; retain the originals locally and do not fabricate them. The smoke scripts create runs/ automatically if it does not exist. The optional v0.12.0 isolated runtime test uses node scripts/smoke12.cjs 64 60-61 followed by python scripts/runtime12.py with the installed factorio.exe path. Do not use a live save.

## Station engineering and reference material

Stage 10A/B/B.1 geometry files and evidence remain in their original directories. Stage 10A measured forward 1–4 turnaround and opposed 2–2 reversing configurations; Stage 10B tested 31 layouts / 55 single-train trips / 166 item transfers. Stage 10B.1 measured no new geometry; standalone contracts cover identity, migration, infrastructure authority, components and service status. No 2–4 certification or operational readiness was established. [Stage 10A report](https://github.com/razzy1991/Factorio-Railway-Optimizer/blob/37d29c976ced8ea972dd4f4876abd7c5deee4de7/STAGE10A.md), [Stage 10B report](https://github.com/razzy1991/Factorio-Railway-Optimizer/blob/37d29c976ced8ea972dd4f4876abd7c5deee4de7/STAGE10B.md), [Stage 10B.1 report](https://github.com/razzy1991/Factorio-Railway-Optimizer/blob/37d29c976ced8ea972dd4f4876abd7c5deee4de7/STAGE10B1.md). Legacy station regression replays need the older Stage 8 HTML and related test chain; recover them by working in the archive snapshot rather than mixing old and active scripts.
- Keep [railway knowledge](RAILWAY_KNOWLEDGE.md), input fixtures, and references to the modular blueprint and unloading hub photo.
- Current and prior regression summaries live in results/; results/stage9-regression.json is still used by station tools. Historical raw and summary files remain recoverable in Git.

## Recover historical work

The complete pre-cleanup tree is preserved at commit `37d29c976ced8ea972dd4f4876abd7c5deee4de7` ([browse archive](https://github.com/razzy1991/Factorio-Railway-Optimizer/tree/37d29c976ced8ea972dd4f4876abd7c5deee4de7)). This includes every previous stage report, checkpoint, original MASTER, original SHA256SUMS, older immutable HTML builds, and historical runners. No force-push or history rewrite is involved. A separate local checkout of that snapshot can be created from the repository root without altering the current project:
```powershell
git worktree add --detach ../Factorio-Railway-Archive 37d29c976ced8ea972dd4f4876abd7c5deee4de7
```
Keep untracked/ignored maps and run captures backed up independently. When recording a new release, update the active handoff with actual tests, unresolved issues and decisions; do not add a new competing work order. Historical results are evidence, not proof of new behavior.

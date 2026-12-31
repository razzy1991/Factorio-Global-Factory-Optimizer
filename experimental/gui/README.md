# GFOE · Production-driven factory workspace

A local web page for viewing a Factorio map export, setting production targets and looking at proposed districts. Plain HTML, CSS and JavaScript with no packages and no build step.

![Reference factory on the synthetic basin](screenshots/workspace.png)

Rates are nominal. A catalog label means the core dimensions come from an existing layout. All other footprints are estimates. Construction, routes and sustained delivery remain unverified.

## Belt routing v0.2a

In connected mode choose **Try sample map**, keep **Plates + circuits**, generate
the factory, select a tier and click **Generate Belt Routes**. Zoom in for arrows.
Green tiles are surface belts, orange tiles tunnel entrances and blue tiles exits,
with a dashed line over the span. Purple belts bridge repeated modules. **Show
routes** toggles the routes. A changed tier, stale request or replacement plan
clears the proposal. Routes never change placement, locks, history, saves or exports.

| [Whole factory](screenshots/belt-routes.png) | [Tunnel under the iron route](screenshots/belt-crossing.png) | [Bridges between five modules](screenshots/belt-bridges.png) |
|---|---|---|

**Links and loads.** [Connection planning](src/belts.mjs) takes the engine's links and
caps them by each district's remaining output and input, scaled down when production
is limited. A route also respects the basic belts inside the modules, so a faster
route tier does not raise a chain above 900/min.

**Joined modules.** The backend [bridges the gaps](../gfoe/API.md#post-apiengineplan)
where a lane runs straight through a module on a row of its own and the gap is clear.
The chain has one port at its open end. The report lists what each module gets in
flow order and the busiest belt. Once a belt is full, later modules show as unmet.
Lanes that cannot be joined keep a port per module and the report says why.

**Route order.** Accepted paths block later ones, so up to six link orders are tried:
the engine's, its reverse, the largest links first, and retries that move links
without a path to the front. Most connected throughput wins, then fewest entities.

**Path search.** [Weighted A*](src/belt-grid.mjs), Manhattan distance times 1.2, cost
10 per tile, 4 per turn and 40 per tunnel. One search takes at most 60,000 steps and
a whole proposal 240,000. The report says when a limit stopped it, which is not proof
that no path exists.

**Tunnels.** Basic, fast, express and turbo pairs span up to 4, 6, 8 and 10 tiles. The
game export lacks this distance, so the table is fixed. Speeds come from the loaded
game data. Without it fast and express assume two and three times basic. Turbo appears
only when the data lists it. An entrance is fed from behind and an exit runs straight
on. Spans of one tier on one line never touch. A tunnel may pass only under belts.
Water, cliffs, structures, splitters, rails, reservations, ore and districts block it
as they block surface belts. Existing underground belts are never spanned, and
never cut off from a possible partner.

### Limitations

- No splitters, merging, lane balancing or shared belts. A second source for a chain
  stays unmet (v0.2b).
- A chain whose open end faces a reserved growth bay has no usable port.
- Mixed-item lanes and districts without ports are not routed. Checked banks are unchanged.
- Bounded search over a few orders. A better layout may exist.
- Rates are planned loads. Inserters, uneven lanes and sustained delivery are not
  modeled, and nothing here was tested in Factorio. Routes and bridges are not exported.

### Results against v0.1

Same requests, pinned bank catalog, basic belts, internal links only. Node 22.24,
median (worst) of 15 runs including map occupancy.

| Synthetic plan | Version | Connected / requested per min | Unmet | Routes | Route belts | Route length, tiles | Tunnels | Routing, ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Reference, 6 districts | v0.1 | 270 / 2,250 | 1,980 | 1 | 127 | 127 | 0 | 2 (4) |
| | v0.2a | 1,800 / 2,250 | 450 | 2 | 309 | 131 + 179 | 1 | 21 (43) |
| Iron 9,000 + circuits 4,500, 28 districts | v0.1 | 1,350 / 11,250 | 9,900 | 6 | 713 | 713 | 0 | 13 (19) |
| | v0.2a | 7,200 / 11,250 | 4,050 | 9 | 1,167 | 1,168 | 1 | 109 (129) |
| Iron 18,000 + circuits 9,000, 85 districts | v0.1 | 1,125 / 49,500 | 48,375 | 5 | 1,157 | 1,157 | 0 | 137 (333) |
| | v0.2a | 2,250 / 49,500 | 47,250 | 10 | 2,455 | 2,466 | 9 | 502 (536) |

The reference district also gains 24 bridge belts. Iron 900 and copper 900 connect.
The other 450 copper needs a merge. By step, joined modules reached 900, route order
1,800 with 438 surface belts, and tunnels 1,800 with 309.

In the 28-district plan five links wait for a merge and one had no free approach in
any order tried. In the largest, 40 of 70 links end at a district without a compatible
port and the search limit stopped after three orders.

Routing runs in a worker. In Chrome 159 on the open 2048² map with 85 districts, the
report took 519 to 533 ms over three clicks. While panning during those runs the longest
frame was 7.1 ms.

### Verify belt routing

Use the pinned local bank catalog. From the repository root run the backend
with `python -B -m experimental.gfoe.api --port 8865` and the GUI with
`python -m http.server 8866 --bind 127.0.0.1 --directory experimental/gui`.
With the Playwright setup below, run
`node experimental/gui/verify-workspace.cjs --belts --screenshots`.
The check directs browser API calls to 8865 so another workspace can stay open.
It asserts 1,800 connected, 450 unmet, one tunnel and the module loads.
`node --test` in `experimental/gui` covers the routing rules without private files.

## Run

You need Python 3.11 or newer and a current browser. No Python packages, unless you use `-GameData`. On Windows, from the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File .\Start-GFOE.ps1
```

[Start-GFOE.ps1](../../Start-GFOE.ps1) checks Python and both ports, starts the backend on 8765 and the page on 8766, waits until both answer and opens your default browser. Keep its window open. **Ctrl+C** there stops both services. If one of them stops, the launcher stops the other and says so.

| Option | Effect |
|---|---|
| `-NoBrowser` | Starts both services without opening the browser |
| `-Check` | Starts both, confirms they answer, stops them and exits. 0 means it worked |
| `-GameData <file>` | Plans with [game data exported from your Factorio](../../GAME_INTELLIGENCE.md#plan-with-it) instead of the built-in tables. The page shows its version beside the connection status |
| `-Python <path>` | Uses that Python |

If a port is taken, the launcher names the program and its process ID and leaves it running. Close that program yourself, then start again.

### Start by hand

Run both commands from the repository root, each in its own terminal.

GUI:

```powershell
python -m http.server 8766 --bind 127.0.0.1 --directory experimental/gui
```

Planning backend:

```powershell
python -B -m experimental.gfoe.api
```

Open <http://127.0.0.1:8766>. If the backend is not running, only demo mode works. After updating the files, reload with Ctrl+F5.

For an editable example, choose **Try sample map** with Demo mode off. The live backend plans on synthetic terrain. Alternatively, generate this synthetic export with an extra iron deposit and import it like a real map.

```powershell
python -B -m experimental.gui.fixtures.planner | Set-Content -Encoding utf8 "$env:TEMP\synthetic-planner.json"
```

### What the header shows

`MBelt 0.2a · commit · branch`, then the mode and the backend. Hover for the full branch and commit, which come from the running backend. The page rechecks the backend every ten seconds. **Older backend running** means an earlier copy is still open, so stop it and start again.

### Browser compatibility

Use an ordinary browser such as Chrome. In ChatGPT's internal browser, entity rendering, moving and rotating did not work correctly in Harry's Milestone 2 test, while external Chrome worked. The cause is unverified.

## Entity preview

Generate a plan with Demo mode off. **Entity view** is the default. Select a proposed district and press **Zoom to district**. At map scale the planner simplifies to boxes, then machines. Zoom closer to see inserters, belt arrows, furnace fires, assembler gears, science flasks and purple chests. Dashed internal bays are empty growth space. The map toolbar switches to [District view](screenshots/entity-district.png) without changing the plan. The old static demos have no entity geometry.

For the older Milestone 2 examples, import this synthetic open map. Set 3,000/min of each ore and 0% headroom. Use **New plan** to discard prior positions between examples.

```powershell
python -B -c "from experimental.gfoe.test_preview import bridge; import json; print(json.dumps(bridge(192)))" | Set-Content -Encoding utf8 "$env:TEMP\open-land.json"
```

| Example | Targets per minute |
|---|---|
| [Plate banks](screenshots/entity-bank.png) | Iron plate 900 and copper plate 900 with stone furnaces. Drag one inland, release and [rotate](screenshots/entity-turned.png). |
| [Direct insertion](screenshots/entity-circuit.png) | Electronic circuit 600. Orange gears make cable, green gears make circuits. |
| [Science](screenshots/entity-science.png) | Automation and logistic science packs 60 each |
| [Construction mall](screenshots/entity-mall.png) | Inserters 60, transport belts 60 and assembling machine 1 at 30 |

**Schematic** rows follow calculated machine counts. Belts, direct transfers and chest connections are illustrative. **Blueprint-backed** layouts use original catalog entities, without independent approval of the arrangement. **Validated** on the map corresponds to **construction-ready** in the engine and applies only to the pinned plate bank after geometry, belt port and pole wiring checks. Site preparation, utility connections, in-game construction and sustained production still need testing.

### Try one plate bank in Factorio

The backend reads the existing local `smelter-blueprint-catalog.json` under the sibling Railway Optimizer path in [TASKS.md](../../TASKS.md). Missing or changed entries fall back to schematics. The following command exports only the pinned original #0 bank, independent of the open plan. It checks geometry, pole wires and belt ports and stops if that bank is unavailable.

```powershell
$bank = python -B -m experimental.gfoe.entities
if ($LASTEXITCODE -eq 0) { Set-Clipboard -Value $bank }
```

Use **Import string** in Factorio and paste. The native bank is 11 × 55. Turn it clockwise once for the planner's 0° view or twice for 90°. Leave four tiles of access per side. Check port positions, coal, ore, power and output in a test world. The string contains no map coordinates for the proposed site, external connections, growth bays or schematic machinery.

## Use

1. **Import map export** and choose the export's `map.json`, or drop it on the map. The bounds and entry counts appear under the button.
2. Choose goals from the live catalog. Presets replace the target list and set net rates. Net leaves the requested amount after internal consumption. Gross includes that consumption. Enter items per minute as `60`, `7.5` or `15/2`. **Check item ID** lets the engine explain unsupported products.
3. Under **Existing supply & capacity**, supply is finished output. Idle capacity (installed minus committed) still needs ingredients. The machine cap limits new machines. **Machines & growth** sets crafting, smelting and headroom. **Ore limits & terrain** leaves ore unconstrained until you enter limits.
4. Optional: choose **Mark on map** under a target, then click where you want it delivered. Use **Move** or drag the pin to change it, and **Clear** to remove it. Unmarked products are built by their ore supply, and the delivery trip is not counted.
5. **Generate factory**. Check **Overview** for target status, gaps, new capacity and unmodeled needs. Select a site on the map or open **Districts** to see every instance. **Schematic references** opens the [separate gallery](screenshots/workspace-reference.png). Compatible modules are fitted automatically before placement. Browsing references never changes the plan.
6. Drag a proposed district and release to check the site. **Rotate 90°** swaps width and height around the center, rounding by at most half a tile. A white outline is pending. A [red outline and reason](screenshots/planner-rejected.png) show a rejected edit. The original plan stays active. Press Esc to clear the outline. For a missing district, choose **Place 0°** or **Place 90°**, then click the proposed center.
7. **Lock** prevents dragging, rotating or automatic movement. **Replan factory** rechecks locks and manual sites while automatic sites can move. Lowering a goal may [reject a held district](screenshots/workspace-lock.png). Release the named site explicitly or restore the old inputs. Releasing also clears that district's manual position and ore override when indicated. Replan again to apply the change. **Unlock** allows edits again. **Reposition** explicitly returns that site to automatic search, holding other placed sites in place.
8. Select a smelter. The orange circle and dashed line identify its assigned source. Choose **Pick ore on map** and click a circled deposit, or use the list. Manual choices survive replanning. Changing ore holds existing sites. Use **Automatic source** to clear an override. Stock below a minute of demand or unknown stock triggers a warning. A deposit may be inaccessible.
9. **Undo** (Ctrl+Z) and **Redo** (Ctrl+Y or Ctrl+Shift+Z) step through up to 30 accepted changes in this session, including moves, rotations, locks, source changes and replans. One drag is one step. A new change clears the redo steps. **Save plan** downloads a local `.gfoe.json` with the map name and digest, production inputs, destinations, placements, locks and overrides. **Export report** downloads the full calculation for review. Keep both files private. Neither contains the map.
10. To reopen a 0.2 plan, import the exact original export (or reload the sample) and choose **Open plan**. Confirm any change of request and renewed cliff consent. The backend recalculates and checks all saved sites. Illegal sites, unmatched decisions, damaged or newer files leave the previous plan intact. **Restore inputs** reverts form edits. **New plan** asks before clearing placement decisions.
11. For [0.1 saves](API.md), the same map check applies. Review the list of positions, locks and ore choices that cannot be migrated safely. Accept to restore production inputs and destinations and generate fresh sites. Saving downloads a separate `factory-v02.gfoe.json`. The original file stays untouched.

Trees and rocks are freely removable. Water, unscanned land, deposits, existing structures and reserves stay protected. Cliffs require consent. No action modifies a Factorio save.

| Map control | Action |
|---|---|
| Drag empty space, middle-drag, or arrow keys | Pan |
| Scroll, or `+` and `-` | Zoom |
| **Fit**, or `0` | Show all scanned land |
| **Fit factory** | Frame placed districts |
| Click, or `Enter` for the middle of the view | Place a destination while marking |
| `Esc` | Stop marking |

The six layer switches are saved in the page address.

## Demo mode

Demo mode shows a fixed synthetic map and lets you pick any outcome, including each error. A **DEMO DATA** banner stays up for as long as demo data is on screen, and demo exports have `DEMO` in the file name. Demo plans ignore the form.

A real request never falls back to demo data. If the backend cannot be reached, the page says so and offers a retry.

## What each result means

**Achievable** is a net production calculation under declared limits. **Gross** includes internal demand. **Installed** is the nominal capacity of proposed new machines, including spare capacity. **Placed** counts the subset assigned sites. Neither proves delivery. The engine does not propagate unplaced upstream losses into achievable rates. Check each target's status and the list of missing sites. Fuel, power, mining and logistics estimates need separate planning.

| Result | Meaning |
|---|---|
| Complete | Rates are feasible on paper and every new district has a proposed site |
| Partial | A product is unsupported, a district has no site or materials do not balance |
| Infeasible | Declared limits prevent the requested rates, or all products are unsupported. Any footprints still show requested rates |
| Cannot reach the backend | Not running, or not accepting this page |
| Refused, or failed | HTTP 400 or 500, with the backend's code and message |
| Does not match the API contract | The first wrong field is named, and nothing from that response is shown |

## Files

| Path | Purpose |
|---|---|
| `src/api.mjs`, `src/schema.mjs` | Requests, and checks on every response. See [API.md](API.md) |
| `src/request.mjs`, `src/rational.mjs` | Presets, offline defaults, form checks and exact rates |
| `src/importer.mjs` | Map export checks |
| `src/destinations.mjs` | Destination pins and their explanations |
| `src/viewport.mjs`, `src/raster.mjs`, `src/renderer.mjs`, `src/hit.mjs` | Map drawing and picking |
| `src/results.mjs`, `src/inspector.mjs`, `src/controls.mjs`, `src/app.mjs` | Results, panels and page wiring |
| `src/planner.mjs` | Site decisions, map identity, saved plan checks and replay checks |
| `src/belts.mjs`, `src/belt-grid.mjs`, `src/belt-worker.mjs` | Belt links, module loads, path search and its worker |
| `src/belt-view.mjs` | Drawing and wording for routes |
| `src/history.mjs` | Undo and redo |
| `src/identity.mjs` | Milestone, commit and connection status |
| `src/demo.mjs`, `fixtures/` | Fixed demo mode and separate synthetic planner map generator |

## Verify 3B.2

With the live services and Playwright setup below, run
`node experimental/gui/verify-workspace.cjs --spatial --screenshots`.
Select the circuit district in Entity view and zoom to see
[five paired modules](screenshots/spatial-repeats.png) with blue inputs and gold
outputs. Switch crafting to assembling machine 3 and replan to see the
[estimated footprint and mismatch](screenshots/spatial-fallback.png).
These captures preceded the 3B.2 header update. Sessions remain 0.2. Opening a
locked 0.2 site that changes size rejects the replay and keeps the previous plan.

## Verify 3B.1

Start the [launcher](#run) from the repository root. Leave Demo mode off.

1. **Try sample map → Generate factory** with net 1,800 iron plates and 900 electronic circuits per minute. Expect [six sites](screenshots/workspace.png), including three iron districts, 2,700 gross iron, 1,350 copper and 2,700 cable. The circuit district now uses the repeated schematic. Check the separate schematic reference and switch to the processing unit. The plan and exported report stay unchanged.
2. **Fit** the whole map. Drag `iron-plate-3` from the lower left bank onto clear land with its center near (−74, 62). Rotate it 90°, undo, redo and [lock it](screenshots/workspace-bank.png). Save. Raise iron to 2,700 and replan. The held placement stays fixed. Lower to 900 and replan. Expect [HTTP 400 naming that district](screenshots/workspace-lock.png). Explicitly unlock it and clear its site choices, then replan. Reload the sample and reopen the save to recover the rotated lock.
3. With a fresh sample, choose **Gross / min**, iron 2,700, circuits 900, iron supply 600, copper installed 450 and committed 150. Expect 600 supply and 300 idle used. On a fresh net reference, set the iron ore limit to 1,800 and circuit machine cap to 5. Expect [422 with shortages](screenshots/workspace-short.png).
4. On a fresh reference, **Check item ID** with `plastic-bar`. Expect partial even with every site placed. Remove both supported targets and replan for 422 with no sites. For a [crowded partial plan](screenshots/workspace-partial.png), import the map from the partial fixture and use its goals. The script below exercises both cases, plus a synthesized 0.1 file with an old `processing-1` lock and a real 0.2 download and restore.

The optional [live check](verify-workspace.cjs) uses installed Google Chrome in a fresh headless profile. With both services running, Node 22, Python 3.11 and Playwright available to Node, run these commands in a second terminal at the repository root. The first two lines install the test driver outside the repo if needed. No browser library is required by the application.

```powershell
npm install --prefix "$env:TEMP\gfoe-browser" playwright@1.62.1
$env:NODE_PATH = "$env:TEMP\gfoe-browser\node_modules"
node experimental/gui/verify-workspace.cjs
node experimental/gui/verify-workspace.cjs --bench
```

Add `--screenshots` to the first Node command to regenerate the six synthetic screenshots. For all four engine fixtures and save guards without Chrome, run `node --test` in `experimental/gui`. From the repository root, run `python -B -m unittest experimental.gfoe.test_production_layouts` for gallery geometry and endpoint isolation.

### Workspace responsiveness

Local Chrome 159.0.8154.113, 1540 × 950 CSS pixels, Python 3.11.1, pinned blueprint catalog available. Each scenario used the same synthetic open 2048² map from `bench_engine.ask(REFERENCE, 2048, 300)`, after map load. All districts placed.

| Net targets / min | Sites | Planning HTTP median (range), ms | Render median (range), ms | Pan p50 / p95, ms | Zoom p50 / p95, ms |
|---|---:|---:|---:|---:|---:|
| Iron 1,800 + circuits 900 | 6 | 497 (481–535) | 7 (7–15) | 6.9 / 7.0 | 6.9 / 7.0 |
| Iron 9,000 + circuits 4,500 | 28 | 2,052 (1,987–2,118) | 13 (12–14) | 6.9 / 7.0 | 6.9 / 7.0 |
| Iron 180,000 | 200 | 3,061 (3,052–3,120) | 50 (42–51) | 6.9 / 7.0 | 6.9 / 7.0 |

Three live POSTs per case. Resource Timing includes backend work and transfer. Rendering measures from response end to the second animation frame after the result appears, including parsing, validation, DOM updates and map drawing. Pan and zoom each sample 48 keyboard-driven animation frame intervals from Fit factory, four steps out and back. These include frame scheduling and do not measure GPU completion or guarantee interactive performance elsewhere. At 200 districts, zoom p95 was 48.7 ms before reusing the checked bank drawing within a frame. Reuse applies only to the identical validated #0 bank at 1 to under 5 pixels per tile, separately for each orientation. The planner and stored geometry are unchanged.

## Checks

From `experimental/gui`, with Node 22:

```powershell
node --test
```

The launcher tests run from the repository root on Windows, on spare ports:

```powershell
python -B -m unittest experimental.gfoe.test_launcher
```

To rebuild the fixtures from the repository root:

```powershell
python -B -m experimental.gui.fixtures.generate
```

For drawing speed, open <http://127.0.0.1:8766/tests/bench.html> while the GUI is being served and keep the tab in front.

### Historical drawing speed (pre-3B.1)

Harry's PC, 2026-12-29, 1440 × 860 window, 144 Hz display.

**Developed map, 211,367 entries.** Dragging at seven zoom levels, from the whole map to 17 pixels per tile, kept the display's full rate: 6.9 ms per frame, 7.1 ms at worst. Import took about 1.1 s and planning about 1.1 s, both including the backend.

**Synthetic, every entity in view.** Time spent in the drawing code:

| Entities | Median per frame | 95th percentile | One-time preparation |
|---:|---:|---:|---:|
| 1,000 | 0.1 ms | 0.4 ms | 2 ms |
| 10,000 | 0.2 ms | 0.4 ms | 5 ms |
| 50,000 | 0.2 ms | 0.4 ms | 10 ms |
| 200,000 | 0.4 ms | 0.6 ms | 45 ms |

This does not include the graphics card's own work. The benchmark's frame times are only valid while its window is uncovered.

## Limitations

- Tested in Chromium browsers on Windows. No touch pinch zoom. See [browser compatibility](#browser-compatibility).
- The launcher is for Windows PowerShell 5.1. Elsewhere, start both services by hand.
- Nothing has been checked in Factorio.
- The backend's `reserved`, `reuse_sites` and `expansion_sites` options have no controls yet. Cliff removal and destinations do.
- Destinations are cleared when a map is imported. Marking is off in demo mode.
- Live targets use the engine catalog. Offline demo and 0.1 compatibility keep a tested copy of the original recipes.
- The server reprocesses the map on release. Large maps can take several seconds per edit. Recovery tries at most two extra orders and can leave a partial plan.
- The engine decides which plate and steel banks fit. Unmatched layouts remain schematic. [Spatial catalog integration](../../GFOE_OVERHAUL_ROADMAP.md) and manual district creation, duplication and removal need separate approval.
- CI runs the node tests on pull requests. It does not run the browser benchmark or click through the page.

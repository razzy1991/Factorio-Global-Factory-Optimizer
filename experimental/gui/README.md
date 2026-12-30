# GFOE Practical Factory Planner v0.1

A local web page for viewing a Factorio map export, setting production targets and looking at proposed districts. Plain HTML, CSS and JavaScript with no packages and no build step.

![Two synthetic sites with the original stone furnace arrays](screenshots/entity-bank.png)

Rates are nominal. A catalog label means the core dimensions come from an existing layout. All other footprints are estimates. Construction, routes and sustained delivery remain unverified.

## Run

You need Python 3.11 or newer and a current browser. No Python packages. On Windows, from the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File .\Start-GFOE.ps1
```

[Start-GFOE.ps1](../../Start-GFOE.ps1) checks Python and both ports, starts the backend on 8765 and the page on 8766, waits until both answer and opens your default browser. Keep its window open. **Ctrl+C** there stops both services. If one of them stops, the launcher stops the other and says so.

| Option | Effect |
|---|---|
| `-NoBrowser` | Starts both services without opening the browser |
| `-Check` | Starts both, confirms they answer, stops them and exits. 0 means it worked |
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

For an editable example, leave Demo mode off. Generate a synthetic export in PowerShell and import it like a real map.

```powershell
python -B -m experimental.gui.fixtures.planner | Set-Content -Encoding utf8 "$env:TEMP\synthetic-planner.json"
```

### What the header shows

`M2.1 · commit · branch`, then the mode and the backend. Hover for the full branch and commit, which come from the running backend. The page rechecks the backend every ten seconds. **Older backend running** means an earlier copy is still open, so stop it and start again.

### Browser compatibility

Use an ordinary browser such as Chrome. In ChatGPT's internal browser, entity rendering, moving and rotating did not work correctly in Harry's Milestone 2 test, while external Chrome worked. The cause is unverified.

## Entity preview

Generate a plan with Demo mode off. **Entity view** is the default. Select a proposed district and press **Zoom to district**. At map scale the planner simplifies to boxes, then machines. Zoom closer to see inserters, belt arrows, furnace fires, assembler gears, science flasks and purple chests. Dashed internal bays are empty growth space. The header switches to [District view](screenshots/entity-district.png) without changing the plan. The old static demos have no entity geometry.

To reproduce the screenshots, import this synthetic open map. Set 3,000/min of each ore and 0% headroom. Use **New plan** to discard prior positions between examples.

```powershell
python -B -c "from experimental.gfoe.test_preview import bridge; import json; print(json.dumps(bridge(192)))" | Set-Content -Encoding utf8 "$env:TEMP\open-land.json"
```

| Example | Targets per minute |
|---|---|
| [Plate banks](screenshots/entity-bank.png) | Iron plate 900 and copper plate 900 with stone furnaces. Drag one inland, release and [rotate](screenshots/entity-turned.png). |
| [Direct insertion](screenshots/entity-circuit.png) | Electronic circuit 600. Orange gears make cable, green gears make circuits. |
| [Science](screenshots/entity-science.png) | Automation and logistic science packs 60 each |
| [Construction mall](screenshots/entity-mall.png) | Inserters 60, transport belts 60 and assembling machine 1 at 30 |

**Schematic** rows follow calculated machine counts. Belts, direct transfers and chest connections are illustrative. **Blueprint-backed** layouts use original catalog entities, without independent approval of the arrangement. **Validated** applies only to a single independently geometry-checked plate bank. Site preparation, utility connections, in-game construction and sustained production still need testing.

### Try one plate bank in Factorio

The backend reads the existing local `smelter-blueprint-catalog.json` under the sibling Railway Optimizer path in [TASKS.md](../../TASKS.md). Missing or changed entries fall back to schematics. The following command exports only the pinned original #0 bank, independent of the open plan. It checks geometry, pole wires and belt ports and stops if that bank is unavailable.

```powershell
$bank = python -B -m experimental.gfoe.entities
if ($LASTEXITCODE -eq 0) { Set-Clipboard -Value $bank }
```

Use **Import string** in Factorio and paste. The native bank is 11 × 55. Turn it clockwise once for the planner's 0° view or twice for 90°. Leave four tiles of access per side. Check port positions, coal, ore, power and output in a test world. The string contains no map coordinates for the proposed site, external connections, growth bays or schematic machinery.

## Use

1. **Import map export** and choose the export's `map.json`, or drop it on the map. The bounds and entry counts appear under the button.
2. Set targets, machines, ore limits and headroom. Rates can be `60`, `7.5` or `15/2`.
3. Open **Installed and committed capacity** to declare idle capacity or cap new machines.
4. Optional: choose **Mark on map** under a target, then click where you want it delivered. Use **Move** or drag the pin to change it, and **Clear** to remove it. Unmarked products are built by their ore supply, and the delivery trip is not counted.
5. **Generate plan**, then select a district in the list or on the map.
6. Drag a proposed district and release to check the site. **Rotate 90°** swaps width and height around the center, rounding by at most half a tile. A white outline is pending. A [red outline and reason](screenshots/planner-rejected.png) show a rejected edit. The original plan stays active. Press Esc to clear the outline. For a missing district, choose **Place 0°** or **Place 90°**, then click the proposed center.
7. **Lock** prevents dragging, rotating or automatic movement. **Generate plan** rechecks locks and manual sites first. **Unlock** allows edits again. **Reposition** explicitly returns that site to automatic search, holding other placed sites in place.
8. Select a smelter. The orange circle and dashed line identify its assigned source. Choose **Pick ore on map** and click a circled deposit, or use the list. Manual choices survive replanning. Changing ore holds existing sites. Use **Automatic source** to clear an override. Stock below a minute of demand or unknown stock triggers a warning. A deposit may be inaccessible.
9. **Undo** (Ctrl+Z) and **Redo** (Ctrl+Y or Ctrl+Shift+Z) step through up to 30 accepted changes in this session, including moves, rotations, locks, source changes and replans. One drag is one step. A new change clears the redo steps. **Save plan** downloads a local `.gfoe.json` with the map name and digest, production inputs, destinations, placements, locks and overrides. **Export report** downloads the full calculation for review. Keep both files private. Neither contains the map.
10. To [reopen](screenshots/planner-reopened.png), import the original export and choose **Open plan**. The map text must match, even its formatting. Confirm any change of request and renewed cliff consent. The backend recalculates and checks saved positions. An unmatched district, lock, ore source or illegal position leaves the previous plan intact. So does a damaged file or one from another version, and the message names the problem. [Restored example](screenshots/session-restored.jpg). **Restore inputs** reverts form edits. **New plan** explicitly starts over on the current map without placement decisions.

Trees and rocks are freely removable. Water, unscanned land, deposits, existing structures and reserves stay protected. Cliffs require consent. No action modifies a Factorio save.

| Map control | Action |
|---|---|
| Drag empty space, middle-drag, or arrow keys | Pan |
| Scroll, or `+` and `-` | Zoom |
| **Fit**, or `0` | Show all scanned land |
| Click, or `Enter` for the middle of the view | Place a destination while marking |
| `Esc` | Stop marking |

The six layer switches are saved in the page address.

## Demo mode

Demo mode shows a fixed synthetic map and lets you pick any outcome, including each error. A **DEMO DATA** banner stays up for as long as demo data is on screen, and demo exports have `DEMO` in the file name. Demo plans ignore the form.

A real request never falls back to demo data. If the backend cannot be reached, the page says so and offers a retry.

## What each result means

| Result | Meaning |
|---|---|
| Complete | Rates are feasible on paper and every new district has a proposed site |
| Partial | Rates are feasible on paper, but a district has no site or materials do not balance. The reasons are listed |
| Infeasible | Declared limits are too low. Shortages and achievable rates are listed. Footprints still show the requested rates |
| Cannot reach the backend | Not running, or not accepting this page |
| Refused, or failed | HTTP 400 or 500, with the backend's code and message |
| Does not match the API contract | The first wrong field is named, and nothing from that response is shown |

## Files

| Path | Purpose |
|---|---|
| `src/api.mjs`, `src/schema.mjs` | Requests, and checks on every response. See [API.md](API.md) |
| `src/request.mjs`, `src/rational.mjs` | Recipe catalog, form checks and exact rates |
| `src/importer.mjs` | Map export checks |
| `src/destinations.mjs` | Destination pins and their explanations |
| `src/viewport.mjs`, `src/raster.mjs`, `src/renderer.mjs`, `src/hit.mjs` | Map drawing and picking |
| `src/results.mjs`, `src/inspector.mjs`, `src/controls.mjs`, `src/app.mjs` | Results, panels and page wiring |
| `src/planner.mjs` | Site decisions, map identity, saved plan checks and replay checks |
| `src/history.mjs` | Undo and redo |
| `src/identity.mjs` | Milestone, commit and connection status |
| `src/demo.mjs`, `fixtures/` | Fixed demo mode and separate synthetic planner map generator |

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

### Measured speed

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
- The recipe catalog is a copy of `experimental/gfoe/recipes.py`. A test fails if products or ingredients differ.
- The server reprocesses the map on release. Large maps can take several seconds per edit. Recovery tries at most two extra orders and can leave a partial plan.
- Exact single-bank footprints cover 900 iron or copper plates/min or 180 steel/min using stone furnaces. Full compatible 48-furnace strips can repeat within the estimated district. Smaller strips use schematic rows. Existing saves reopen with the original footprint rules. New saves also record dimensions so a lock cannot silently change size.
- CI runs the node tests on pull requests. It does not run the browser benchmark or click through the page.

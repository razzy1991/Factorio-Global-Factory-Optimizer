# GFOE Graphical Preview 0.1: frontend

A local web page for viewing a Factorio map export, setting production targets and looking at proposed districts. Plain HTML, CSS and JavaScript with no packages and no build step.

![Partial demo plan with a district selected](screenshots/partial.jpg)

A plan here is nominal arithmetic with estimated footprints. It is not a verified build, route or sustained production rate.

## Run

You need Python 3.11 and a current browser. Run both commands from the repository root, each in its own terminal.

GUI:

```powershell
python -m http.server 8766 --bind 127.0.0.1 --directory experimental/gui
```

Planning backend:

```powershell
python -B -m experimental.gfoe.api
```

Open <http://127.0.0.1:8766>. If the backend is not running, only demo mode works. After updating the files, reload with Ctrl+F5.

Map labels and district details show the orientation of the estimate. A 90° turn
swaps the footprint dimensions, including growth space. A 0° estimate keeps the
original dimensions. The angle describes the estimated rectangle only.

## Use

1. **Import map export** and choose the export's `map.json`, or drop it on the map. The bounds and entry counts appear under the button.
2. Set targets, machines, ore limits and headroom. Rates can be `60`, `7.5` or `15/2`.
3. Open **Installed and committed capacity** to declare idle capacity or cap new machines.
4. Optional: choose **Mark on map** under a target, then click where you want it delivered. Use **Move** or drag the pin to change it, and **Clear** to remove it. Unmarked products are built by their ore supply, and the delivery trip is not counted.
5. **Generate plan**, then select a district in the list or on the map.
6. **Export JSON** saves the request and the full response, including partial and infeasible plans. The map is left out.

| Map control | Action |
|---|---|
| Drag, or arrow keys | Pan |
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
| Complete | Rates are feasible on paper and every new district has an estimated site |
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
| `src/demo.mjs`, `fixtures/` | Demo mode. Every fixture has `"_demo": true` |

## Checks

From `experimental/gui`, with Node 22:

```powershell
node --test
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

- Tested in one Chromium browser on Windows. No touch pinch zoom.
- Nothing has been checked in Factorio.
- The backend's `reserved`, `reuse_sites` and `expansion_sites` options have no controls yet. Cliff removal and destinations do.
- Destinations are cleared when a map is imported. Marking is off in demo mode.
- The recipe catalog is a copy of `experimental/gfoe/recipes.py`. A test fails if products or ingredients differ.
- Unplaced districts are listed with reasons, but cannot be drawn because they have no position.
- CI runs the node tests on pull requests. It does not run the browser benchmark or click through the page.

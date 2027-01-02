# Shared map exporter 0.6.0

For Factorio 2.1 on Nauvis. Install [map-exporter_0.6.0.zip](map-exporter_0.6.0.zip) in the Factorio mods folder and enable it. Disable older map-exporter versions. Back up the save first. GFOE hosts future shared development. FRO can keep using its bundled exporter.

1. Click **Export map** in the top toolbar. Choose player, spawn or custom world coordinates. The center chunk and radius on each side give a square of (2 × radius + 1) chunks, each 32 tiles wide.
2. Select a preset or type an integer from 2 to 128. The first export uses existing terrain only. Settings are saved per player in the save. Generation requires a fresh confirmation each time. It creates permanent terrain and can be slow. Cancel stops future batches.
3. Optionally enable the screenshot atlas. Use radius 110 or less. Wait for the PNGs alongside the manifest. Images can extend beyond the target and reflect the completion tick.
4. Click **Export**. Closing the window leaves the job running. Reopen it to see progress or cancel. Keep the game running until completion. Load `script-output/regional-export/<id>/map.json` through the existing GFOE map import or FRO map loader. On Windows the default root is `%APPDATA%\Factorio`.

The GUI scans 16 chunks per tick, or one at a time for generation. The final sort and JSON write can pause the game. Entities can move during a scan. All Format 2 layers travel together to protect infrastructure. The exporter records entity geometry, force and direction, but lacks machine recipes, module slots, priorities, circuit settings and inventories. Unknown chunks remain blocked. GFOE limits map requests to 64 MiB and 64 million tiles. Radius 128 exceeds the tile limit. Replaying the same save at the same tick may reuse a deterministic identifier.

## Provenance

Ported from [FRO bridge/map-exporter_0.5.0.zip](https://github.com/razzy1991/Factorio-Railway-Optimizer/blob/6e1571befba96628707b569e7df83c7529c78572/bridge/map-exporter_0.5.0.zip), SHA-256 `4d45f0fe4db587e3df9715d924861b316d472924b8bfe98b9c7cf9d8cbd9baa9`. The archive contains no license file. Original author metadata and profile retained. Format 2 retains the upstream exporter_version 0.5.0 for compatibility.

## Checks

Factorio 2.1.23, disposable seed 123, headless RCON. Tested both export commands and all-generated mode. The radius-16 export covered 196 generated and 893 missing chunks. A temporary Lua harness exercised radius and coordinate validation, a negative center, batch boundaries and one explicit generation request. GFOE normalized the resulting maps. Run `python -m unittest experimental.gfoe.test_map_export` from the repository root.

Graphical interaction, screenshots, cancellation and mid-job save/load remain unverified. No FRO browser session was run.

## Original console reference

# Map Exporter 0.5.0

Install ZIP in Factorio mods folder, replacing older version.

- `/export_rail_map 64 player existing` exports a 129x129 chunk target, only generated chunks.
- `/export_rail_map all player existing` exports all generated Nauvis chunks.
- `/capture_region 0.0625 2048 preview` estimates regional screenshot count and raw image memory.
- `/capture_region 0.0625 2048 capture` requests regional overview images.
- Repeat with 0.125 or 0.25 for separate higher-detail layers, subject to 64-image cap.
- Existing local atlas commands remain available.

Outputs: script-output/regional-export/<dataset-id>/map.json and separate atlas directories. Upload map and complete overview atlas folder. Screenshot coverage may extend past target bounds; missing chunks remain unknown in JSON. Captures are separate snapshots and can differ in tick. Large scans are synchronous and may pause game. No automatic terrain generation in default mode; explicit generate option remains available. Existing mode does not mean charted by player. Runtime testing required. The viewer does not yet load regional tiles dynamically.

## Previous command reference (v0.4.0; old defaults and paths superseded)
# Map Exporter 0.4.0 — rail optimization snapshot

A **read-only** mod extending your original `map-exporter_0.1.1` for Factorio 2.1 / Space Age. It does not construct rails, alter the factory, or schedule trains.

## Installation

1. **Back up your save.** Remove or disable any old map-exporter version so only one version of this mod is installed.
2. Place `map-exporter_0.6.0.zip` in your Factorio `mods` folder and enable it in the game's Mods menu.
3. Load the Nauvis save; stand roughly in the **center of your existing factory**.
4. Open the in-game console (`~`) and enter:

   `/export_rail_map 20 player existing`

5. The new JSON is written to Factorio's **user data** `script-output/nauvis-rail-map-<seed>.json` (for Windows normally `%APPDATA%\Factorio\script-output\`). Upload that file to the planner.

## Command options

`/export_rail_map [radius_in_chunks] [player|spawn] [existing|generate]`

- **Default:** `/export_rail_map 20 player existing` — center on player, scan only generated chunks, maximum 30 chunks in each direction. A radius of 20 covers up to a 1312×1312 tile square, depending on center alignment.
- **Around spawn:** `/export_rail_map 20 spawn existing`
- **Reveal ungenerated terrain:** `/export_rail_map 20 player generate` — may pause the game significantly. Does not merely read the existing discovered world.
- **Legacy:** `/export_map 12 spawn generate` — retains the original console defaults/output name, but writes the extended version-2 schema.

Both commands overwrite their corresponding output file. Consider starting with radius 12 to test performance, increasing to 20–30 if your ore patches are distant. Changing your position and re-running `player` scans another region; exports are snapshots, not automatically merged.

## Exported JSON fields

- Terrain/resource snapshot: `resources`, `cliffs` (now with footprints), `enemy_spawners`, `rocks`, `tree_cells`, `water_cells`, `map_gen_settings`.
- **`water_runs`**: tile-accurate horizontal runs `{x,y,n,name}` (covers tiles `x` through `x+n-1` inclusive); `water_cells` is retained for older apps. Landfill can be costed at tile resolution.
- **`rails`**: entity name/type, exact position, direction, orientation, collision footprint and secondary footprint, and where supported, **front/back rail-end and legal signal anchor locations**.
- **`rail_supports`**, **`rail_signals`**, **`train_stops`**: ramps/supports, regular vs chain signals, signal rail connections and layers, station names, station-connected rail IDs, train limits.
- **`rolling_stock`** and **`trains`**: physical locomotives/wagons and train compositions; simplified station-name schedules (not interrupt logic).
- **`structures`**: existing player/other-force buildings and infrastructure with bounding boxes; use these as construction avoidance zones. Includes belts, inserters, pipes, buildings, etc. Does **not** mean every structure is a hard obstruction: determine precise placement rules in the planner.
- **`entity_ghosts`**: existing planned entities, including planned rails; not treated as constructed rails.
- **`center`, `bounds`, `generated_chunks`, `chunks_missing`**: scan context and coverage. Unscanned/un-generated tiles are **unknown**, not free buildable land.
- `format_version: 2` and `exporter_version: "0.4.0"` distinguish the upgraded file.

Bounding boxes `box` / `secondary_box` are compact `[left, top, right, bottom]` in world tile coordinates. `id` is the in-save entity unit number and is not stable across new saves. A missing rail-end field means no geometry information was returned for that piece.

The ZIP includes `rail-optimizer-profile.json` as a reference profile for the planned external app. Factorio ignores this file; it does **not** configure trains or change your factory.

## Scope and constraints

- The export is an **actual save snapshot**, not an exact reconstruction based solely on the map seed. Trees/rocks/resource depletion and player construction evolve as you play.
- Large scans may visibly pause Factorio because the console command scans synchronously. Use smaller radius first.
- Surface is **Nauvis only**. If the player is on another surface, use `spawn` or return to Nauvis.
- It does not provide precise rail *building legality*, simulation-derived travel time, or valid new intersection blueprints by itself. Those require the planner's Factorio 2.x rail geometry / placement validation and a signaling algorithm.
- The app should assume **right-hand traffic on a bidirectional network of two parallel one-way tracks**, with chain signals at junction entries, regular signals after exits, and sections longer than the selected train length. These are *planner* requirements, not exporter behavior.
- Default planner train: **1 locomotive + 4 cargo wagons**, but configurable in the app. Use a **balanced cost/time/expandability** score, keeping future branches and trunk sharing in view. These choices are deliberately not hard-coded into the map JSON.


## Native screenshot capture (v0.4.0)

Commands (no /c required):

- `/capture_factory 0.5 2048 2048` — single midday test image.
- `/capture_factory_at -200 0 0.5 2048 2048` — single image at a coordinate.
- `/capture_factory_atlas 3 0.5 2048 2048` — atlas centered on player.
- `/capture_factory_atlas 3 0.5 2048 2048 149 5` — atlas centered explicitly.

All screenshots force midday (0.0), hide clouds/fog, and use a consistent water animation tick within each atlas. No surface time is changed. Single-image commands retain their original filenames and may overwrite earlier single images.

Each atlas is requested in `script-output/factory-atlas/<capture-id>/` with individually prefixed PNGs and `atlas-manifest.json`. Upload the entire folder as one ZIP after all images are present. Capture IDs combine seed, tick, player index and persistent sequence; reloading an earlier save or using a separate save with identical state could reuse an ID, so archive each completed folder before recapturing from a rollback.

Manifest records seed, surface, center, tick, zoom, nominal pixels/tile, resolution, grid, integer pixel stride, overlap, mosaic dimensions, world bounds and per-image centers/bounds/pixel offsets. Pixel offsets are top-left positions in the stitched image; +x right, +y down. Bounds describe requested camera geometry, not verified rendered geometry. Use the offsets rather than concatenating full screenshots. Default coverage is 5530 x 5530 pixels (345.625 x 345.625 world tiles at zoom 0.5). Existing map JSON schema remains version 2. Imagery coverage is independent of map scan coverage.

Manifest records screenshot requests, not confirmed file writes. Verify image count and dimensions and calibrate against recognizable world anchors. Large captures may consume substantial RAM. No runtime test in Factorio has been performed. The external atlas viewer must be updated separately to consume the manifest.

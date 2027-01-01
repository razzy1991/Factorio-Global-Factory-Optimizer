# GFOE · Production-driven factory workspace

A local web page for viewing a Factorio map export, setting production targets and looking at proposed districts. Plain HTML, CSS and JavaScript with no packages and no build step.

![Reference factory on the synthetic basin](screenshots/workspace.png)

Rates are nominal. A catalog label means the core dimensions come from an existing layout. All other footprints are estimates. Construction, routes and sustained delivery remain unverified.

## Factory diagnostics v0.1

Generate a plan and use **Factory health** above the district editor. Select a
count to cycle through the matching districts or links. Choose **Locate on map**
to inspect a specific result. **Normal factory view** removes the overlay.
The view follows the last accepted plan and works in both entity and district views.

- [Production utilization](screenshots/diagnostic-production.png) compares achievable and requested output. Green meets the request at full capacity. Blue meets it with spare installed capacity. Red falls short. Counts cover placed districts only. Selecting a district shows all three rates per minute. For districts without a matched schematic, the display uses the instance output and capacity and the same operating fraction as belt allocation.
- [Logistics throughput](screenshots/diagnostic-logistics.png) needs **Generate Belt Routes**. Keep **Show routes** checked and click a belt to inspect the link. Blue is under 50% of tier capacity, green is 50% to under 100%, and amber is saturated. The router supplies each tile's load, including shared segments. The bottleneck count covers internal links with unmet demand. Red endpoints have no connection on that link. Pink endpoints have a partial connection. The panel gives the router's reason.
- [Connectivity](screenshots/diagnostic-connectivity.png) checks internal links. Red marks a missing connection or site. Yellow marks a partial connection or upstream gap. Green means the proposed internal chain is complete. Gray means external endpoints only. Raw supply, existing production and final targets are outside the routing check.
- [Placement conflicts](screenshots/diagnostic-overlap.png) lists districts without sites and the current placement rejection. Overlaps, protected or reserved space and invalid terrain use the backend's reason. Escape dismisses a rejected move. A district without coordinates has no map highlight.

Route counts return to **unknown** after a tier change or invalidation, even
if some belts remain visible. Connected rates describe proposed paths. Sustained
delivery is unknown. Missing belts do not change the engine's production rates.

Run the [belt routing replay](#belt-routing-v03a) servers on 8865 with stand-in
banks and 8866 for the GUI. From the repository root, run
`node experimental/gui/verify-diagnostics.cjs` with Playwright and Chrome
(or set `CHROME_PATH` to Chromium). Add `--screenshots` to refresh the four
synthetic views.

## Blueprint Library

Open **Blueprint Library** in the header with the local backend running.
Use **Import files** or **Paste string** for a blueprint or nested book.
Search and filter across libraries, select a source copy, then use **Copy string**
or **Export .txt**. Scroll to zoom, drag to pan and hover to inspect a footprint.
The panel keeps its own local catalog. Imports never change the current plan.
**Place on map** puts the selected blueprint on the planner map, see below.

[Storage, limits and replay](../gfoe/BLUEPRINTS.md) · [Entity preview](screenshots/library-assembly.png) · [Unknown footprints](screenshots/library-footprints.png)

## Place blueprints by hand

Import a map, open **Blueprint Library**, pick a blueprint and choose **Place on map**.
The library closes and the blueprint follows the pointer in whole tiles. It turns red,
with the reason above the map, where it cannot go. Click to place it. You can do this
before or after generating a factory.

**A placed blueprint always reserves space.** Automatic districts and belt routes stay off it.
A supported one also [counts toward production](#blueprints-that-count-toward-production).

| [Placed beside a factory](screenshots/placement.png) | [Refused on water](screenshots/placement-refused.png) | [Turned 90°](screenshots/placement-turned.png) |
|---|---|---|
| [Estimated footprint](screenshots/placement-estimated.png) | [Missing from the library](screenshots/placement-missing.png) | |

Click a placed blueprint to select it, or drag it to move it.

| Key | Action |
|---|---|
| `R`, `Shift+R` | Rotate clockwise or counterclockwise. A selected district switches between 0° and 90° unless it is locked |
| `Q` | Copy the selected blueprint, then click to place the copy |
| `Delete` | Delete the selected blueprint |
| `Esc` | Cancel placing or dragging |

The keys do nothing while you type, while the library is open, or with Ctrl, Alt or Meta held.

- **Refused ground.** Districts and their access space, other placed blueprints, water,
  resources, existing structures with the planner's own clearance, reserved land,
  unscanned land, and cliffs unless **Allow cliff removal** is on. A move or turn that does
  not fit leaves the blueprint where it was.
- **Placing changes no district.** Nothing is sent to the backend until the next plan or edit.
  **Replan factory** can still move automatic
  sites, as before. Belt routes under a newly placed blueprint are dropped. Generate them again.
- **Estimates** have a dashed outline, a hatched fill and the word Estimated. The library does
  not know the exact size of every entity, so the real blueprint may need more or less space.
- **Undo, redo and saves** include placements. A plan with blueprints is saved as
  `gfoe-planner/0.4`, which older versions refuse to open. Without any, the format is
  unchanged, and older saves still open. **Save plan** needs a generated factory.
- **Missing blueprints.** The save holds a library ID, name and rectangle, not the blueprint.
  If the library no longer has it, the rectangle stays reserved and the page says so.
- **Limits.** Up to 64 reserved areas, the backend's limit. Placements do not check whether
  entities can be built, powered or connected, and are not exported to Factorio.

### Blueprints that count toward production

Place a blueprint, then **Generate** or **Replan factory**. The engine checks it, and its output
replaces new machines. Select it to see its rate, needs and belt ports, or why it does not count.
The overview lists every placed blueprint.

| [Counted](screenshots/production-counted.png) | [Belt from its output to a district](screenshots/production-belt.png) |
|---|---|

- **Supported.** Electric furnace columns for iron or copper plates, and advanced circuit assemblers.
  [Full rules](../gfoe/API.md#blueprint-production-integration-v01). Everything else reserves space only.
- **Saved revision.** Furnaces do not store a recipe, and a belt connects only to ports someone confirmed.
  Save both with the [annotation tool](../gfoe/intelligence/README.md#blueprint-annotations), then
  select the placed blueprint and open **Saved revision**. Pick a product and rate, newest first,
  then **Replan factory**. Unavailable revisions are disabled. Copies keep the key.
  Paste a key manually if needed. Choose **Original settings** or clear the key to remove the revision.
  If the list is empty, check the source copy. Close and reopen it after saving new revisions.
  If the request fails, use **Retry** or paste the key.
- **Only Generate and Replan start counting.** Until then the overview says which blueprints are
  missing from the plan, and other edits keep the current numbers. If you delete or change one the
  plan counts, replan or undo before saving or editing districts. Moving one changes no rate.
- **Locked districts.** If a blueprint makes a locked district unnecessary, the replan is refused and
  names it. Release it and replan. Once you have added districts yourself, it stays instead.
- **Saves** keep the key and which blueprints the plan counted, so reopening gives the same plan.
  Older saves reopen with space only. Replan to count their blueprints.
- **Rates are modeled.** Power, inserters and delivery are assumed, and nothing was checked in Factorio.

To verify, start both servers as below with another **new, temporary** library, set
`$env:GFOE_CHECK_LIBRARY` to that file and run `node experimental/gui/verify-blueprint-production.cjs --screenshots`.

### Verify blueprint placement

Uses synthetic blueprints and a **new, temporary** library, never your own. From the
repository root, with the [Playwright setup](#verify-3b1):

```powershell
python -B -m experimental.gui.fixtures.standin --port 8865 --blueprint-catalog "$env:TEMP\gfoe-placement.sqlite3"
python -m http.server 8866 --bind 127.0.0.1 --directory experimental/gui
node experimental/gui/verify-placement.cjs --screenshots
```

## Draw belts by hand

Generate a factory, then choose **Draw belts** above the map or press `B`. Pick a tier and
click a start tile, each corner and the end. Click the last tile again, press `Enter` or
choose **Finish** to keep the belt. Dragging draws one leg. Arrows show the direction of flow.
While the tool is open, markers show the ports a belt can connect to.

**Your belts are yours.** Planning and automatic routing never delete, move or change them.
They have a white edge, orange when selected. Proposed routes have none.

| [Two districts](screenshots/manual-district.png) | [A district and a blueprint](screenshots/manual-blueprint.png) | [With automatic routes](screenshots/manual-routes.png) |
|---|---|---|
| [Broken by a move](screenshots/manual-broken.png) | [Statuses in Factory health](screenshots/manual-diagnostics.png) | |

| Key | Action while drawing |
|---|---|
| `U` | Make the next leg an underground pair. Basic spans 4 tiles, fast 6, express 8 |
| `R` | Turn the corner the other way |
| `Esc` | Cancel the belt, then close the tool |
| Middle drag | Pan |

Click a belt to change its tier, extend, shorten, reverse or delete it. `Delete` works too.
Starting on the last tile of a belt extends it. Undo, redo and saves include belts.

- **Connections** follow tiles and directions, never distance. A belt connects when it covers
  the port's access tile and runs the right way. Material is **verified** only when both ends
  name one and the same item.
- **Blueprint ports** count only when the plan reports them as verified. That needs a
  [saved revision](#blueprints-that-count-toward-production) naming the port. Otherwise a belt
  beside a blueprint is marked Disconnected.
- **Refused.** Water, cliffs without consent, resources, existing structures, districts outside
  their port lanes, blueprints, other belts, and tunnels that are too long, turned or interleaved
  with another pair of the same tier. Nothing is added and the reason is shown.
- **Automatic routes** go around or under your belts. A link your belt already serves is not
  routed again. An open end that carries a needed item may be continued. If a belt is in the
  way, the report names it.
- **Moves.** Belts stay where they are when a blueprint or district moves, and the page names
  those that lost a connection. **Replan factory** can move unlocked districts. Lock the ones
  your belts use first.

**Factory health → Manual belts** lists each belt with its worst problem:

| Status | Meaning |
|---|---|
| Illegal | The ground or a tunnel no longer allows it |
| Wrong way | Runs against a port or head-on into another belt |
| Incompatible | Carries an item its destination does not take, or mixes items |
| Disconnected | An end reaches nothing. Names the port it last reached |
| Tier bottleneck | A faster belt would carry more |
| Insufficient capacity | The belt inside a module is the limit. A faster belt here does not help |
| Unverified | Connected, but an end takes several items |
| Connected | Both ends fit. Loads are planned, delivery is unverified |

### Limits of hand-drawn belts

- Blueprint ports need a supported blueprint and a saved revision that names them.
- Belts cannot connect to belts already on the map, and keep one tile away from structures.
- No splitters by hand. Belts that join add up their planned loads. Nothing is propagated further.
- Automatic routes continue only open ends with a single source. Side-loading onto an underground
  end is not counted.
- The planner accepts 64 reserved areas in total. Blueprints the plan does not count yet
  come first, then the longest straight belt runs. The page says when some are left out. Routes avoid every belt regardless.
- **Save plan** needs a generated factory. Lanes, power, buildability and behavior in Factorio are
  unverified, and belts are not exported to the game.

### Verify hand-drawn belts

Start both servers as in [Verify blueprint placement](#verify-blueprint-placement), with another
**new, temporary** library, then run `node experimental/gui/verify-manual-belts.cjs --screenshots`.
The engine and map are the live synthetic ones. The script adds a port report for its gear mall,
which the engine does not support. The production check above uses real ports.

## Interactive Factory Expansion (3C.2)

Generate a factory with at least one supported target. In **Add production
district**, choose a product from the active catalog and enter its desired
output in items/min. Select a district on the map or in **Districts** to see its
origin and the **Duplicate district** and **Remove district** actions. An
explicit district is a player addition or copy. A manual site is a position you
chose for any district.

Adding explicit capacity can replace automatic capacity at the same targets.
Output above demand appears as **Surplus** in the production balance and still
draws upstream ingredients. The overview also shows installed and placed
machine capacity, internal demand, ore requirements and unmet targets. Removing
a district may cause the engine to propose automatic replacement if the targets
still need it.

Locked, protected, built, fixed and ore-assigned districts show why Remove is
disabled. Unlock an editable lock, use **Reposition** to release a manually
fixed site, or select **Automatic source** to release an ore override. A
declared built or protected site stays held.

A refused edit (HTTP 400) keeps the previous plan. A **Partial** plan lists
unplaced districts and their reasons. An **Infeasible** result (HTTP 422) lists
the production deficits. Both appear in the workspace and can be undone. After
an edit, the workspace drops affected belts, including merged routes and those
crossing changed footprints. **Generate Belt Routes** recalculates the full
proposal. Undo and redo restore production and site decisions. Generate routes
again after switching history or reopening a plan.

Managed saves use `gfoe-planner/0.3`. Reimport the exact same map, then choose
**Open plan**. The workspace rechecks the saved decisions with the backend.
Unmanaged plans use 0.2. Plans with [placed blueprints](#place-blueprints-by-hand) use 0.4. Existing 0.2 files and the 0.1 inputs migration remain
supported. Saves exclude map contents and generated routes.

### Verify 3C.2

Start the [live backend and GUI](#run) using default ports 8765 and 8766. With
Playwright and Chrome available, run from the repository root:

```sh
node experimental/gui/verify-management.cjs
```

Set `CHROME_PATH` to use a different Chromium executable. Add
`--screenshots` to save the synthetic workspace captures. The test imports the
shared public reference fixture and uses the browser to:

1. Generate net targets of 1,800 iron plates and 900 circuits/min. Lock
   `iron-plate-1`. Add 900 plates/min and 900 circuits/min.
2. Duplicate the circuit district. Check 900 circuits/min surplus, 3,600 iron
   ore/min and 2,700 copper ore/min. Remove the copy and undo and redo the removal.
3. Move and rotate the explicit circuit district. Generate belt routes. Save,
   reload, import the same map and open the save. Check the locked bank and
   the manual site.
4. Cap iron ore at 1,800/min for HTTP 422 with target deficits of 600 plates
   and 300 circuits/min. Undo. Try an excessive rate for HTTP 400 and a large
   circuit district for partial placement. Confirm the previous complete
   factory is recoverable and a delayed response cannot replace a newer edit.


## Belt routing v0.3a

In connected mode choose **Try sample map**, keep **Plates + circuits**, generate
the factory and click **Generate Belt Routes**. Fast belts are selected. The routes
appear first, then a comparison of every available tier. Zoom in for arrows. Belts
are drawn in their tier's color, splitters as pink blocks two tiles wide, tunnels with
a light entrance, a violet exit and a dashed line between them. Purple belts bridge repeated
modules. **Show routes** toggles the routes. A changed tier, stale request or
replacement plan clears the proposal. Routes and tiers never change placement, sizes,
identities, locks, history, saves or exports.

| [Whole factory and tier comparison](screenshots/belt-routes.png) | [Splitter merging two copper banks](screenshots/belt-splitter.png) | [Basic belts, shortfall and advice](screenshots/belt-tiers.png) |
|---|---|---|
| [Tunnel under the iron route](screenshots/belt-crossing.png) | [Fast module belts beside a basic bank](screenshots/belt-bridges.png) | [One copper bank feeding two circuit districts](screenshots/belt-branch.png) |

**Logistics belt and `policy.belt`.** They are two different things. `districts.policy.belt`
is the planner's unit, 900 items/min on a basic belt. It sizes districts and stays
basic. The **logistics belt** selected here only affects this view:

| Belts | Tier |
|---|---|
| Routes between districts, with their tunnels and splitters | Selected |
| Lanes inside matched schematic modules and the bridges between them | Selected |
| Checked smelter banks | Always basic, so each bank port carries at most 900/min |
| Estimated rows without ports | Drawn basic, not part of any calculation |

**Links and loads.** [Connection planning](src/belts.mjs) takes the engine's links and
caps them by each district's remaining output and input, scaled down when production
is limited. Each port knows what its belt carries and what its modules use, and a
route respects both. `ports_required` gives the basic capacity, scaled here to the tier.

**Merging.** When an entry is already fed, another source of the same item can join
any belt leading to it. The path search ends behind a splitter that replaces one
belt tile and covers the tile beside it. The rules follow Factorio:

- The belt runs straight before, through and after the splitter. The joining belt
  enters the second half from directly behind.
- The splitter's second half and the end of the joining belt stay outside every
  district, on ground a surface belt could use.
- Nothing is connected to the splitter's second output. The tile ahead of it is held
  free of belts, so no item can leave there.
- Everything behind a merge adds up on the shared belt and must fit its tier, the
  entry and the modules. The connected total counts each source once.

**Branching.** An output that already feeds a belt can feed more districts, or a second
entry of the same one. The branch leaves through a splitter under the same rules, turned
around: nothing may enter the splitter's idle half. A belt branches only before anything
joins it and is joined only after its last branch, so everything at a splitter has one
source or one destination. The shared stretch carries the sum and counts once.

**Splitter priority.** Splitters share evenly, which starves a district when rates differ.
Banks of 900 and 900 serving 1,200 and 600 would deliver 1,200 and 450. The report names
the side to give priority at each splitter that needs it. The preview entities carry it as
`output_priority` or `input_priority`. With all links connected and full supply, every
district then settles at its planned rate in a steady-flow model of the finished belts.

**Clear exits.** The first tile outside every port with a link is kept free until its own
route uses it, including ore entries and target outputs. Tunnels may still pass below.

**Joined modules.** The backend [bridges the gaps](../gfoe/API.md#post-apiengineplan)
where a lane runs straight through a module on a row of its own and the gap is clear.
The chain has one port at its open end. The report lists what each module gets in
flow order and the busiest belt. Once a belt is full, later modules show as unmet.
Lanes that cannot be joined keep a port per module and the report says why.

**Unmet throughput** is split by cause.

| Cause | Meaning | Does a faster tier help? |
|---|---|---|
| Belt capacity | A belt that follows the tier is full while modules want more | Maybe, see below |
| Unchanged basic belts | The belt inside a checked bank is full | No |
| Module capacity | The modules use or make no more | No |
| Port availability | No usable port, or lanes left apart | No |
| Blocked ground | No clear approach, path or room for a splitter | Not claimed |
| Search limit | The search stopped before an answer | Not claimed |
| Allocated supply | The plan produces less than requested | No |

Every tier is routed completely, so the comparison and the advice are results, not
estimates. Only a link short of belt capacity gets advice: the lowest tier at which no
link sharing its ends lacks belt capacity, and what would still be unmet there.

**Route order.** Accepted paths block later ones, so up to six link orders are tried:
the engine's, its reverse, the largest links first, and retries that move links
without a path to the front. Most connected throughput wins, then fewest entities.

**Path search.** [Weighted A*](src/belt-grid.mjs), Manhattan distance times 1.2, cost
10 per tile, 4 per turn and 40 per tunnel. One search takes at most 60,000 steps and
a whole proposal 240,000 per tier. The report says when a limit stopped it, which is
not proof that no path exists.

**Tunnels.** Basic, fast, express and turbo pairs span up to 4, 6, 8 and 10 tiles. The
game export lacks this distance, so the table is fixed. Speeds come from the loaded
game data. Without it fast and express assume two and three times basic. Turbo appears
only when the data lists it. An entrance is fed from behind and an exit runs straight
on. Spans of one tier on one line never touch. A tunnel may pass only under belts and
proposed splitters. Water, cliffs, structures, existing splitters, rails, reservations,
ore and districts block it as they block surface belts. Existing underground belts are
never spanned, and never cut off from a possible partner.

### Limitations

- A chain has a single feed point.
- When supply is short, connected totals hold but districts may share it differently from
  the report. Priorities follow the full plan.
- A chain whose open end faces a reserved growth bay has no usable port.
- Mixed-item lanes and districts without ports are not routed.
- Bounded search over a few orders. A better layout may exist.
- Rates are planned loads. Inserters and uneven lanes are not modeled. A belt loaded on
  one side only, such as the circuit output, carries half its rated speed in the game.
- No route or splitter was tested in Factorio, and sustained delivery is unverified.
  Routes and bridges are not exported.

### Results against earlier versions

Synthetic plans with stand-in banks, internal links only. v0.2b and v0.3a ran on the same
machine with Node 22.24, median of 5 and 7 runs including map occupancy.

| Synthetic plan | Tier | v0.2b connected | v0.3a connected | Requested per min | v0.3a unmet by cause | Splitters | Routing, ms |
|---|---|---:|---:|---:|---|---:|---:|
| Reference, 6 districts | Basic | 1,800 | 1,800 | 2,250 | 450 belt capacity | 0 | 132 to 108 |
| | **Fast** | 2,250 | 2,250 | 2,250 | none | 1 | 131 to 110 |
| Iron 9,000 + circuits 4,500, 28 districts | Basic | 8,100 | 9,000 | 11,250 | 2,250 belt capacity | 0 | 197 to 305 |
| | **Fast** | 8,550 | **11,250** | 11,250 | none | 5 | 410 to 440 |
| Iron 18,000 + circuits 9,000, 85 districts | **Fast** | 2,250 | 6,750 | 49,500 | 36,000 ports, 6,750 search limit | 22 | 950 to 989 |
| Same targets after v0.3b, 55 districts | Basic | | 18,000 | 22,500 | 4,500 belt capacity | 0 | 566 |
| | **Fast** | | **22,500** | 22,500 | none | 10 | 866 |

Express connects as much as fast. In the 28-district plan all five circuit districts are
fully fed, up from two. Clear exits alone reach 10,350. With 85 districts no circuit
district was fed: all ten were estimates without ports, which routing cannot change. The
planner now [keeps cable beside its circuits](../gfoe/PRODUCTION_LAYOUTS.md#cable-beside-circuits),
so the same targets need 55 districts, less belted material, and connect fully on this map.
The search limit was reached there, so larger plans may not. [The design](../../docs/BELT_ROUTING_V0.3_DESIGN.md) explains why.

#### v0.2b and earlier

Same requests. v0.2a and v0.2b ran on the same machine with
Node 22.24, median of 15 runs including map occupancy. v0.2a connected the same
amount in every tier. v0.1 connected 270, 1,350 and 1,125.

| Synthetic plan | Version, tier | Connected / requested per min | Unmet by cause | Routes | Route entities | Tunnels | Splitters | Routing, ms |
|---|---|---:|---|---:|---:|---:|---:|---:|
| Reference, 6 districts | v0.2a | 1,800 / 2,250 | 450 needs a merge | 2 | 309 | 1 | 0 | 26 |
| | v0.2b basic | 1,800 / 2,250 | 450 belt capacity | 2 | 309 | 1 | 0 | 94 |
| | **v0.2b fast** | **2,250 / 2,250** | none | 3 | 415 | 1 | 1 | 102 |
| | v0.2b express | 2,250 / 2,250 | none | 3 | 415 | 1 | 1 | 103 |
| Iron 9,000 + circuits 4,500, 28 districts | v0.2a | 7,200 / 11,250 | 3,150 needs a merge, 900 blocked | 9 | 1,167 | 1 | 0 | 145 |
| | v0.2b basic | 8,100 / 11,250 | 1,800 belt capacity, 900 blocked, 450 ports | 11 | 1,257 | 1 | 2 | 173 |
| | v0.2b fast | 8,550 / 11,250 | 1,800 blocked, 900 ports | 11 | 1,389 | 3 | 2 | 383 |
| | v0.2b express | 8,550 / 11,250 | 1,800 blocked, 900 ports | 11 | 1,389 | 3 | 2 | 378 |
| Iron 18,000 + circuits 9,000, 85 districts | v0.2a | 2,250 / 49,500 | 47,250 | 10 | 2,455 | 9 | 0 | 691 |
| | v0.2b, every tier | 2,250 / 49,500 | 42,750 ports, 4,500 blocked | 10 | 2,455 | 9 | 0 | 765 to 815 |

In v0.2b's reference plan copper 900 and 450 met at (−17, −29), just outside the circuit
district, and 1,350/min enters the chain. The other links are unchanged from v0.2a.
In the 28-district plan the 900 for ports are copper banks that would have to split
one output between two circuit districts. In the largest plan 36,000 of the 42,750 go
to districts without a compatible port and 6,750 would need a split output. The
search limit stopped it after three orders.

Routing runs in a worker. In headless Chromium 159 with 85 districts the selected tier
appeared after 1.03 to 1.07 s and the comparison after 2.5 to 2.6 s. While panning
during those runs the longest frame was 16.8 ms, the same as without routing at 60 Hz.

### Verify belt routing

`node --test` in `experimental/gui` covers the rules without private files. Two tests
follow every item through the finished entities on 250 random maps each, and check the rate
every district settles at. `STRESS=3000` raises that number. Another replays the reference plan in all tiers.

For the live check, start a backend and the GUI from the repository root:

```powershell
python -B -m experimental.gui.fixtures.standin --port 8865
python -m http.server 8866 --bind 127.0.0.1 --directory experimental/gui
```

[The stand-in](fixtures/standin.py) replaces the private bank drawing with an invented
one that has the same size and ports, labelled schematic. It gives the published v0.2a
throughput, entity and search counts exactly. With the pinned catalog use
`python -B -m experimental.gfoe.api --port 8865` instead. Then, with the Playwright
setup below, run `node experimental/gui/verify-workspace.cjs --belts --screenshots`.
`CHROME_PATH` selects another Chromium. The check asserts the reference results above
in every tier, the splitter, the advice, an unchanged save and a doubled plan where one
bank feeds two districts. The screenshots here
used the stand-in.

To repeat the table, write the plans and time them:

```powershell
python -B -m experimental.gui.fixtures.standin --plans "$env:TEMP\belt-plans"
node experimental/gui/tests/bench-belts.mjs "$env:TEMP\belt-plans"
```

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

`MBelt 0.2b · commit · branch`, then the mode and the backend. Hover for the full branch and commit, which come from the running backend. The page rechecks the backend every ten seconds. **Older backend running** means an earlier copy is still open, so stop it and start again.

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
| `Esc` | Stop marking or placing |
| `R`, `Q`, `Delete` | [Rotate, copy and delete](#place-blueprints-by-hand) |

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
| `src/placement.mjs` | Placed blueprints: footprint, turning, refused ground and shortcuts |
| `src/manual-belts.mjs` | Hand-drawn belts: drawing rules, ports, statuses and what the router and planner receive |
| `src/planner.mjs` | Site decisions, map identity, saved plan checks and replay checks |
| `src/belts.mjs`, `src/belt-grid.mjs`, `src/belt-worker.mjs` | Belt links, tiers, module loads, merging, path search and its worker |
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
- Harry confirmed that the [plate bank test](#try-one-plate-bank-in-factorio) in Factorio was completed. No measurements were recorded. No other layout, route or splitter was tested in the game.
- The backend's `reuse_sites` and `expansion_sites` options have no controls yet. Placed blueprints use `reserved`.
- Destinations are cleared when a map is imported. Marking is off in demo mode.
- Live targets use the engine catalog. Offline demo and 0.1 compatibility keep a tested copy of the original recipes.
- The server reprocesses the map on release. Large maps can take several seconds per edit. Recovery tries at most two extra orders and can leave a partial plan.
- The engine decides which plate and steel banks fit. Unmatched layouts remain schematic. [Spatial catalog integration](../../GFOE_OVERHAUL_ROADMAP.md) and manual district creation, duplication and removal need separate approval.
- CI runs the node tests on pull requests. It does not run the browser benchmark or click through the page.

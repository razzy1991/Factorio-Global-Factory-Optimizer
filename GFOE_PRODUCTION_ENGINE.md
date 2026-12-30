# Production-driven planning engine (Milestone 3A)

Send production targets and a map. The engine works out everything upstream, how many districts that takes, which catalog layouts fit and where each district goes. It lists whatever it could not do. The full request and response are in the [API contract](experimental/gfoe/API.md#post-apiengineplan).

The [3B.1 workspace](experimental/gui/README.md) now uses this engine. The legacy `/api/plan` remains available. [Next milestones](GFOE_OVERHAUL_ROADMAP.md).

## Reference result

1,800 iron plates and 900 electronic circuits per minute, both net, with default machines and no existing supply:

| Item | Gross/min | Needed | Built | Districts |
|---|---:|---:|---:|---|
| Iron plate | 2,700 | 144 stone furnaces | 144 | `iron-plate-1` to `-3`, one 900/min bank each |
| Copper plate | 1,350 | 72 stone furnaces | 96 | `copper-plate-1` full, `copper-plate-2` half used |
| Copper cable | 2,700 | 15 assembling machine 2 | 15 | Inside `electronic-circuit-1` |
| Electronic circuit | 900 | 10 assembling machine 2 | 15 | Five cable-limited pairs of rows in `electronic-circuit-1` |

Ore is 2,700 iron and 1,350 copper per minute. Not planned, but reported: 291.6 coal/min for furnaces, 3,900 kW for assemblers, all mining, and 11 belts of transport.

## How it works

1. **Read targets.** Net is the default. For gross targets, subtract what the plan itself consumes, consumers first. Products without a recipe are reported and the rest continue.
2. **Calculate production** with the existing [exact planner](experimental/gfoe/production.py). Shared ingredients are pooled once.
3. **Split into districts** with the existing [district planner](experimental/districts/planner.py), now able to repeat a district.
4. **Match layouts** against the [catalog table](experimental/gfoe/layouts.py), then run the existing independent audit on the result.
5. **Place** with the existing [spatial code](experimental/gfoe/spatial.py). Terrain, protection, rotation and held positions follow the same rules as before.
6. **Report gaps**: shortfalls, unsupported products, missing layouts and unplaced districts.

## Decisions and tradeoffs

| Decision | Why | Cost |
|---|---|---|
| New endpoint beside `/api/plan` | Saved plans hold positions by district ID. Splitting districts there would break them. | Two planning endpoints until the interface moves over |
| One output belt or 48 machines of the lead product per district. Science and mall districts keep their 96-machine limit | Matches the 900/min bank and keeps districts small enough to place | More links between districts |
| Fill whole districts first, the last takes the rest | Raising a target adds a district and leaves earlier ones alone | The last district can be small |
| IDs follow the product, such as `iron-plate-2` | A copper change cannot turn a locked iron district into another recipe | Differs from `processing-1` in `/api/plan` |
| Use a whole catalog bank when at least half of it is needed | A known layout is worth some spare furnaces. 60 plates/min is not worth 48 | Up to twice the furnaces in the last bank. Never above a machine cap |
| Make iron beside steel when the combined bank fits | Otherwise larger steel orders miss a layout that exists | Overrides the usual central or distributed score for that step |
| Existing supply is separate from idle capacity | Supply is finished output and needs nothing. Idle machines still draw ingredients | Two fields to explain to the player |
| Undeclared ore limits do not bind | Targets should be enough to get a plan | Ore is an assumption until the player declares it. `limit` is null |

## Performance

Synthetic maps, Python 3.11.1 on an AMD Ryzen desktop, three runs each. Replay with `python -B -m experimental.gfoe.bench_engine`.

| Case | Placed | Median s | Worst s |
|---|---:|---:|---:|
| Reference, open 512² | 6/6 | 0.23 | 0.24 |
| Reference, open 1024² | 6/6 | 0.30 | 0.31 |
| Reference, 1024² with a lake, rails, base and cliffs | 6/6 | 0.29 | 0.29 |
| Reference, open 2048² | 6/6 | 0.46 | 0.50 |
| 450/min of each science, same obstacles | 8/8 | 0.52 | 0.61 |
| Reference × 5, open 2048² | 28/28 | 1.86 | 1.91 |
| Reference × 5, crowded 256² | 27/28 | 0.79 | 0.82 |
| 200 iron banks, the district limit | 200/200 | 2.82 | 2.83 |

These are engine times. They exclude HTTP and drawing. A 100-bank response is about 2.3 MB, mostly entity previews.

## Limitations

- Nothing here was tested in Factorio. **Construction-ready** means the pinned 48-furnace blueprint passed its geometry, belt-port and wiring checks and can be exported. It does not mean imported, connected or running.
- Pinned banks take precedence. [Matching schematics](experimental/gfoe/PRODUCTION_LAYOUTS.md) use whole repeats. Other configurations retain estimated rows. The circuit example installs 1,350/min of nominal assembly capacity, limited by cable to 900/min.
- Without the pinned catalog file, banks keep the catalog size but are reported as schematic.
- Unplaced districts are reported, but their loss is not passed downstream. A target with any unplaced district in its chain is `incomplete`. `achieved` covers production limits only.
- When production is infeasible, districts still show the requested rates. `production.achievable` holds the reduced plan.
- Headroom reserves space beside each district, so several banks reserve more than one shared spare would.
- Existing supply has no location, so its transport is not scored.
- A failed placement search does not prove that no site exists.
- Same 12 recipes as before. No fluids, modules, productivity, quality or Space Age.

## Handoff to the frontend

Original 3A handoff, implemented in 3B.1. See [session and API notes](experimental/gui/API.md).

1. Fill the target picker from `GET /api/catalog`: products, machines, defaults, layouts and limits.
2. Post the current form to `/api/engine/plan`. The body the page builds today is already valid. `target_basis` and `existing_supply` are new and optional.
3. The response has every `/api/plan` field in the same shape, so the map, inspector and `validatePlan` work on it. New fields are `engine`, `targets`, `requirements`, `instances`, `gaps` and `unmodeled`.
4. Two answers need a change to `validatePlan`. A plan can be `partial` with every district placed, when a target is unsupported. If no target is supported, `production` and `districts` are null (HTTP 422).
5. Show `instances[].layout.readiness` as three distinct states. Never label schematic or blueprint-backed districts as buildable.
6. Show `gaps` and `unmodeled` with the plan, not behind it. Use `targets[].status` for each target, since `achieved` ignores unplaced districts.
7. Locks work as before through `options.fixed`. Lowering a target can remove a locked district. The request is then rejected with HTTP 400 and names it.
8. Saved plans store `/api/plan` district IDs. Moving the page to the engine needs a new save version.

Examples of each outcome are in [fixtures/engine](experimental/gfoe/fixtures/engine): `complete`, `existing-supply` (gross targets, idle capacity and a lock), `partial` and `infeasible`, each with a request and response. A test keeps them current. They were made without the pinned catalog, so all their layouts are schematic. Run the backend locally to see construction-ready banks.

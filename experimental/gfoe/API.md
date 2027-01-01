# Practical Factory Planner 0.1 local API

Shared contract for the backend and frontend. Run from the repository root with
`python -B -m experimental.gfoe.api` (Python 3.11, optional `--port 8765`).
Base URL `http://127.0.0.1:8765`. Send UTF-8 JSON with Content-Type application/json.
Local HTTP frontends on localhost or 127.0.0.1 can use CORS including OPTIONS.
Planning requests are stateless. Only the local Blueprint Library persists imports.
HTTP clients cannot select a server file path.

## Blueprint Library v0.1

- `GET /api/blueprints` returns `{entries: [...]}` with one lightweight summary per source copy.
- `POST /api/blueprints` accepts `{"source":"Example","text":"..."}` and returns an import report.
  Send the exchange string or the decoded JSON as text. A valid book can return HTTP 200
  with individual failures. Inspect the diagnostics.
- `GET /api/blueprints/{id}/{ref}/layout` returns normalized entities and tiles for one copy.
- `GET /api/blueprints/{id}/{ref}/annotations` returns a JSON array of saved revisions for that
  copy, newest first. An empty list means no saved revisions. Each row has four fields.
  `{"key":"…","usable":true,"product":"iron-plate","rate":"75"}`
  The server rechecks the revision against its active game data using the placed production rules.
  `rate` is exact installed items/min, including any established belt ceiling. Stale or blocked
  revisions have `usable:false` and null `product` and `rate`. The planner still checks the site,
  supply and demand when the player selects a key. Reading the list selects nothing.
- `GET /api/blueprints/{id}/{ref}/export` returns `{"text":"..."}` containing that original as
  a standalone Factorio exchange string. An unknown ID or reference returns HTTP 404.

[Fields, confidence, storage and example Python access](BLUEPRINTS.md).

Preview limits for this synchronous local service are 64 MiB per request, map
dimensions up to 32,768 tiles each and 64 million tiles total, 64 rectangles per
option and 10,000 new machines including production reserves. Use finite rates
with up to 80 characters and decimal exponents between -30 and 30. Values outside
these limits return HTTP 400. Unknown planning options are rejected.

## GET /api/health

HTTP 200 `{"version":"0.1","status":"ok","app":{"milestone":"3B.2","branch":string|null,"commit":string|null}}`.
`app` identifies the running process. Git is read once at startup, and either value is
null when it is unavailable (`branch` also on a detached head). Successful health
requests are left out of the server log because the page polls them. When the service was
started with `--game-data SNAPSHOT`, `app` also has `game_data: {"game_version":string,"sha256":string}`.

### Game data

Without `--game-data` every plan uses the built-in tables, Factorio 2.1.23 base. With it, recipes,
machine speeds, the ordinary belt and schematic modules all come from that one
[exported snapshot](../../GAME_INTELLIGENCE.md). The first line of `production.assumptions` names the
source. The choice is fixed until the service restarts, and no request can change it or name a file.
An unusable snapshot stops the service with every reason. It never falls back.

A checked smelter bank is used only while the data still gives it the rates, ingredients and belt it
was checked for. Otherwise `gaps.missing_layouts` gives the reason and an estimate is used. Fuel and
power estimates and the two preview-only recipes in `/api/layout-references` stay built in.
Saved plans do not record the source. Reopening one plans it again with the current data.

## POST /api/map

Send the **original export object**, without a wrapper. The bridge Format 2 shape
and older chunk exports with coarse water cells use these fields.

- `bounds: {left_top: Point, right_bottom: Point}`, `Point = {x:int,y:int}`.
- `generated_chunks: Point[]` in **chunk** units (32 × 32). Only these chunks
  within the bounds can provide known land. Omitted chunks stay unknown. Both
  the bridge's empty arrays and empty Lua objects mean no entries.
- `water_runs: {x:int,y:int,n:positive int}[]` horizontal runs in tiles, or
  `water_cells: Point[]` with `cell_size: positive int` for coarse exports.
  A coarse cell blocks its whole square when runs are unavailable. Include an
  explicit empty water layer for dry land. Missing water data leaves land unknown.
- Optional `resources` with name, numeric x/y and optional amount, `tree_cells`
  with cell_size, `cliffs`, `rocks`, `enemy_spawners` and the structure layers
  below. Boxed entities have `box: [left,top,right,bottom]` in world coordinates
  and optionally `secondary_box`, name and numeric x/y. Unboxed points occupy
  their containing tile. Empty Lua arrays encoded as `{}` are accepted.
- **Reserved infrastructure** comes from export `zones`, `protected_zones`,
  `reserved_infrastructure` (arrays of boxes or objects with a box) and
  `entity_ghosts`. Supply any additional approved areas as `options.reserved`
  on /api/plan. No other local plans are implicitly loaded.
- Other export metadata is ignored. Coordinates below are world tiles, x increases
  right and y down. Rectangles start at top left and exclude the right and bottom
  edges. Points round down, boxes round outwards.

HTTP 200 returns this object. Type notation uses `T[]` for an array and
`Record<K,V>` for a JSON object keyed by K. All fields required unless marked `?`.

```ts
type Rect = {x:int, y:int, width:int, height:int} // positive dimensions
type MapResult = {
  bounds: {min_x:int, min_y:int, max_x:int, max_y:int}, // exclusive maxima
  terrain: (Rect & {kind:"generated"|"water"|"cliff"|"tree"|"rock"})[],
  resources: {x:int, y:int, name:string, amount:number|null}[],
  structures: (Rect & {kind:"structures"|"rails"|"rail_signals"|"rail_supports"|
    "rolling_stock"|"train_stops"|"entity_ghosts"|"enemy_spawners"|"reserved",
    name:string})[]
}
```

Draw unknown background first, then generated coverage, then obstacles.
A secondary box produces another rectangle. Structure rectangles describe
occupied tiles. Planning also allows safety margins around infrastructure.
Trees and rocks are removable. Water, unknown tiles, resources, entities, reserves,
earlier placements including growth space and, by default, cliffs are excluded.

## POST /api/plan

```ts
type Request = {
  map: object, // same raw object as /api/map, not MapResult
  production_request: ProductionRequest,
  options?: {
    allow_cliff_removal?: boolean, // default false
    reserved?: Rect[], reuse_sites?: Rect[], expansion_sites?: Rect[], // default []
    destinations?: Record<string,{x:int,y:int}>, // target product -> tile inside the map bounds
    fixed?: Record<string,{x:int,y:int,orientation:0|90}>, // district -> required top left
    ore?: Record<string,[int,int]> // district -> matching ore patch anchor
  }
}
type Rate = number|string // nonnegative integer, decimal or "numerator/denominator"
type ProductionRequest = {
  targets: Record<string,Rate>, machines: {crafting?:string, smelting?:string},
  headroom: Rate, installed: Record<string,Rate>, committed: Record<string,Rate>,
  raw_limits: Record<string,Rate>, machine_caps?: Record<string,int>,
  existing_supply?: Record<string,Rate> // finished output already available, needs no ingredients
}
type Patch = {name:string, anchor:[int,int], x:number, y:number, tiles:int, stock:number|null}
type Placement = {
  id:string, status:"placed"|"unplaced"|"blocked", footprint_source:"estimate"|"catalog"|"schematic",
  catalog?:{index:int, core:[int,int], access:int},
  layout?:{status:"schematic"|"blueprint-backed"|"validated",
           entities:[{name:string,x:number,y:number,direction:0|4|8|12,recipe?:string}],
           reserves:[{x:int,y:int,width:int,height:int}]},
  x:int|null, y:int|null, width:int|null, height:int|null,
  orientation?:0|90, // degrees from the canonical footprint, placed sites only
  reason?:string,
  patches?:Patch[], assigned_patch?:Patch, stock_warning?:string
}
type Destination = {
  item:string, x:int|null, y:int|null,         // null when unmarked
  basis:"marked"|"supply"|"none"|"existing",   // what guided the sites
  legs:{from:string, rate:number, tiles:number|null}[], // tiles null when either end is unknown
  haul:number|null                             // sum of rate × tiles, null unless every leg is known
}
type Plan = {
  version:"0.1", status:"complete"|"partial"|"infeasible",
  production:Production, districts:DistrictResult, placements:Placement[],
  destinations:Destination[], warnings:string[]
}
```

Use [the existing request](production_request.json) and [recipe catalog](recipes.py).
Rates are nominal items/min. Installed minus committed is idle output capacity,
never inferred from map entities. The site lists identify clear areas the player
can reuse or expand into. Full containment wins in order of reuse, expansion,
new construction. No preference overrides protection. No redevelopment.
Site costs use construction 20%, logistics 35%, space 15%, expandability 30%.
The respective estimates are footprint fraction covered by consented cliffs, distance to linked supply or
placed districts, distance to the group center and occupied fraction of an
eight-tile surrounding strip. Only the footprint itself reserves land.

**Interactive edits.** The service is stateless. Send all positions to hold in
`fixed` on every edit, including locks. The service derives dimensions from
the new production calculation. It checks these sites before automatic sites
against the same masks, including access and growth, and rejects an invalid
edit in full with HTTP 400. Unmatched IDs and incorrect ore anchors are also
input errors. `ore` restricts the source for that district during both search
and final assignment. `patches` still lists all matching deposits. A manual
selection may override the one-minute stock screen. It never changes raw limits.

**Footprints.** The original district estimates and production audit remain
unchanged. The placement uses the [audited in/out dimensions](../../GFOE_SPATIAL_AUDIT.md#physical-size-check)
for exact single-bank stone-furnace belt matches without reserved modules.
Catalog 0 has a 55 × 11 core for 900 iron or copper plates/min. Catalog 4
has a 55 × 18 core for 180 steel/min from 900 ore/min. Add four access tiles
per side, then turn the entire rectangle. These are dimensional matches only.
The steel match uses the size audit, without claiming the plate bank's integration checks.

**Entity preview.** Placed sites carry local entity centers and reserved strip
origins before rotation, including access in the coordinate system. Directions
are clockwise from north in Factorio sixteenths. At 90° transform a center
to (placed width − y, x) and add 4 modulo 16, then translate by the site origin.
Footprint source describes dimensions separately from layout provenance.
Schematic rows are illustrative, blueprint-backed strips reuse catalog positions,
and validated is restricted to a single independently checked #0 plate bank.
No preview payload authorizes construction. See [local export](../gui/README.md#try-one-plate-bank-in-factorio).

**Destinations.** Each entry of `options.destinations` must name a current target.
Its rate × straight-line distance joins the logistics cost like any other leg.
It never overrides protection, reuse preference or production. Without one, a
connected group of districts starts from the cheapest cluster of its ores, at their
rate-weighted center. Equal clusters prefer more known stock, then world order.
The map origin is never used. `destinations` in the response has one row per target
with an output link. `supply` means sited by ore and linked districts, `existing`
means made by declared idle machines whose location is unknown, and `none` means no
ore is mapped, so a warning says the position is arbitrary.

Trees and rocks never affect eligibility, score or ties. The inspector counts
normalized tree cells, rock boxes and cliff boxes once each where they overlap
the placed footprint (including reserved growth) with positive area. Touching
edges do not count. A cell can contain several trees. These estimates use
the imported map and do not add fields to the plan or export.

`reason` is a single line. A placed smelter with mapped supply can also
return a provisional `assigned_patch`. Same-ore tiles sharing edges form a
patch. The anchor is its first tile in (x,y) order, and x,y are the mean
tile-center coordinates. Nonpositive amounts are excluded from supply.
Stock sums the amounts, or is null if any are unknown.

The preview first minimizes known stock shortfall for one minute of requested
input. Unknown stock remains eligible. This screen cannot verify extraction
rates or reserve stock. Declared raw limits still govern production.
Among those patches the planner compares the sum of link rates times
Euclidean distances from a proposed rate-weighted center to the ore, marked
destinations and located districts. Ties favor proximity to the group center, then patch
coordinates and anchor. For site scoring, divide that sum at the
candidate by total linked rate and map diagonal. Recheck the source at the
selected site. Both orientations compete within the first tier with a fit
(reuse, expansion, open land). The search includes exact nearest legal starts
for eligible ore, sampled edges and linked anchors. It refines four starts
per orientation for up to 32 one-tile steps, including diagonals. For an
unmarked bank without a located customer, the center must be within ten tiles
of the minimum legal distance to the selected supply across orientations in the chosen tier.
A player-marked reuse site takes precedence over that distance rule.
If placement fails, retry with missing districts first and then with the
original order reversed, skipping duplicate orders. Keep the result with
the most placed sites, preferring the earlier result on ties.
One second pass uses the preliminary locations of all linked districts.
It is kept only if all placed districts and their preferred tiers are retained
and located haul falls.
This heuristic leaves production links unchanged. Future plans can split
supply between patches or route through centralized unloading hubs.

- HTTP 200 `complete` means feasible production and every required new footprint
  placed. `partial` means feasible production with one or more missing sites,
  possibly all of them. A failed bounded search does not prove impossibility.
- HTTP 422 `infeasible` retains **all** Plan fields plus the error object below.
  Display the requested plan, constraints and achievable production even on 422.
  Footprints, if any, illustrate the requested rates. No feasibility upgrade.
- Join placements to `districts.districts` by `id`, a kind and 1-based ordinal
  within that kind in sorted district order (e.g. `processing-1`). One row per
  proposed district. All four geometry values are integers for placed sites and
  **all four are null** for unplaced (no site selected) or blocked (no eligible
  land or footprint exceeds bounds). Estimates include growth space. A 90°
  turn swaps the width and height of the entire footprint. The canonical district
  size stays fixed. Earlier previews and demo plans omit orientation (0°). No route,
  construction-ready layout or sustained delivery is verified.

### Nested results

Production is the unchanged [v0.1 JSON result](production_plan.json). Exact rates,
fractions and ratios serialize as strings, including whole rates such as `"60"`.
District accounting preserves exact inputs before sizing. District display rates
and shares are numbers, with the original planner's rounded interface values.

```ts
type Exact = string
type Production = {
  version:"gfoe-production-plan/0.1", rates:"nominal items/min", feasible:boolean,
  uniform_fraction:Exact, headroom:Exact, assumptions:string[],
  targets:Record<string,{requested:Exact,achieved:Exact,deficit:Exact}>,
  limiting_constraints:{item:string,kind:"raw_limit"|"machine_cap"}[],
  required:Requirements, achievable?:Requirements // present when infeasible
}
type Requirements = {
  raw:Record<string,{required:Exact,limit:Exact,deficit:Exact}>,
  products:Record<string,{
    required:Exact,installed:Exact,committed:Exact,surplus:Exact,surplus_used:Exact,
    operating:Exact,machine:string,per_machine:Exact,required_machines:int,
    planned_capacity:Exact,utilization:Exact,excess_capacity:Exact,reserved_machines:int,
    machine_cap:int|null,machine_deficit:int,inputs:Record<string,Exact>
  }>
}
type DistrictResult = {
  format:"gfoe-districts-provisional-1", plan:string, complete:boolean,
  unmet:Record<string,number>, // input material shortages
  shortages:Record<string,Exact>, // exact positive target deficits
  reused:Record<string,{output:Exact,inputs:Record<string,Exact>}>, // idle rates, no guessed count
  policy:{belt:number,growth:number,max_slots:int,seed_machines:int,
    weights:Record<string,number>,placement:Record<string,string>},
  machines:{reuse:int,expand:int,construct:int,redevelop:int}, area:int,
  districts:{id:string,kind:string,protected:boolean,size:[int,int],core_size:[int,int],
    headroom:{production:number,spatial:number,logistics:number|null},
    modules:Module[],inputs:Flow[],outputs:Flow[]}[],
  links:{item:string,from:string,to:string,rate:number,belts:int}[],
  decisions:{step:string,choice:string,reason:string,throughput_ratio:number|null,
    scores:{central:number,distributed:number}|null,districts:string[]}[],
  warnings:string[]
}
type Module = {
  id:string,machine:string,machines:int,slots:int,built_modules:int,reserved_modules:int,
  module_size:[int,int],direct:string[],
  steps:Record<string,{share:number,required:number,machines:int}>
}
type Flow = {
  item:string,rate:number,medium:"belt"|"fluid",belts:int,reserved_belts:int,
  wagons_per_min:number|null,port:null
}
```

Links may reference `supply`, `target` and `existing` besides district IDs.
Production v0.1 supplies no physical machine counts or site identity for idle
capacity. See `reused` for credited rates and ingredients. Machine counts in
district modules include local rounding and can exceed pooled production counts.

## POST /api/engine/plan

The production-driven engine. Takes targets and returns as many districts as they
need, with layouts, sites and explicit gaps. [Design, limits and handoff](../../GFOE_PRODUCTION_ENGINE.md).
[Examples](fixtures/engine). Same `map` and `options` as /api/plan, and any
/api/plan body is accepted. Only `targets` is required in `production_request`.

```ts
type EngineRequest = {
  management?: Management,
  blueprints?: BlueprintPlacement[],
  map: object, options?: object, // as in /api/plan. fixed and ore use engine district IDs
  production_request: {
    targets: Record<string,Rate>,
    target_basis?: "net"|"gross",           // default net
    machines?: {crafting?:string, smelting?:string}, // default assembling-machine-2, stone-furnace
    headroom?: Rate,                        // default 0
    existing_supply?: Record<string,Rate>,  // finished products already available
    installed?: Record<string,Rate>, committed?: Record<string,Rate>, // idle capacity
    raw_limits?: Record<string,Rate>,       // an undeclared ore has no limit
    machine_caps?: Record<string,int>
  }
}
type Readiness = "construction-ready"|"blueprint-backed"|"schematic"
type EnginePlan = Plan & {                  // every /api/plan field, same shapes
  engine:"gfoe-engine/0.1",
  blueprints?: BlueprintReport[],
  management?: ManagementResult,
  targets:Record<string,{
    basis:"net"|"gross", requested:Exact, net:Exact|null, gross:Exact|null,
    achieved:Exact, deficit:Exact, status:"planned"|"short"|"incomplete"|"unsupported"
  }>,
  requirements:{
    products:Record<string,{
      net_target:Exact, internal_consumption:Exact, gross_required:Exact,
      existing_supply_used:Exact, idle_capacity_used:Exact, new_production:Exact,
      machine:string, required_machines:int, installed_machines:int,
      installed_capacity:Exact, spare_capacity:Exact, placed_capacity:Exact, districts:string[]
    }>,
    raw:Record<string,{required:Exact, limit:Exact|null, deficit:Exact}>
  },
  instances:{                               // one per new district, joined by id
    id:string, kind:string, placement:"placed"|"unplaced"|"blocked",
    products:Record<string,{machines:int, output:number, capacity:Exact, utilization:number}>,
    layout:{id:string|null, readiness:Readiness, size:[int,int]}
  }[],
  gaps:{
    shortfalls:{item:string, kind:"target"|"raw_limit"|"machine_cap", unit:"items/min"|"machines",
      required:Exact, available:Exact, deficit:Exact}[],
    unsupported:{item:string, requested:Exact, reason:string}[],
    missing_layouts:{products:string[], districts:string[], reason:string, fallback:"schematic"}[],
    unplaced:{district:string, status:"unplaced"|"blocked", reason:string, outputs:Record<string,number>}[]
  },
  unmodeled:{kind:"fuel"|"power"|"mining"|"logistics", item:string|null, estimate:Exact,
    unit:"items/min"|"kW"|"belts", detail:string}[]
}
```

### Blueprint production integration v0.1

Pass the planner save's `blueprints` array alongside `map` and `production_request`.
Use the current placements on every request, including after moving, copying or
deleting an instance. Omit their rectangles from `options.reserved`. The engine
reserves each footprint for this plan, including unresolved copies. Separate
reservations and managed holds still apply. Overlapping placements receive zero
capacity. A conflicting fixed district can still reject the plan.

```ts
type BlueprintPlacement = Rect & {
  id:string,                    // unique blueprint-1, blueprint-2, ...
  blueprint:string, ref:string, // library design and exact original, 64 lowercase hex digits each
  orientation:0|90|180|270,     // clockwise, width and height already turned
  name?:string, estimated?:boolean,
  annotation?:string            // explicitly selected saved revision key, same copy and game data
}
type BlueprintPort = {
  instance:string,              // placement id, not the library design
  position:[number,number],     // world tile edge, including half tiles
  normal:[number,number],       // outward, also for inputs
  kind:"in"|"out", medium:"belt", items:string[]|null,
  capacity_per_min:Exact|null,  // nominal shared belt capacity
  status:"candidate"|"verified"
}
type BlueprintReport = BlueprintPlacement & {
  installed:Exact, operating:Exact, inputs:Record<string,Exact>, operating_inputs:Record<string,Exact>,
  product?:string, theoretical?:Exact, rate_basis?:"theoretical"|"logistics-limited",
  readiness?:"ready"|"partial"|"unsupported"|"manual_annotation",
  machines:object[], diagnostics:object[], assumptions:string[], blockers:string[], ports:BlueprintPort[]
}
```

The server resolves the local library copy and runs [Blueprint Intelligence](intelligence/README.md#blueprint-annotations)
against the selected game data. Save recipes and port assignments with the existing
annotation CLI or Python API. A key selects one revision per placement. Omitting
it uses the original settings alone. A missing, mismatched or stale revision
blocks reuse. Names are display text. Invalid request shapes and repeated instance
IDs return HTTP 400. A well-formed but unsupported placement has `installed:"0"`
and reasons in `blockers`. Its analysis may still show individual machine rates.

The supported contracts are ready, single-recipe electric iron or copper columns
and advanced circuit assemblers with compatible belt materials, continuous
operation and verified whole-tile geometry. Advanced circuits require a declared
plastic-bar limit. The snapshot supplies module effects, slots, productivity and
protected yields. Built-in tables support plain machines. Unknown effects, quality
changes, beacons, unsupported fuel or fluid requirements and conditional machines
block reuse. Power, inserter throughput, belt lanes and delivery remain assumptions.

**Routing.** Read `plan.blueprints[].ports` for connected production belt mouths
with medium or high confidence. Use only unblocked instances with known items.
Only an explicit port annotation gives `verified`. A recipe annotation can name
the material while the port remains a candidate. Treat candidates as suggestions
for confirmation. The outward normal points toward the adjacent belt tile. The
external tile center is `position + normal / 2`. For an input the belt travels
against the normal. Coordinates already include floor tiles, rotation and translation.
Verification describes the annotation, with no delivery guarantee.

**Accounting.** `theoretical` is the full machine rate. `installed` uses the
analyzer's belt ceiling when established, otherwise the theoretical rate.
`inputs` covers that installed rate. `operating` and `operating_inputs` show the
requested plan's allocation, including on HTTP 422. See `production.achievable`
for reduced totals. `machines` uses the analyzer's grouped machine records.
Explicit district work and finished supply come first, then declared idle
capacity and placements in lexical instance ID order. Only remaining work
needs new machines. Declare independent capacity only in `production_request.installed`.
The solver adds recognized placements to `production.required.products[item].installed`
and reports the idle input split in `reused_inputs`. The existing district totals
in `requirements` count proposed construction. The response omits `blueprints`
when the request omits it.

**Example.** At 150 iron plates/min, each annotated two-furnace column contributes
75/min. The synthetic endpoint test uses default stone furnaces for new work.

| Copies | Reused plates/min | New plates/min | New stone furnaces | New districts | Iron ore/min |
|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 150 | 8 | 1 | 150 |
| 1 | 75 | 75 | 4 | 1 | 150 |
| 2 | 150 | 0 | 0 | 0 | 150 |

Replay with `python -B -m unittest experimental.gfoe.test_placed`.

### Engine accounting

**Targets.** A net target is what remains after the plan feeds itself, so 1,800 net
iron plates beside 900 circuits means 2,700 gross. A gross target is the total,
including that internal use. If internal use is larger, net is zero and `gross`
exceeds `requested`. `achieved` and `deficit` are net rates.

**Accounting.** `gross_required` = `net_target` + `internal_consumption` =
`existing_supply_used` + `idle_capacity_used` + `new_production`. Existing supply is
spent first and needs no ingredients. Idle capacity (`installed` − `committed`) comes
next and still draws them. Ore belongs in `raw_limits`, not `existing_supply`.
`production.required.raw[].limit` repeats the requirement for an undeclared ore.
Use `requirements.raw[].limit`, which is null.

**Districts.** IDs are the lead product or kind with an ordinal, such as
`iron-plate-2` or `science-1`, and `districts.districts` gains `catalog` and
`layout_id` on matched banks. Unlike /api/plan, their `size` is the catalog size.
At most 200 districts per plan, above which the request returns HTTP 400.

Matched production schematics set `layout_id` and `size` before placement.
Both district and placement carry `schematic` with `product`, `reason`, built
`repeats`, empty `reserved` count, `utilization` and `last_utilization` as fractions
of cable- or machine-limited capacity. Numeric items/min are `requested` (new work),
`installed` (nominal), `surplus` (installed minus requested), `ingredient_limited`
(internal craft ceiling) and `achievable` (also capped by requested work and
the production solver's available share). Placement and delivery are separate.
`ports_required` lists what each belt port of one module must carry:

```ts
{kind:"in"|"out", item:string, ports:number, planned:number|null, full:number|null,
 belts:number|null, capacity:number, enough:boolean|null}[]
```

`ports` counts equal ports per module, which split the item evenly. `planned` is the load per port in
the busiest module of this plan. `full` is the load with that module at its ingredient limit, and
`belts` is `full` as ordinary belts of 900/min. `capacity` is 900, or 450 when two items share the belt.
`enough` compares `planned` with `capacity`. Furnace fuel is listed with null loads because it is not
planned. These loads never change capacity or achievable output, and they do not verify delivery.

For these sites, `layout.ports` and `layout.repeat_offset` use the gallery shapes
in local unturned coordinates including access. Rotate the entire preview once.
Where repeated modules line up, belts with `bridge:true` in `layout.entities` fill the
gaps and the chain has one port at its open end. `modules` on each port lists the built
modules behind it in flow order, counted from 0. The last one uses `last_utilization`.
`layout.separate` lists lanes left apart as `{kind, items, reason}`. These keep a port
per module. Reserved bays are never bridged.
Missing matches retain the estimate and report `gaps.missing_layouts`.

The validated index-0 plate bank also supplies `layout.ports`. Its belt input
at [4, 10.5] and output at [4, 9.5] face west before rotation. Each lists
the corresponding district flow items. The GUI reads `districts.links` and
`districts.policy.belt` for [belt routing](../gui/README.md#belt-routing-v03a).
`policy.belt` is the planner's basic belt. The GUI's logistics belt tier is separate and is
never sent here. `transport-belt` entities of matched schematics, bridges included, are drawn
and calculated at that tier in the browser. Bank entities stay as listed.
Route proposals stay in the browser. The plan response and save format carry no routes.

**Readiness.** `construction-ready` is the pinned plate bank that passed the geometry,
port and wiring checks. `blueprint-backed` reuses catalog positions without those
checks. `schematic` is an estimate. None was verified in Factorio.

**Status.** HTTP 200 `complete` when every target is planned and every district placed.
200 `partial` when a target is unsupported or a district has no site. 422 `infeasible`
when limits prevent the requested rates, with the full plan attached, or when no target
is supported, with `production` and `districts` null. A target is `short` when limits
reduce it and `incomplete` when any district in its chain has no site.

**Unmodeled needs.** Estimates for new production only. Fuel assumes 90 kW per working
stone or steel furnace and 4 MJ coal. Power covers assemblers and electric furnaces,
with 1/30 standby drain. Nothing is planned to supply them.

### Manual district management (3C.1)

Opt in with a top-level `management` object on the same engine endpoint. Omit
it for the original request and response. The endpoint remains stateless.
Start with `management: {}` on the current factory, including its options,
then pass the returned `management.state` unchanged with each edit or replan.
Keep sending the map and full production request. Use at least one supported target.

```ts
type Management = {
  state?: object,                           // opaque previous management.state
  locked?: string[], built?: string[], protected?: string[], // IDs to hold
  release_fixed?: string[],                  // forget these saved fixed entries
  reposition?: string[],                     // skip these prior sites during site search
  operation?: {action:"add", product:string, rate:Rate}
            | {action:"duplicate"|"remove", id:string}
}
type ManagementResult = {
  state:object,
  changed:string[],                        // includes removed IDs
  affected_links:{item:string, from:string, to:string}[]
}
```

- Add one supported product at a positive items/min rate. Duplicate copies the
  source's exact production steps including local ingredients, retaining the
  original. A copy gets a fresh `manual-N` ID and its own proposed site. Machine
  choices and headroom are plan-wide. Retired IDs stay retired in this history.
  Each instance gains `explicit:boolean` for player additions and copies.
- Remove a proposal by ID. If the net goal still requires the work, the engine
  may propose replacement capacity with another ID. Reducing a net goal is a
  separate edit. The source of a duplicate stays committed until removed.
- Declare built, protected and locked IDs when adopting the plan. These holds
  persist, as do fixed positions, ore selections and approved reservations.
  Supply `fixed` when adopting an existing position. Otherwise a lock takes the
  returned site. Protecting an unplaced ID, moving a lock, changing a held
  footprint, removing a held ID or obstructing its site rejects the edit (400).
  Options carry forward. Fixed entries merge by ID, reserved rectangles accumulate,
  and other supplied fields replace their previous values. Ordinary sites are
  tried again before automatic placement. The server cannot infer unreported
  locks or built assets from a prior session.
- Independent rounding that breaks a pooled machine cap rejects an edit.
  Keep the previous state on rejection. Review `gaps` and the full plan for
  partial placement (200) or constrained production (422). The workspace presents these
  as accepted plans with gaps, and Undo returns to the previous accepted plan.

**Capacity and demand.** Adding a district commits planned work. It does not
increase the net goal. Directed work (explicit districts, retained sources and
held configurations) meets demand first. Finished supply, idle capacity and
automatic new work cover the remainder in that order. All work except finished
supply draws ingredients. A directed minimum above demand creates excess output
with no invented target or logistics link. Raw limits and machine caps scale
directed work and net goals together using the existing uniform fraction.

For directed products, `requirements.products[item]` adds three exact rates.
`new_production = directed + automatic` and
`gross_required = net_target + internal_consumption + excess_output`.
`spare_capacity` is unused nameplate capacity after rounding. It differs from
`excess_output`, which consumes ingredients. Production rows also expose
`directed` and `excess_output`. Installed capacity and placement remain separate.

**Unequal producers.** Districts making the same product can run at different
requested rates. Each district's `inputs`, `outputs`, schematic `ports_required`,
`repeats` and `last_utilization` reflect its own rate. For example, 900 and
450 circuits/min require five and three modules respectively, with final modules
at 100% and 50%. Both have a busiest output port load of 180/min. A 90/min
district has one half-used module and a busiest output load of 90/min.

`districts.links[].rate` is the allocated flow. Under constraints, the router
scales supply only, using one factor per product across all its districts
(`production.achievable.products[item].operating` divided by
`production.required.products[item].operating`). Requested inputs and link
allocations stay at their planned rates. No district-specific factor is sent.

**GUI handoff.** Store the accepted state alongside the plan. Send one operation
per request and omit it on replay. Match instances by ID. Invalidate routes
touching changed sites and the reported old or new link keys. Recheck crossings
against all changed footprints. The first response reports all sites and links.
The normal links, flows, module port loads and basic belt policy remain authoritative.

Run from the repository root to replay the synthetic reference via the API dispatcher.

```python
import json
from experimental.gfoe.api import dispatch
from experimental.gfoe.engine_fixtures import requests

body = next(requests())[1]
body["management"] = {"locked": ["iron-plate-1"]}
for op in [None, dict(action="add", product="iron-plate", rate=900),
           dict(action="add", product="electronic-circuit", rate=900),
           dict(action="duplicate", id="manual-2"), dict(action="remove", id="manual-3")]:
    if op:
        body["management"]["operation"] = op
    code, plan = dispatch("POST", "/api/engine/plan", json.dumps(body).encode())
    assert code == 200 and plan["status"] == "complete"
    print({k: v["required"] for k, v in plan["requirements"]["raw"].items()})
    body["management"] = {"state": plan["management"]["state"]}
```

With 1,800 plates and 900 circuits/min net, each addition replaces equivalent
automatic work. Duplicating circuits raises ore demand from 2,700 iron and
1,350 copper/min to 3,600 and 2,700. Removing the copy restores the first balance.

## GET /api/catalog

HTTP 200 with what a target picker needs. `products` (category, ingredients, amount,
seconds), `raw`, `machines` by category, request `defaults`, `layouts` (id, product,
rate, machine, machines, core size), `limits` (machines, districts) and `belts`
(belt name to items/min, every transport belt in the loaded game data, or only the
ordinary belt with the built-in tables).

## GET /api/layout-references

HTTP 200 maps product IDs to the twelve unturned
[`production_layouts.layout` schematics](PRODUCTION_LAYOUTS.md). This read-only
endpoint lets the inspector draw examples without duplicating Python geometry in
JavaScript or adding preview-only recipes to `/api/catalog`. Each entry includes
dimensions, entities, steps, ports and repeat offset. References are independent
of the map. The engine independently checks compatibility before using a module.

## Errors

Every error includes `{"error":{"code":string,"message":string}}`. HTTP 400
`invalid_input` for malformed or unsupported requests, 422 `infeasible` for a
valid production request missing its target (Plan fields on the same object),
500 `internal_error` for unexpected failures. Unknown paths use 404 `not_found`.

## Small request example

```json
{
  "map": {
    "format_version": 2,
    "bounds": {"left_top":{"x":0,"y":0},"right_bottom":{"x":32,"y":32}},
    "generated_chunks": [{"x":0,"y":0}], "water_runs": []
  },
  "production_request": {
    "targets":{"iron-plate":30}, "machines":{"smelting":"steel-furnace"},
    "headroom":0, "installed":{}, "committed":{}, "raw_limits":{"iron-ore":30}
  }
}
```

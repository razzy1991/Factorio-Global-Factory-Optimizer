# Blueprint intelligence v0.1

Reads one normalized blueprint and reports what it is for, what its machines could make and use, where materials may enter and leave, and how close it is to being a GFOE production layout. It never decodes, stores, changes or places a blueprint, and nothing here registers a layout.

```python
from experimental.gfoe.intelligence import Prototypes, analyze

game = Prototypes.load("prototypes.json")          # gfoe-game-data/1 snapshot, needs jsonschema
result = analyze(record, game)                     # or analyze(record), with the 14 built-in recipes only
```

`analyze` is pure and returns JSON-ready data. The same record, prototypes and annotations always give the same result, whatever the entity order.

## Importer to intelligence contract

```python
from experimental.gfoe.intelligence import from_importer

result = analyze(from_importer(library.get(id, ref)), game)
```

`from_importer` joins the two halves of a [`BlueprintCatalog.get`](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/44) item: position and direction from `layout`, settings such as modules and filters from `original`. For `major` 1 it also translates renamed entities, recipes, items and modules, because the importer keeps 1.x names. It copies, and changes neither half.

It produces the record that `analyze` reads. Other callers can build it directly.

| Key | Needed | Meaning |
|---|---|---|
| `id` | yes | Stable blueprint ID, text |
| `entities` | yes | Blueprint entities with their own fields and a normalized `position` and `direction` |
| `label`, `path` | no | Blueprint label and the labels of its books, outermost first. Supporting evidence only |

- `position` is the entity center. North is up, y grows down. Any origin works, and every position in the result uses the same frame. With `from_importer` that is the importer's local layout frame.
- `direction` is 0-15. `entity_number` must be unique.
- `items` and `request_filters` may keep their 1.x or 2.x shape.
- The importer's sizes are not used. Sizes come from this module's table, and floor tiles do not count towards the footprint.

Bad records raise `ValueError`. Everything else becomes a diagnostic.

### Annotations

Kept by the caller, apart from the blueprint:

```python
analyze(record, game, annotations=dict(
    recipes={"stone-furnace": "iron-plate", "17": "steel-plate"},      # machine name or entity number
    ports=[dict(position=[0, .5], kind="in", items=["iron-ore", "coal"], note="Checked by Harry")]))
```

An entity number wins over a machine name. A recipe set in the blueprint always wins. A port annotation turns the candidate at that exact position into a verified port. Nothing else creates a verified port.

## Result

`gfoe-blueprint-analysis/0.1`. Rates are items or fluid units per minute as exact text, like the [engine response](../API.md).

| Key | Content |
|---|---|
| `schema`, `blueprint_id`, `prototypes` | Version, ID, and which game data was used |
| `classification` | Categories with `high`, `medium` or `low` confidence and evidence. Several may apply |
| `production.machines` | Machine, count, recipe, speed, productivity, modules, beacons, `continuous` or `conditional`, rates |
| `production.theoretical` | Gross production and consumption with every rated machine supplied and running nonstop |
| `production.net`, `.internal` | Material balance, and items both made and used inside |
| `production.logistics_limited` | Upper bound from belt ports and internal supply, only when `established` |
| `production.verified_achievable` | Always empty. That needs a run in Factorio |
| `production.furnace_options` | What unset furnaces would make per recipe |
| `interfaces.candidates`, `.verified` | Ports, best confidence first |
| `logistics` | Belt segments, sections, findings and coverage |
| `compatibility` | `ready`, `manual_annotation`, `partial` or `unsupported`, with blockers, technologies and a proposal |
| `unsupported`, `diagnostics`, `limitations` | What was not understood |

Categories: `mining`, `smelting`, `intermediate`, `finished-items`, `science`, `mall`, `belt-logistics`, `railway`, `train-stations`, `power`, `defense`, `mixed`, `unknown`. A label can raise a low confidence. It never adds a category.

### Ports

`position`, `normal`, `kind` and `medium` follow `production_layouts`: the position is on the tile edge and the normal points out. Chest, inserter, train and robot interfaces have no normal and list all their `positions`.

- **high**: a belt mouth at the edge, and the inserters behind it agree with its direction.
- **medium**: a clear way out but not at the edge, a splitter, a tunnel towards a partner outside, a marker in the mouth, or a line machines both fill and draw from.
- **low**: likely the far end of a line that continues in another copy, or an unknown pipe end.

`items` is set only when it follows from connected inserters and recipes. Otherwise it is `null`, with `possible_items`. Furnace fuel shares a belt with ore, so burner furnaces never give a complete list. Constant combinators and display panels standing in a belt mouth are treated as the author's labels. They become possible items, never determined ones.

`connected_to_production` is false for belts that only pass through.

## Rates

All rates go through [`rates.py`](../rates.py). Expected yields, protected yields and productivity follow the [Rate Calculator extraction](../../../docs/RATE_CALCULATOR_EXTRACTION.md). That document left module and beacon effects open. They are now:

```text
bonus = sum(module speed) + 1.5 x profile[beacons in reach] x sum(beacon module speed)
speed = base x (1 + max(-0.8, bonus rounded to 4 decimals))
```

Checked against `crafting_speed` and `productivity_bonus` of nine powered machines in Factorio 2.1.23, in a disposable world. Seven of them are test cases. [`prototypes.json`](prototypes.json) holds entity types, sizes and beacon values from the same game, because the snapshot format has none for chests, pipes, rails or beacons.

## Proposed production catalog adapter

`compatibility.proposal` appears for a blueprint with one net product and a rate for every machine. `registered` is always false.

| Proposal | Existing catalog |
|---|---|
| `product`, `rate` | `Layout.product`, `Layout.rate`, or `craft_ceiling_per_min`. `rate_basis` says whether belts and internal supply were counted |
| `size`, `orientations` | `width`, `height`, `ORIENTATIONS`. Rails remove the 90 degree turn |
| `steps` | `steps[item].machine` and `.machines`. Machine is null when a step mixes types |
| `ports` | `ports`, moved to a 0, 0 origin, with `status` added |
| `inputs` | External demand per minute. Burner fuel is not included |
| `origin` | Subtract from entity positions to get layout coordinates |

An adapter should accept only `ready` proposals, use entity geometry from the importer, and keep `status: "blueprint-backed"`. It must recompute the rate from the plan's own game data, and leave `construction-ready` to pinned banks. `rate` changes with modules, beacons and game data, so store the analysis with `prototypes.sha256`.

## Library check on 2026-12-31

Local only. Two private libraries, 563 Factorio 1.x and 839 Factorio 2.x entries, with a base 2.1.23 snapshot. All 1,402 entries were analyzed without a failure in about 9 seconds. The importer at `4c7b795`, joined in a temporary copy, gave the same totals for its 1,402 entries and 1,161 unique designs. For the 1,395 entries under 8,000 entities, a quarter turn gave the same rates, categories, readiness and turned ports.

| Readiness | Entries |
|---|---|
| ready | 0 |
| manual_annotation | 50 (39 smelting, 10 intermediate, 1 finished items) |
| partial | 118, mostly oil, trains, robots or several products |
| unsupported | 1,234, mostly balancers, rails, power and letters, without crafting machines |

29 blueprints were read closely, covering smelting, circuits, malls, science, mining, balancers, stations and mixed bases. Materials were determined for 234 of 795 production belt ports of medium or high confidence. In the 5 cases where the author's own lane marker could be compared, it agreed.

- **Useful now, with a short annotation:** smelting columns and electronic and advanced circuit modules. 18 were annotated by hand and 14 became `ready`. Three electric furnace columns needed only a recipe. The others needed one to four port materials, and a recipe for furnaces. The other four are a train-fed smelter and three modules that make less cable than they use.
- **Useful as information:** belt balancers (ports and counts were right in those checked), mining lines, science.
- **Needs more analysis:** oil and other fluid layouts, robot or train fed factories, malls, circuit-controlled builds and mixed bases.
- **Why nothing is ready alone:** blueprints do not store furnace recipes, and a mixed belt does not say what it carries.

Categories for the whole library were compared with book names only in bulk, not entry by entry.

## Limits

- Inserter speed, belt lanes, sideloading, power, fuel use, spoilage, research bonuses and quality are not modeled. Machines, recipes, modules or beacons above normal quality get no rate.
- Labs, drills, silos' launches, boilers and reactors have no rates. Drills count as filling a belt.
- Fluid ports are named only when the whole blueprint handles one fluid. Pipes are not connected to machines.
- Loaders, turned or adjusted inserters, circuit conditions, robot delivery and train schedules are reported, not followed.
- `belt-over-capacity` compares full use with nominal belt speed at the ports, not inside the blueprint.
- Tunnel ports assume a partner in a neighboring copy.

## After the importer merges

1. Resolve `TASKS.md` and `MASTER.md` by keeping both rows and both checkpoints. No code file conflicts at `4c7b795`.
2. Load `Prototypes` once from the selected snapshot. Call `analyze(from_importer(library.get(id, ref)), game, annotations)`.
3. Store results apart from the entry, keyed by blueprint ID, `schema`, `prototypes.sha256` and the annotations. Labels differ between copies of one ID and can raise a low confidence, so add `ref` if that matters.
4. Add `experimental.gfoe.test_intelligence` to the `fresh-clone` job in `.github/workflows/tests.yml`. It was left out to avoid a shared file, so **CI does not run it yet**.
5. Show `candidates` as unconfirmed, and `rate` as installed capacity.

**Smallest next milestone:** save annotations (furnace recipe and port materials) for one catalog entry, and let the planner match a `ready` proposal as a `blueprint-backed` layout behind an opt-in. Start with one electric smelting column and one advanced circuit module, and import both in Factorio before offering more.

```powershell
python -B -m unittest experimental.gfoe.test_intelligence
```

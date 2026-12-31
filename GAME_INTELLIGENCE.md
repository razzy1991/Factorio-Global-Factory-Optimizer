# Game Intelligence Foundation

Export a versioned snapshot of stock Factorio prototypes for offline use. This is a standalone tool in [experimental/game_data](experimental/game_data). The planner uses its own built-in tables unless you [select a snapshot](#plan-with-it). You can also [compare the two](#compare-with-the-planner). Generated snapshots and private maps stay local.

## Windows quick start

Run from the repository root in PowerShell with Python 3.11 and a standard Factorio installation. Change the executable path as needed. The example creates a fresh output directory and isolated Python environment. Skip the Space Age command for a base-only installation.

```powershell
$exe = 'E:\Games\Factorio\bin\x64\factorio.exe'
$out = Join-Path $env:TEMP ("gfoe-data-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $out | Out-Null
python -m venv "$out\venv"
$py = "$out\venv\Scripts\python.exe"
& $py -m pip install -r experimental/game_data/requirements.txt
& $py -B -m unittest -v experimental.game_data.test_game_data
& $py -B -m experimental.game_data export $exe "$out\base.json"
& $py -B -m experimental.game_data export $exe "$out\space.json" --space-age
& $py -B -m experimental.game_data validate "$out\base.json"
Get-FileHash "$out\*.json" -Algorithm SHA256
```

Use a new filename for each export. The CLI validates before writing and refuses to overwrite a file. For a repeatability check, export the same profile to a second filename and compare hashes. To inspect a validated snapshot in the same shell:

```powershell
@'
import sys
from experimental.game_data.reader import read, unstacked_items_per_second
data = read(sys.argv[1])
print(data["game_version"], data["active_mods"])
print(data["recipes"]["iron-gear-wheel"])
print(unstacked_items_per_second(data["entities"]["transport-belt"]))
'@ | & $py -B - "$out\base.json"
```

### Compare with the planner

```powershell
& $py -B -m experimental.gfoe.game_catalog "$out\base.json"
```

This prints every difference in the planner's 12 recipes, six machine speeds and ordinary belt, and changes nothing. [game_catalog.py](experimental/gfoe/game_catalog.py) converts each number once, by its shortest decimal, so 3.2 seconds is exactly 16/5. It refuses the whole snapshot, with every reason, if a needed entry is missing or a recipe uses fluids, several products, probabilities, extra or part products, surface conditions, an item GFOE does not plan, or a category that one of its machines cannot make.

### Plan with it

The launcher uses the first Python it finds, so install the one package there once, or pass `-Python`. Then start GFOE with the exported file:

```powershell
python -m pip install -r experimental/game_data/requirements.txt
powershell -ExecutionPolicy Bypass -File .\Start-GFOE.ps1 -GameData "$out\base.json"
```

Leave out `-GameData` to use the built-in tables. Every plan names its source, and an unusable file stops the launcher with the reason. See the [API notes](experimental/gfoe/API.md#game-data) for what the data covers.

## Source audit and choice

| Existing source | What it provides | Gap for future consumers |
|---|---|---|
| [Recipes](experimental/gfoe/recipes.py) and [production](experimental/gfoe/production.py) | Twelve single-output solids, six machine speeds, two ores. Nominal units/min are 60 × speed × yield / seconds. The planner propagates demand using fractions and declared capacity. | No alternate routes, fluids, joint products, probability, module or surface rules. |
| [District adapter](experimental/districts/adapter.py) and [research model](experimental/gfoe/model.py) | Two-tile square stone/steel furnaces, three-tile squares otherwise, a modeled 900/min line. | These are planning inputs. Tile sizes, collision geometry and observed throughput are separate facts. |
| FRO bridge v0.15.1, installed map-exporter 0.5.0 and [GFOE extraction](experimental/gfoe/extract.py) | The bridge runs a copied save on a local server and issues an RCON map command. Captures cover terrain, resource patches, structures and rail state. The bridge also consults individual entity prototypes for build checks. | No full prototype catalog. [physical.cjs](experimental/gfoe/physical.cjs) runs pinned offline optimizer code in Node. Neither the server nor those releases are needed here. |

Factorio's [command line](https://wiki.factorio.com/Command_line_parameters) offers `--dump-data` for final data-stage `data.raw`. That is useful for tracing definitions but leaves engine defaults and computed fields to the importer. Locale and sprite exports serve other purposes. A server and RCON can query runtime state when an existing world matters.

For a stock catalog, [export.py](experimental/game_data/export.py) launches the local binary headlessly with `--create`, seed 1 and a temporary config, write path and mod directory. It creates and discards a scratch world. It never loads a player save, copies personal mods, starts a server or edits the installation. [control.lua](experimental/game_data/control.lua) runs at initialization and reads [runtime prototypes](https://lua-api.factorio.com/latest/classes/LuaPrototypes.html) with the game's own defaults. The installed `doc-html/runtime-api.json`, `prototype-api.json` and changelog describe the specific build. No website data is imported.

## Snapshot contract

[JSON Schema 2020-12](experimental/game_data/schema.json) defines `gfoe-game-data/1`. Keys are internal prototype names within each family. The file records `helpers.game_version` and `script.active_mods`, including the observer mod. The launcher checks the loaded profile and base version against the installation. Reproduce with the same game build, bundled files, profile and exporter revision. All settings use game defaults. Third-party mods and custom startup settings are outside this version.

Python writes sorted UTF-8 JSON keys, compact separators and one LF. Lua sorts sets such as technology prerequisites. Ingredient and product order stays intact. Only known empty array fields change from Lua's `{}` to `[]`. Missing optional fields remain absent. Keep zero, false and empty collections distinct from missing data. The [reader](experimental/game_data/reader.py) checks schema, references, ranges and boxes. File reads reject duplicate keys and non-finite numbers. Unknown format versions fail. Validation does not prove the source or completeness of a supplied file.

| Runtime family | Semantics |
|---|---|
| `items`, `fluids` | Item type, stack size, placement target where present, module category/effects, fluid default and maximum temperatures. Placement may refer to an entity outside the exported subset. |
| `recipes` | Categories, base seconds (`energy`), enabled/hidden flags, typed ingredients and products. Preserve fixed or ranged amounts, fractional extras, temperature and productivity exclusions when returned. Retain 2.0 `probability` or 2.1 `independent_probability` and `shared_probability` intervals. Shared rolls can correlate outputs. A recipe name need not equal a product name. Placeholder recipes can have empty arrays. |
| `entities` | Normal-quality tile dimensions, local collision box in tiles and available surface conditions. Assemblers, furnaces and rocket silos include speed, categories and fixed recipes where applicable. Check both recipe and machine allowed effects and module categories, machine slots, receiver base effects and recipe productivity caps. |
| Resources and drills | Mining time, outputs, required fluid and amount, infinite-resource parameters, drill speed, supported resource categories and drain rate where exposed. Patch richness and coverage belong to map data. |
| Transport | Belt, underground belt and splitter speed in tiles/tick. Inserter extension and rotation speeds, pickup/drop vectors and built-in stack bonus. Wagon inventory slots, fluid units, artillery ammo slots and locomotive fuel slots. Train consists, filters and utilization are unknown. |
| `technologies`, `locations`, `surface_properties` | Direct prerequisites and recipe unlocks, space locations including planets, explicit property values and property defaults. Match both recipe and entity condition bounds. These do not capture researched technologies, modified surfaces or all placement rules. |

**Derived quantity.** The reader's `unstacked_items_per_second` multiplies straight transport-belt speed by 60 ticks/s and eight unstacked items per tile across both lanes at full compression. See [belt density](https://wiki.factorio.com/Belt_transport_system). This ceiling is never serialized as a measured rate. No effective inserter rate, train delivery, stacked throughput, power, quality scaling or expected probabilistic yield is inferred.

## Verification at 388bf35

Local Windows Factorio 2.1.23 build 87750 produced byte-identical repeats for each profile. Both include `gfoe-prototypes` 1.0.0. Space Age adds elevated-rails, quality, recycler and space-age, all at 2.1.23. Counts include hidden and parameter prototypes.

| Profile | Items | Fluids | Recipes | Selected entities | Technologies | SHA-256 |
|---|---:|---:|---:|---:|---:|---|
| Base | 252 | 19 | 217 | 37 | 196 | `fe22374b326a6ccb7ac831c4ae3accba6e9e58120dffe7c31facfd12c19e4539` |
| Space Age | 342 | 33 | 662 | 55 | 277 | `9884a2f30866e65137aed7c3cf5d66da22681624aa41848a1f3e590fed75d193` |

- Base matched all 12 planner recipes on quantities, output, seconds and category, and all six machine speeds and categories. Both profiles returned 25/45/55 units from advanced oil processing, a shared uranium-235 interval ending at 0.007, sulfuric acid for uranium mining, 40 cargo slots and 50,000 fluid units. Derived belt ceilings were 15/30/45 items/s.
- Space Age checks included 10 molten iron for a cast gear, 0.1 independent iron-bacteria probability, foundry base productivity of 0.5, and turbo belts at 60 unstacked items/s. The turbo recipe disallows productivity and requires pressure 4000, matching Vulcanus.
- Ten synthetic tests run in a separate CI job without Factorio. Local regressions passed all 107 Python and 94 GUI tests. The Python run used both private captures in temporary directories with a line-ending-normalized copy of the pinned Smelter release.
- The launcher accepts 2.0.56+ in the 2.0 line and 2.1.7+ in the 2.1 line. These gates reflect the fluid-capacity method and recipe category API change. Only 2.1.23 was run. Before relying on 2.0, repeat both exports on that build and check category lists, probabilities, machine effects and capacities against its runtime API. No operating factory or sustained delivery was tested.

## Possible consumers after review

- Production planning can index recipes by typed product, filter by unlocks and surface, then match machine categories. Start with the verified deterministic subset. Preserve rational arithmetic and define explicit policies for alternate recipes, byproducts and shared rolls before widening it.
- Spatial planning can use tile dimensions and rotated local collision bounds alongside map obstacles. Check collision masks, ports, orientation and access separately before treating a layout as buildable.
- A module generator can combine machine footprints, eligible effects and nominal logistics capacities to propose repeatable blocks. Test routing and sustained operation independently. No architecture, adapter or public interface is selected here.

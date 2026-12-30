# Rate Calculator integration design

Architecture proposal for one shared production-rate layer in GFOE. Baseline `64d55fe`, which includes PRs #27, #28 and #29. **Nothing here is implemented.** Each milestone needs its own approval.

- The formulas come from the merged [extraction](RATE_CALCULATOR_EXTRACTION.md) and [field inventory](rate_calculator_data_requirements.json). They are taken as the trusted reference and were not rechecked.
- Line numbers refer to `64d55fe`. Paths are under `experimental/` unless they start with `docs/`.
- No tests were written or run. To see which number types reach the layout matcher, the existing engine was run unchanged on its four committed example requests.

## Summary

1. **Add one small pure module, `gfoe/rates.py`.** It turns a recipe and a machine into exact rates. It knows nothing about demand, maps, belts between districts or files.
2. **Keep GFOE's planner.** Demand, existing supply, idle capacity, utilization, limits, districts and siting stay with their current owners.
3. **Start with RC1, a consolidation that changes no output.** In the planning code today, the per-machine rate formula exists twice and the ingredient ratio four times. RC1 leaves one of each, using the current recipe tables.
4. **Switch to exported game data later, in separate milestones.** Built-in tables remain the fallback.
5. **Do not reconstruct module, beacon or quality formulas.** When those features are approved, have Factorio compute the effective values and export them.

## Current architecture

```text
request → engine.read_request / net_targets
        → production.plan             exact demand, limits, machine counts
        → districts.adapter.adapt     exact fractional machines per step
        → districts.planner           districts, modules, links, belts
        → layouts.apply_layouts       checked bank, or whole schematic repeats
        → spatial.place               sites
        → engine.describe_*           capacity, gaps, unmodeled needs
```

What already works in favor of a shared layer:

- `production.py` uses `Fraction` throughout and rejects floats in requests.
- The adapter passes exact fractions to the district planner, and in engine mode the district shares stay exact until `apply_layouts` has finished.
- The planner works in items per minute throughout. Only the unused game-data reader reports belts per second.
- The committed engine examples are compared byte for byte by an existing test, so a behavior change is easy to see.

What does not:

- The same formulas are written out in several planning modules. Productivity would have to be added to each one consistently.
- `RECIPES` and `SPEEDS` are module globals, so another data source cannot be passed in.
- The 900 items/min belt and the 900 and 180 plates/min bank rates are typed in by hand in several places.
- Exact values and display floats meet inside layout matching. See [exact and float comparisons](#exact-and-float-comparisons-in-3b2).

## Calculation inventory

"Consolidate" means the formula moves into the rate layer. "Guard" means the value stays where it is and a test checks that it agrees with the rate layer.

### Rates, ratios and counts

| Where | Calculation | Decision |
|---|---|---|
| `gfoe/production.py:73-76` `machine_rate` | 60 × speed × yield / seconds | **Consolidate, RC1** |
| `gfoe/production_layouts.py:106-110` `layout` | The same formula × machine count, plus its own speed lookup that treats every non-smelting category as `crafting` | **Consolidate, RC1** |
| `gfoe/production.py:92` `balances` | ingredient / yield | **Consolidate, RC1** |
| `gfoe/production.py:159` `requirements` | ingredient / yield | **Consolidate, RC1** |
| `gfoe/engine.py:67-68` `net_targets` | ingredient / yield | **Consolidate, RC1** |
| `gfoe/layouts.py:93` `fit_schematic` | ingredient / yield. New in 3B.2, so not in the extraction's list of three | **Consolidate, RC1** |
| `gfoe/production.py:147,149` | Whole machines for output, with and without headroom | **Consolidate, RC1** |
| `gfoe/layouts.py:142-143` `apply_layouts` | Same rounding for one district's share | **Consolidate, RC1** |
| `gfoe/layouts.py:99-100` `fit_schematic` | Same rounding for whole modules | **Consolidate, RC1** |
| `gfoe/layouts.py:90-97` `fit_schematic` | Nominal module rate and the smallest internal limit | **Consolidate, RC2** |
| `gfoe/production.py:148-157` | Planned capacity, utilization and excess | Keep. Uses the shared rate to describe demand |
| `gfoe/production.py:97-131` `maximum` | Largest achievable fraction under limits | Keep. This is GFOE's solver |
| `districts/adapter.py:52` | Fractional machines = output / `per_machine` | Keep. Divides by the shared rate |
| `districts/adapter.py:34,53` | Splits inputs between idle and new output | Keep. Allocation |
| `gfoe/engine.py:91-93,107` | Installed capacity = machines × `per_machine` | Keep. Accounting on the shared rate |
| `gfoe/layouts.py:123-128` | Requested, installed, surplus, achievable and utilization of a match | Keep. Reporting |

### Belts, banks and logistics

| Where | Assumption | Decision |
|---|---|---|
| `districts/planner.py:23` `Policy.belt` | 900 items/min | **Consolidate the constant, RC3.** `Policy` keeps the parameter |
| `gfoe/model.py:11` `LINE` | 900 items/min | Guard. The research model and its pinned results stay independent |
| `game_data/reader.py:93-97` | belt speed × 480, per second | **Reuse, RC3 and RC4.** The same rule as the mod |
| `gfoe/layouts.py:25-27` `LAYOUTS` | 900, 900 and 180 for 48 furnaces | Guard. Bank data belongs to the catalog |
| `gfoe/spatial.py:374-390` `footprint` | 900 and 180 again, for `/api/plan` bank matching | Guard. Remove only if that endpoint is retired |
| `districts/planner.py:94-101` `lines`, `grows` | Belts per link and growth | Keep. Link policy |
| `districts/planner.py:115-135` `bank`, `156-160` `split` | Module and district size from belt load, at most 48 machines | Keep. Sizing policy fed by shared rates |
| `districts/planner.py:16,403` | 40-stack wagon, wagons/min | Keep until wagon data is planned. `adapter.py` supplies no stack sizes today |
| `districts/planner.py:77-83` | Solid items out per item in, to decide what to make locally | Keep. A siting rule |
| `gfoe/spatial.py:237-239` | Ore stock against one minute of demand | Keep. A stock screen, not a mining rate |

### Fuel, power and the research model

| Where | Assumption | Decision |
|---|---|---|
| `gfoe/engine.py:26-29,145-160` | 90 kW furnaces, assembler power, 4 MJ coal, 1/30 drain | Keep in `unmodeled` until the fuel and power milestone |
| `gfoe/model.py:179`, `solve.py:181`, `audit.py:10` | 125/27 packs per coal, which embeds furnace power, coal energy and plate time | Guard |
| `gfoe/model.py:10` `RATIO` | 2 iron and 1 copper per pack | Keep. Research slice |
| `gfoe/model.py:64` `feed` | 1,800 ore/min per patch | Keep. A declared assumption, not a drill rate |

### Data copies

| Where | Content | Decision |
|---|---|---|
| `gfoe/recipes.py` | 12 recipes, 6 machine speeds | Owner of the built-in data |
| `gfoe/production_layouts.py:13-18` | Two preview-only recipes from base 2.1.25 | Keep apart from planning data |
| `gui/src/request.mjs` | Ingredient names, no amounts or speeds | Keep. A GUI test already compares it with `recipes.py` |
| `districts/examples.py:5-37` | Own recipes and speeds for synthetic examples | Keep. Test input should not depend on the code it tests |
| `adapter.py:40`, `entities.py:52`, `production_layouts.py:46` | Furnace 2 × 2, otherwise 3 × 3 | Not a rate. Replace with exported tile sizes after RC5 |

`gfoe/entities.py` contains geometry only. Its copper-cable and circuit pairing decides positions, not rates.

## Calculation ownership

Six different quantities are easily confused. Each has one owner.

| Capacity type | Meaning | Owning layer | Today |
|---|---|---|---|
| **1. Maximum theoretical machine capacity** | One machine, or N machines, running nonstop with everything supplied | **Rate layer**, `rates.py` | `per_machine`, `craft_ceiling_per_min` |
| **2. Installed layout capacity** | Type 1 for the machines a layout actually builds. Ignores internal shortages | **Layout layer**, `layouts.py`. It decides the count, `rates.py` multiplies | `schematic.installed`, `installed_capacity`, instance `capacity` |
| **3. Ingredient-limited module capacity** | Type 2 reduced by what the module makes for itself | **Layout layer**, `layouts.py`. It declares the internal feeds, `rates.py` computes the minimum | `schematic.ingredient_limited` |
| **4. Demanded operating throughput** | What the plan asks new machines to make | **Production planner**, `production.py` | `operating`, `new_production` |
| **5. Achievable production** | The most that declared ore limits, machine caps and supply allow | **Production planner**, `production.py`. `layouts.py` only projects the result onto one district | `achievable`, `uniform_fraction`, `targets[].achieved`, `schematic.achievable` |
| **6. Verified physical delivery** | Observed in Factorio with real belts, inserters, power and fuel | **Construction validation**, roadmap milestone 4. No code owns it yet | Always unverified |

Rules:

- The rate layer never reports types 4, 5 or 6. It has no input that would let it.
- The rate layer must not decide how much a factory can make. A low type 3 value makes the layout layer install more modules. It does not change `production.maximum`.
- Type 2 is not a promise. `requirements.installed_capacity` shows 1,350 circuits/min in the reference plan although cable limits those modules to 900.
- Type 5 currently ignores districts that could not be placed. That documented limit is unchanged here.
- Rate Calculator reports type 1 for every machine it sees. GFOE uses its formulas for types 1 to 3 and keeps its own model for types 4 and 5.

The request field `installed` is something else again: finished items/min that existing machines could make, declared by the player.

## Proposed interfaces

### Module and dependencies

```text
recipes.py ───────────► rates.py          rates.py imports only the standard library
production.py ────────► rates.py, recipes.py
production_layouts.py ► rates.py, recipes.py
layouts.py ───────────► rates.py, production_layouts.py
engine.py ────────────► rates.py, production.py, layouts.py
```

`rates.py` receives recipe and machine values as arguments. It does not import a table, read a file or know which data source is active.

### Units

| Quantity | Unit |
|---|---|
| Rates | items/min. Fluid units/min later |
| Recipe time | seconds at crafting speed 1 |
| Crafting speed | multiplier |
| Ratios | ingredient units per unit of product |
| Productivity, later | fraction, so 0.1 means +10% |

Rate Calculator works per second. GFOE works per minute, and `MINUTE = 60` appears once, in `rates.py`.

### RC1 functions

```python
MINUTE = 60

@dataclass(frozen=True)
class MachineConfig:
    """One machine as it will run. Only a speed for now."""
    name: str
    speed: Fraction | int

def crafts_per_min(recipe, machine) -> Fraction:
    """MINUTE * machine.speed / recipe.seconds"""

def output_per_min(recipe, machine, count=1) -> Fraction:
    """count * crafts_per_min * recipe.amount. Capacity types 1 and 2."""

def input_ratios(recipe) -> dict[str, Fraction]:
    """Ingredient per unit of product, in recipe order."""

def units_needed(output, per_unit, headroom=0) -> int:
    """ceil(output * (1 + headroom) / per_unit). Machines or whole modules."""
```

`recipes.py` gains `machine_config(category, name) -> MachineConfig`, which holds the only speed lookup.

Ingredient consumption needs no function of its own. It is output × `input_ratios`, for demanded output and for full capacity alike.

### RC2 function

```python
@dataclass(frozen=True)
class ModuleCapacity:
    nominal: Fraction           # type 2, one module
    limited: Fraction           # type 3, one module
    bottleneck: str             # the final product, or the internal item that limits it

def module_capacity(product, nominal, feeds) -> ModuleCapacity:
    """nominal: {item: items/min made in one module}, including product.
    feeds: {internal item: units needed per unit of product}.
    limited = min(nominal[product], nominal[i] / feeds[i] for each internal i)"""
```

- It covers one final product fed by internal items that only that product uses. The catalog has no other case. Anything else raises `ValueError`.
- On a tie the product itself is the bottleneck, then the first item by name.
- The mod supplies the machine rates and net ratios. The minimum is a GFOE rule, as the extraction notes.

### RC3 functions

```python
def belt_items_per_min(belt_speed) -> Fraction:
    """belt_speed * 480 * MINUTE. Both lanes, full compression, no stacking."""

def belt_equivalents(rate, belt) -> Fraction:
    """Exact. The planner decides how to round."""
```

### Error behavior

| Case | Result |
|---|---|
| A float reaches `rates.py` | `TypeError`. A caller bug, so the API answers 500 instead of blaming the request |
| Zero or negative seconds, speed, yield or `per_unit` | `ValueError` naming the field |
| Negative output or headroom | `ValueError` |
| Unknown machine or category in `machine_config` | `ValueError`. Requests are still checked first by `production.validate`, with today's messages |
| Zero output | 0 machines |

No function returns a partial result or a warning. The mod's error states, such as `no-recipe` and `no-fuel`, describe built machines and do not apply to a plan.

### How each component uses it

| Component | Calls | Keeps |
|---|---|---|
| `production.py` | `output_per_min` in `machine_rate`, `input_ratios` in `balances` and `requirements`, `units_needed` | Request rules, demand, supply, idle capacity, limits, utilization, `per_machine` on each row |
| `recipes.py` | Builds `MachineConfig` | Tables, `RAW`, `production_order` |
| `engine.py` | `input_ratios` in `net_targets` | Net and gross targets, gaps, placed capacity, unmodeled needs |
| `production_layouts.py` | `output_per_min` for the craft ceiling | Geometry, ports, repeat offsets, preview-only recipes |
| `layouts.py` | `input_ratios`, `units_needed`, then `module_capacity` | Matching rules, bank priority, caps, machine budget, reasons |
| `districts/adapter.py` | Nothing new. Reads `per_machine` from the plan | Step categories, shares, idle and new output |
| `districts/planner.py` | Nothing. Receives rates and a belt value | Splitting, districts, links, scoring |
| `spatial.py`, `entities.py` | Nothing | Siting and drawing |
| `game_data/reader.py` | Nothing. A later loader calls the reader | Schema and reference checks |

### Exact arithmetic and determinism

- Everything inside `rates.py` is `int` or `Fraction`. Convert to float only when writing a response.
- No tolerances. Rounding up is exact, so data conversion has to be right. See the next section.
- Dictionaries keep recipe order. `inputs` appears in responses, and the committed examples are compared as text.
- Results depend only on the arguments. No global state, clock or environment.

### Later: effective machine configurations

A conceptual interface only. RC1 adds `name` and `speed` and nothing else.

```python
@dataclass(frozen=True)
class MachineKey:               # what the player chose
    machine: str
    quality: str = "normal"
    modules: tuple = ()         # sorted (module, quality, count)
    beacons: tuple = ()         # sorted (beacon, quality, modules, count)

@dataclass(frozen=True)
class MachineConfig:            # what the rate layer needs
    name: str
    speed: Fraction             # effective, everything included
    productivity: Fraction = 0  # machine, module and beacon bonuses
    energy: Fraction = 0        # effective kW, when power is planned
```

A lookup turns a `MachineKey` into a `MachineConfig`. The rate layer sees only the second one, so it never needs a module, beacon or quality rule. New fields have neutral defaults, so existing calls keep working.

### Later: productivity without double-counting

From the extraction, for a product with amount `n` per craft, of which `ignored` is excluded from productivity:

```text
P     = 1 + min(machine productivity + recipe productivity, recipe maximum)
yield = ignored + (n - ignored) * P
output per craft      = yield
ingredients per craft = unchanged
ingredient ratio      = ingredient / yield
```

Rules that keep the bonus from being applied twice:

1. **One place.** Only `effective_yield(recipe, machine)` in `rates.py` reads a productivity value. `output_per_min` and `input_ratios` both call it and no other module multiplies by a bonus.
2. **Ratio or per-craft, never both.** Demand uses the ratio. Capacity uses crafts per minute. For any configuration, ingredient use per machine divided by output per machine must equal the ratio. That becomes a test.
3. **Machine counts need nothing extra.** `per_machine` already contains the bonus.
4. **Existing supply is finished output.** It gets no bonus.
5. **Research is separate.** The recipe's research bonus is player state. The captured machine value must come from a world with no research, or that part would count twice.
6. **Speed penalties** from productivity modules are already in the effective speed.

Example with an illustrative +40% and speed held at 3/4: a circuit assembler still uses 270 cable/min, makes 126 circuits/min instead of 90, and the ratio falls from 3 to 15/7. 270 / 126 = 15/7.

Two consequences for the milestone that adds this:

- `input_ratios` gains a machine argument. `engine.net_targets` runs **before** `production.validate`, so machine names must be checked earlier or a bad name would change from HTTP 400 to 500.
- `production.py` allows one machine per category for the whole plan. Different module setups per product or district need a request change first.

## Data

### Field classification

All 88 fields of the [inventory](rate_calculator_data_requirements.json), each in one class.

**A. Available and sufficient for the first implementation: 7**

| Family | Fields |
|---|---|
| Recipe | `energy`, `ingredients`, `products`, `categories` |
| Crafting machine | `crafting_speed` (normal quality, which is enough), `crafting_categories` |
| Belt | `belt_speed` |

RC1 to RC3 need none of these from the exporter. They run on the built-in tables, which hold the same values. The Game Intelligence check found that all 12 recipes and 6 speeds matched Factorio 2.1.23.

**A2. Already exported, waiting for a later milestone: 18**

| Family | Fields |
|---|---|
| Recipe, item, fluid | `maximum_productivity`, `stack_size`, `default_temperature` |
| Machine and module, normal quality | `module_slots`, `allowed_effects`, `effect_receiver`, `module_effects` |
| Mining drill | `mining_speed`, `resource_categories` |
| Resource | `resource_category`, `mining`, `infinite_resource`, `normal_resource_amount` |
| Inserter | `rotation_speed`, `extension_speed` (both normal quality), `stack_size_bonus`, `pickup_position`, `drop_position` |

**B. Required exporter additions for a later milestone: 16**

| For | Fields |
|---|---|
| Fuel and power | item `fuel_value`, `fuel_categories`, `burnt_result`; machine `max_energy_usage`; `burner_effectivity`; `electric_drain` |
| Mining | `mining_drill_radius`, `fluidbox_presence` |
| Inserters | `bulk` |
| Chests and tanks | `inventory_slots`, `fluid_capacity` (wagons are exported, chests and tanks are not) |
| Research bonuses | technology `effects` beyond recipe unlocks |
| Labs | `researching_speed`, `science_pack_drain_rate_percent`, `lab_inputs`, item `durability` |

**C. Optional future prototype data: 25**

| For | Fields |
|---|---|
| Pollution | recipe `emissions_multiplier`, item `fuel_emissions_multiplier`, machine `emissions_per_second`, `burner_emissions_per_joule`, `electric_emissions_per_joule`, `fluid_emissions_per_joule` |
| Fluid and heat energy | fluid `heat_capacity` and `fuel_value`, `fluid_effectivity`, `scale_fluid_usage`, `burns_fluid`, energy source `fluid_usage_per_tick`, `heat_source` |
| Power generation | `max_energy_production`, `boiler_mode`, `target_temperature`, `minimum_input_temperature`, generator `max_power_output` and `fluid_usage_per_tick`, pump `pumping_speed`, reactor `neighbour_bonus` |
| Beacons | `distribution_effectivity`, `distribution_effectivity_bonus_per_quality_level`, `profile`, `supply_area_distance` |

Beacon fields are optional because the recommended path below reads the finished effect from the game. Beacon coverage in a layout would still need `supply_area_distance`.

**D. Runtime or player-world state: 22**

| Kind | Fields |
|---|---|
| Computed for a built machine | `crafting_speed`, `speed_bonus`, `productivity_bonus`, `consumption_bonus`, `pollution_bonus`, `neighbour_bonus` |
| Force | recipe `productivity_bonus`, `research_unit_ingredients`, `research_unit_energy`, `current_research`, `laboratory_speed_modifier`, `inserter_stack_size_bonus`, `bulk_inserter_capacity_bonus` |
| Surface | `solar_power_multiplier`, `solar_power_property`, `pollutant_type` |
| Map | `resources_under_drill`, `resource_amount`, `machine_recipe`, `fluid_in_machine`, `fuel_in_machine`, `electric_interface_rates` |

### Three stores, never merged

| Store | Holds | Changes when |
|---|---|---|
| **Prototype snapshot**, `gfoe-game-data/1` | Class A to C values | Factorio or mods change |
| **Machine configurations**, new format, later | Effective values for chosen machine, quality, module and beacon setups, computed by the game in a world without research | Factorio, mods or the supported setups change |
| **Player state**, new format, later | Class D force, surface and map values | The player plays |

A plan should name the stores it used. Player state never goes into a snapshot, and private captures stay local.

### Obtaining effective values

Rate Calculator reads effective speed and bonuses from the running game. **It contains no formulas for module, beacon, research or quality effects**, so nothing can be ported.

Recommended path when those features are approved:

1. Extend the exporter to build each supported setup in its disposable world and read back speed, productivity, consumption and pollution. The game stays the authority and GFOE stores numbers.
2. Take research bonuses from player input at first, such as "circuit productivity +20%". Read them from a save only if typing them becomes a burden.
3. Do not reconstruct the formulas from other sources. That needs separate approval and its own verification.

Two points from the extraction are untested: whether beacons need power for their effect to show, and whether values update before the first tick. Try one setup before designing the format.

### Converting exported numbers to fractions

The reader parses JSON decimals into 64-bit floats. A recipe time of 3.2 seconds cannot be stored exactly in that form. Converting the stored binary value directly gives slightly more than 3.2, and the exact round-up then asks for 145 furnaces instead of 144 for 2,700 iron plates/min.

**Policy**

1. Convert once, in the loader. No float goes past it.
2. `int` becomes itself. `bool` is rejected.
3. `float` becomes `Fraction(repr(value))`, the shortest decimal that identifies that float. `planning.exact_rate` already treats request numbers this way.
4. Never use `Fraction(value)` on a float, `limit_denominator` or a tolerance. The first keeps binary noise. The others guess.
5. Whole results are stored as `int`. `Recipe.ingredients` is written to JSON by `/api/catalog`, which cannot serialize a `Fraction`.
6. Range checks are per field: time, speed and belt speed above 0, amounts at least 0. The reader already rejects `NaN` and infinities.
7. Keep the snapshot's SHA-256 and game version with the converted data.

**Limits**

- A value meant as one third arrives as 0.3333333333333333 and stays that decimal. Exact round-up can then need one extra machine at a boundary. If a real recipe is affected, add a named correction with its source instead of a general rule.
- Values that Factorio holds in 32 bits show extra digits. They are deterministic but not the tidy number in the game files. This is expected for inserter speeds. The belt speeds in use are exact in binary.
- The policy recovers the decimal that was written. It cannot prove what the author intended.

**Representative cases.** Expected results are specified here, not executed.

| JSON token | Field | Expected |
|---|---|---|
| `3.2` | recipe energy | `16/5` |
| `3.2000000000000002` | recipe energy, 17-digit form of the same float | `16/5` |
| `0.5`, `0.75`, `1.25` | energy or speed | `1/2`, `3/4`, `5/4` |
| `2` and `2.0` | speed or amount | `int` 2 for both |
| `0.03125` | belt speed | `1/32`, giving exactly 900 items/min |
| `0.007` | probability | `7/1000` |
| `1e-05` | any | `1/100000` |
| `0.3333333333333333` | energy | `3333333333333333/10000000000000000`, not `1/3` |
| `0.014000000432133675` | 32-bit value | `560000017285347/40000000000000000`, kept as is |
| `true` | any number | Rejected |
| `0` or `-1` | energy, speed | Rejected |
| `1e999`, `NaN` | any | Rejected by the reader |
| `3.2` for 2,700 plates/min at speed 1 | end to end | 144 furnaces, not 145 |

### Source and fallback order

| Order | Source | Used when | If it fails |
|---|---|---|---|
| 1 | **A snapshot the player selected** | A path was given when the service started | Stop with the reason. Never fall back silently |
| 2 | **Built-in tables**, `recipes.py`, base 2.1.23 | No snapshot was selected. The normal case in a fresh clone, in CI and without Factorio | Always present |

- **Never automatic.** GFOE does not search for Factorio, run the exporter, download data or pick up a stray file.
- **Never mixed.** One plan uses one source. If the snapshot lacks a supported recipe or machine, loading fails and lists what is missing.
- **Never from a request.** An API request or saved plan cannot name a file path.
- **No new dependency for the default.** `game_data/reader.py` imports `jsonschema`, which the planner and its CI job do not install. The loader imports the reader only when a snapshot is selected and explains how to install the package if it is missing.
- **Version differences are reported, not blocked.** A 2.1.25 snapshot is valid. The plan's assumptions name its version in place of 2.1.23.
- Preview-only recipes stay built-in and outside planning in every case.

The loader accepts only what the planner can represent: one item product, whole amounts, probability 1, solid ingredients, and a category the chosen machine supports. It rejects other recipes by name and never approximates them.

## Minimum viable integration

RC1 to RC5 below. Normal-quality machines, no modules, beacons or research.

| Requirement | Delivered by |
|---|---|
| Per-machine crafting rates | RC1 `crafts_per_min`, `output_per_min` |
| Ingredient consumption and product output | RC1 `input_ratios`, `output_per_min` |
| Machine counts and utilization | RC1 `units_needed`. Utilization stays in `production.py` |
| Internal production ratios | RC1 `input_ratios`, RC2 `feeds` |
| Repeated module capacity | RC2 `module_capacity` with `units_needed` |
| Belt throughput equivalents | RC3 |
| Data from the existing exporter | RC4 checks it, RC5 lets the planner use it |

## Spatial layout contract

This covers the merged 3B.2 code: `layouts.fit_schematic`, `layouts.apply_layouts`, `production_layouts.layout` and `production_layouts.repeated`.

### Who decides what

| Topic | Rate layer | Layout layer | Not known |
|---|---|---|---|
| Internal bottleneck | Minimum over the feeds it is given | Which items stay inside the module and which are inserted directly | Whether the inserters keep up |
| Direct insertion ratio | Ingredient per product | That the district's cable demand matches that ratio exactly and no cable is supplied from outside | Inserter speed |
| Repeats | `units_needed(requested, limited)` | Machine caps, preview budget, growth bays, whole modules only | Routing between copies |
| Partial use | – | Last module takes the remainder: `requested / limited - (repeats - 1)` | How belts share the work |
| Installed surplus | Nominal capacity | `installed - requested`, shown separately from the ingredient limit | – |
| Port throughput | Items/min each material needs at a given output | Which port carries it and which lanes it shares | Delivery to the port |
| Geometry | Nothing | Size, ports, repeat offset, access, rotation | Buildability |

**Mathematical capacity and physical feasibility stay apart.** A port load above one belt is reported as a requirement that is not met. It must not quietly lower `ingredient_limited` or `achievable`, and a load below one belt must not be reported as delivery.

`repeated` copies geometry only. It receives whole counts and uses tile offsets, so it needs no change. The counts must be final before siting, as they are now.

### Example: copper cable and electronic circuits

One module has 3 cable and 3 circuit assemblers, machine 2, with cable inserted directly.

| Step | Calculation | Result |
|---|---|---|
| Type 1, circuit | 60 × 3/4 × 1 ÷ 1/2 | 90/min per machine |
| Type 1, cable | 60 × 3/4 × 2 ÷ 1/2 | 180/min per machine |
| Type 2, nominal module | 3 × 90 circuits, 3 × 180 cable | 270 circuits, 540 cable |
| Feed ratio | 3 cable ÷ 1 circuit | 3 |
| Type 3, limited module | min(270, 540 ÷ 3) | **180 circuits/min**, limited by cable |
| Repeats for 900/min | ceil(900 ÷ 180) | 5 modules, 15 + 15 machines |
| Installed, five modules | 5 × 270 | 1,350/min nominal |
| Surplus | 1,350 − 900 | 450/min that the local cable cannot feed |
| Port load per module at 180/min | 270 copper plate and 180 iron plate in, 180 circuits out | Each below one 900/min belt |

Balanced machines would be 3 cable to 2 circuit. The module has 1 to 1, so circuit machines run at two thirds of nominal at best.

At 810/min, five modules are still needed. Overall use is 0.9 and the last module runs at 0.5. If declared copper ore allows only 600 circuits/min, `achievable` is 600 while `ingredient_limited` stays 900. An existing test covers this case.

**What the port loads do not say.** The district shows two belts of copper plate, while five modules have five copper inlets. How two belts feed five inlets is routing, and it is unplanned.

**A case where the port matters.** The copper-cable strip has six assemblers, a machine ceiling of 1,080/min and one output belt rated at 900/min. District splitting already keeps requests at or below 900. RC3 would report the port limit next to the machine ceiling. Today it is only described in [PRODUCTION_LAYOUTS.md](../experimental/gfoe/PRODUCTION_LAYOUTS.md).

### Exact and float comparisons in 3B.2

| Place | Compared or computed | Kind | Design |
|---|---|---|---|
| `layouts.py:77` | `step["seconds"] != float(recipe.seconds)` | Float with float, both from one fraction | Safe. RC2 compares the fractions |
| `layouts.py:78` | `isclose(craft_ceiling_per_min, per_machine * machines)` | **Float with exact**, relative tolerance 1e-9 | Needed because the formula exists twice. RC1 removes the cause, RC2 makes the check exact |
| `layouts.py:94` | cable demand `!=` circuit demand × ratio | Exact, no tolerance | Keep. A float anywhere upstream would cause a false mismatch |
| `layouts.py:99-100` | Repeats and growth, rounded up | Exact | Keep. The value most sensitive to conversion errors |
| `layouts.py:142-143` | Estimated machines per district | Exact | Keep |
| `layouts.py:117-128` | `schematic` and `headroom` values | Exact, then float for output | Keep. Never read them back into a calculation |
| `layouts.py:50,52,170` | Bank matching uses `required`, already rounded to 6 decimals, a float `growth`, and `up` with a 1e-6 tolerance | **Float** | Preserve in RC1. An exact version could change a match at the boundary, so it needs its own change |
| `production_layouts.py:109-110` | `seconds` and craft ceiling | Float for JSON | Keep as display fields. RC2 gives matching the exact values separately |
| `districts/planner.py:123-135` `bank` | Exact loads with a float tolerance | Mixed | Keep. The planner also accepts float plans |
| `engine.py:91` | instance `output` = float share × float rate, rounded | Float for output | Keep |
| `districts/audit.py` | Balance checks within 1e-4 | Float, deliberately loose | Keep. An independent check should not share the rate code |

In all four committed examples, shares, `operating` and `per_machine` reach `fit_schematic` as fractions and `required` as a float.

## Implementation roadmap

Each milestone is one pull request with its own approval. RC1 to RC3 change no planning result. Milestone 3C is likely to touch `engine.py` and `layouts.py` too, so **do RC1 before 3C or after it, not at the same time**. Before is better, because 3C would otherwise build on the duplicated formulas.

### RC1 · One source for machine rates and recipe ratios (recommended first)

| | |
|---|---|
| **Objective** | One implementation of the machine rate, ingredient ratio and round-up, with identical results |
| **Components** | New `gfoe/rates.py` and `gfoe/test_rates.py`. Edits in `production.py`, `recipes.py`, `production_layouts.py`, `layouts.py`, `engine.py`. Add the test module to `.github/workflows/tests.yml`, which lists modules by name |
| **Interfaces** | [RC1 functions](#rc1-functions) and `recipes.machine_config` |
| **Data** | Existing built-in tables only |
| **Depends on** | Approval of this design |
| **Benefit** | The planner, the layout matcher and the workspace's schematic references all show the same rate from the same code |

Acceptance:

- Reference plan of 1,800 iron plates and 900 circuits/min, net: 2,700 iron plates, 1,350 copper plates, 2,700 cable and 900 circuits gross. Machines needed 144, 72, 15 and 10. Machines installed 144, 96, 15 and 15. Six districts placed on the synthetic reference map. Coal 1458/5 per minute, power 3,900 kW.
- All files in `gfoe/fixtures/engine` unchanged and not regenerated.
- `/api/engine/plan`, `/api/plan`, `/api/catalog` and `/api/layout-references` return the same bytes before and after, on the committed requests and the synthetic engineering cases.
- All existing tests pass unedited.
- The rate formula and `ingredient / yield` appear only in `rates.py`, apart from the places this design marks keep or guard.
- New tests cover hand-calculated rates for all 12 recipes, ratio order, round-up at and just above a whole machine, headroom, zero output, float and invalid input, and guards for the bank rates, `LINE` and 125/27.

Regression risks:

- **Order of `inputs`.** A different dictionary order changes response text.
- **Errors for bad requests.** `net_targets` runs before validation, so it must not start looking up machines.
- **`recipes.py` formatting.** A GUI test reads that file as text. Leave the tables as they are.
- **Import cycle.** `entities.py` and `production_layouts.py` already avoid one with a late import. `rates.py` must import nothing from GFOE.
- **Hidden floats.** Rejecting floats could expose one in a rarely used path. The random engine test helps here.

Excluded: exported data, module capacity, belts, productivity fields, response changes, `districts/`, `spatial.py`, `entities.py`, `model.py` and the GUI.

### RC2 · Module capacity

| | |
|---|---|
| **Objective** | Move the internal limit out of `fit_schematic` and compare exact values |
| **Components** | `rates.py`, `layouts.py`, `production_layouts.py`, their tests |
| **Interfaces** | `ModuleCapacity`, `module_capacity`, and `production_layouts.module_steps(product)` returning exact counts and recipes. `layout()` keeps its JSON shape |
| **Data** | Existing layouts |
| **Depends on** | RC1 |
| **Acceptance** | Same bytes as RC1. The cable and circuit module gives 270 nominal, 180 limited, bottleneck `copper-cable`. 900/min gives 5 repeats and 450 surplus. 810/min gives 0.9 and 0.5 use. Unsupported feed shapes raise. All existing mismatch reasons keep their wording and order |
| **Risks** | An exact check rejecting a layout that `isclose` accepted. Changed order of mismatch reasons |
| **Excluded** | New layouts, bank matching changes, inserter limits, response fields |

### RC3 · Belt equivalents and port loads

| | |
|---|---|
| **Objective** | One belt constant, and the load each module port must carry |
| **Components** | `rates.py`, `layouts.py`, `engine.py` (passes the belt value to `Policy`), `API.md`, the GUI schema and inspector if the field is shown |
| **Interfaces** | `belt_items_per_min`, `belt_equivalents`, an additive `schematic.ports_required` list with item, items/min, belts and whether one belt is enough |
| **Data** | Ordinary belt at 900/min. No belt choice yet |
| **Depends on** | RC2 |
| **Acceptance** | Existing fields unchanged. Circuit module ports show 270, 180 and 180/min. The cable strip shows 1,080/min against 900. Capacity and achievable values do not change. Coal ports are listed without a load, since fuel is not planned |
| **Risks** | Players reading a port load as confirmed delivery. Shared lanes: two items on one belt have half a belt each |
| **Excluded** | Faster belts, stacking, routing, balancing between modules |

This milestone changes responses by adding a field, so the engine examples are regenerated and reviewed.

### RC4 · Read exported recipe data, without using it

| | |
|---|---|
| **Objective** | Load a snapshot into the planner's types and prove that it matches the built-in tables |
| **Components** | New `gfoe/game_catalog.py` and tests |
| **Interfaces** | `load(path) -> Catalog(recipes, speeds, belts, source)`, where `source` holds kind, game version and SHA-256. `compare(catalog) -> list of differences` |
| **Data** | Class A fields. A small handwritten snapshot for tests. Harry's existing local snapshot for one manual comparison, if he still has it |
| **Depends on** | RC1. Independent of RC2 and RC3 |
| **Acceptance** | Every [conversion case](#converting-exported-numbers-to-fractions). Clear rejection of fluids, several products, probabilities and missing recipes. Planner tests still run without `jsonschema`. No planner imports the module |
| **Risks** | Category names differ between game versions, or list several categories |
| **Excluded** | Planning with the data, running or changing the exporter, committing a snapshot |

### RC5 · Plan with a selected snapshot

| | |
|---|---|
| **Objective** | Let the player start GFOE with exported data for the same 12 products |
| **Components** | `production.py`, `engine.py`, `layouts.py`, `production_layouts.py`, `districts/adapter.py`, `api.py`, the launcher, documentation |
| **Interfaces** | A `Catalog` argument that defaults to the built-in tables, in place of direct use of `RECIPES` and `SPEEDS`. The data source shown in the plan's assumptions |
| **Data** | A snapshot chosen at startup, by the [fallback order](#source-and-fallback-order) |
| **Depends on** | RC4 and a decision on how the snapshot is chosen |
| **Acceptance** | No snapshot gives the same bytes as before. A matching snapshot gives the same plan except for the named source. A bad snapshot stops startup with a reason. Schematic layouts use the same source as the plan. A checked bank is not used if its typed-in rate no longer matches, and the reason is shown |
| **Risks** | The widest change in this list. Saved plans may be reopened under other data |
| **Excluded** | New products, alternative recipes, unlock state, modules |

### Deferred mechanics, in dependency order

| Order | Mechanic | Needs first | Notes |
|---|---|---|---|
| D1 | **Productivity and effective configurations** | RC1, RC2, RC5, a request format for machine setups | [Interface](#later-effective-machine-configurations) and [rules](#later-productivity-without-double-counting) above. Start with a bonus typed in by the player |
| D2 | **Modules** | D1, exporter capture of effective values | The first use of the machine configuration store. Check the recipe's and the machine's allowed effects |
| D3 | **Research** | D1 | Player state. Typed in first |
| D4 | **Beacons** | D2, beacon space in layouts | Depends on positions, so it is also a layout feature |
| D5 | **Quality** | D2, values per quality | Machine quality only. The mod does not cover the chance of better output |
| D6 | **Multi-output recipes and fluids** | RC5, a policy for byproducts and recipe choice, pipe links | The mod gives rates per product and no policy. Correlated outputs are reduced to averages |
| D7 | **Mining capacity** | RC5, drill radius and fluid input exported | Uses captured ore positions and amounts. Would replace the assumption behind `raw_limits` |
| D8 | **Fuel and power demand** | RC5, energy fields exported | Replace the constants in `engine.unmodeled` first. Making coal a planned demand is a second step |
| D9 | **Inserter throughput** | RC3, `bulk` exported, the stack-size question settled | Would add an inserter limit to `module_capacity` |
| D10 | **Wagon and container capacity** | RC5 for stack sizes, chest and tank sizes exported | Wagons per minute only. Trains and stations belong to FRO |
| D11 | **Research and lab consumption** | D3, lab fields exported, the lab question settled | Lowest priority. Science packs can already be planned as targets |

D7, D8 and D10 do not depend on D1 to D6 and can move forward if they matter more in play.

**Open issues carried over from the extraction.** They are recorded, not investigated.

- **Inserters.** The mod divides by the hand's stack size twice, once in the divisor and again per item. Settle this before porting any inserter formula. The author also says the rates assume chest-to-chest transfer.
- **Labs.** The author's note says "Lab rates are wrong somehow", and the changelog reports a fix while that note remains. The comment about subtracting the force's speed bonus has no matching code. Do not port lab rates until this is settled.

## Tests for later milestones

Tests check GFOE's implementation and how its parts fit together. They do not audit the mod's formulas.

| Kind | Purpose | Milestone |
|---|---|---|
| Unchanged output | Same bytes on committed and synthetic requests | RC1, RC2, RC5 default |
| Hand values | Rates for the 12 recipes and one module, worked out by hand | RC1, RC2 |
| Agreement | Planner `per_machine` × count equals the layout's ceiling, for every layout product with a planner recipe | RC1 |
| Guards | Hand-typed 900, 180 and 125/27 match the rate layer | RC1 |
| Boundaries | Exactly whole, just above whole, zero, growth | RC1, RC2 |
| Separation | Port loads never change capacity. Placement never changes rates | RC3 |
| Conversion and fallback | The table above, a missing package, a missing recipe, no silent fallback | RC4, RC5 |
| Consistency under a bonus | Ingredient use ÷ output equals the ratio | D1 |

## Licensing and attribution

**Rate Calculator 3.4.2** is by raiguard (Caleb Heuer), MIT License, copyright 2020-2023. Source: <https://codeberg.org/raiguard/RateCalculator>. The full notice is in the [extraction](RATE_CALCULATOR_EXTRACTION.md#licence-and-attribution).

| Source | Licence position | Approach |
|---|---|---|
| Rate Calculator's own Lua | MIT. Copies and substantial portions must keep the notice | Write Python from the documented formulas. Do not vendor the mod |
| `util.product_amount` | Wube's code from Factorio's core library, **not covered by the mod's MIT licence** | Do not copy. If expected product amounts are needed in D6, write them from the documented product fields |
| `flib` | A separate dependency of the mod | Not needed |
| GUI, icons, selection tool, settings, locale | Mod infrastructure. Icons have their own licences | Not used |
| Factorio prototype data | Wube's | Keep snapshots local, as now |

Recommended: in RC1, add the full MIT notice as `docs/licenses/RateCalculator-MIT.txt` and name it in the `rates.py` docstring. RC1's formulas were already in GFOE, so the notice may not be strictly required yet. Adding it once is simpler than tracking when it becomes so. This is an engineering recommendation, not legal advice.

## Unresolved decisions and risks

**For Harry to decide**

| Decision | Needed by | Recommendation |
|---|---|---|
| Approve RC1, and whether it goes before 3C | RC1 | Yes, before 3C |
| How a player selects a snapshot | RC5 | A startup option on the launcher and API service |
| Whether RC3 shows port loads in the inspector | RC3 | Yes, labeled as required and unverified |
| One machine setup per category, product or district | D1 | Per product. Per district only if play shows a need |
| Policy for byproducts and alternative recipes | D6 | Decide with a real oil example |

**Known risks**

- **Two game versions.** Planner data is from 2.1.23, and the two preview-only recipes are from 2.1.25. RC4 can report differences, but someone must choose when to update.
- **Exact rounding is unforgiving.** With no tolerance, a wrong conversion adds a machine. The conversion cases exist for this reason.
- **`/api/plan` keeps its own bank matching** with hand-typed rates. Guards detect disagreement but do not remove the copy.
- **Installed capacity can mislead.** `installed_capacity` counts circuit machines that cable cannot feed. The workspace shows both values. Changing the field is a separate decision.
- **Nothing here is evidence of delivery.** Better rates do not confirm inserters, belts, power or fuel. That still needs tests in Factorio.

## Implementation prompt for RC1

Ready to use after approval.

```text
Implement milestone RC1 from docs/RATE_CALCULATOR_INTEGRATION_DESIGN.md: one shared source for
machine rates, recipe ratios and round-up, with no change in any planning result.

Repository: https://github.com/razzy1991/Factorio-Global-Factory-Optimizer
Branch: <claude or codex>/shared-rates-v01

PREPARATION
1. Fetch main. Confirm that the design PR is merged. If not, stop and tell me.
2. Read AGENTS.md, TASKS.md, MASTER.md and the design document. Follow TASKS.md: record the
   baseline commit, claim the task, push, and open a draft PR before other changes. Stop if another
   active task lists the same files.
3. Recheck the design against current main BEFORE changing code. The design describes 64d55fe.
   - Search again for every rate formula, ingredient/yield ratio, round-up, and hand-typed speed or
     rate in experimental/gfoe and experimental/districts.
   - Confirm the signatures and call sites named in "Calculation inventory" and "RC1 functions".
   - Put a short table of differences in the PR. If a difference changes the scope or an interface,
     stop and ask me.
4. On the unmodified baseline, save the exact response bytes of /api/engine/plan, /api/plan,
   /api/catalog and /api/layout-references. Use the committed engine requests and the synthetic
   engineering cases. Keep them outside the repository.

BUILD
- Add experimental/gfoe/rates.py with MINUTE, MachineConfig(name, speed), crafts_per_min,
  output_per_min, input_ratios and units_needed, as specified in the design. Standard library only.
  No imports from GFOE. int and Fraction only. A float raises TypeError, an invalid value ValueError.
- Add machine_config(category, name) to recipes.py. Do not reformat the tables, because a GUI test
  reads that file as text.
- Replace the duplicates marked "Consolidate, RC1" in production.py, production_layouts.py,
  layouts.py and engine.py. Keep public function names and response fields.
- net_targets runs before request validation. It must not look up machines.
- Add docs/licenses/RateCalculator-MIT.txt with the full notice from the extraction, and name it in
  the rates.py docstring. Do not copy code from the mod or from Factorio's core library.
- Write tests first in experimental/gfoe/test_rates.py and add the module to
  .github/workflows/tests.yml. Cover the RC1 test list in the design, including guards for the bank
  rates in layouts.py and spatial.py, model.LINE and the 125/27 coal ratio.

DO NOT
- Use exported game data, or run or change the exporter.
- Move the module bottleneck, change belts, or add productivity, module, beacon or quality fields.
- Change districts/, spatial.py, entities.py, model.py, the GUI, API responses or saved plans.
- Replace the float tolerances in layouts.select or districts/planner.py.
- Edit existing tests or regenerate fixtures to make them pass.

ACCEPTANCE
- 1,800 iron plates/min and 900 electronic circuits/min, net, still give 2,700 iron plates, 1,350
  copper plates, 2,700 cable and 900 circuits gross; 144, 72, 15 and 10 machines needed; 144, 96, 15
  and 15 installed; six districts placed on the synthetic reference map.
- All saved responses match byte for byte. No file in experimental/gfoe/fixtures/engine changes.
- Every existing Python and GUI test passes unedited. Report skipped tests and why.
- A final search shows the rate formula and ingredient/yield only in rates.py, apart from the places
  the design marks keep or guard.

FINISH
Update your TASKS.md row and add a MASTER.md checkpoint without changing other agents' entries.
Push and leave the PR as a draft. Report the PR URL, baseline and final commits, inventory
differences, test results, the byte comparison and remaining limits. Say that nothing was tested in
Factorio. Stop for my review. Do not merge or start RC2.
```

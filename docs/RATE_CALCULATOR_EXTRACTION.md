# Rate Calculator extraction for GFOE

Implementation reference for a future Python port of the production maths in **Rate Calculator 3.4.2** by raiguard (Caleb Heuer). [Licence and attribution](#licence-and-attribution). Field-by-field inventory: [rate_calculator_data_requirements.json](rate_calculator_data_requirements.json).

- Sections marked **Source** describe what the mod's code does. Sections marked **Proposed** are GFOE adaptations that are not in the mod.
- The mod's maths is taken as the reference. Nothing here was audited, benchmarked or checked in Factorio.
- File references are `scripts/` paths inside the archive, with line numbers.
- No code, engine, catalog, API or GUI changed.

## What the mod is and is not

- **It is a forward calculator.** Given built machines, it sums the maximum rates they consume and produce.
- **It is not a solver.** It never chooses recipes, resolves cycles, splits demand between recipes or turns a target rate into machines. GFOE must keep its own planner for that.
- **It does not compute effects.** Module, beacon, research and most quality effects arrive already applied in values read from the running game. Those are listed under [Runtime gaps](#runtime-gaps-values-the-mod-reads-but-does-not-compute) and their formulas are not reconstructed.
- **It embeds no production data.** No recipes, machines, resources or modules ship in the archive, so there is no extracted dataset file. The only embedded values are [a few constants](#embedded-constants).

## Conventions (Source)

| Quantity | Unit in Factorio API | Conversion used by the mod |
|---|---|---|
| Time | ticks | 60 ticks = 1 s |
| Energy usage and production | J per tick | × 60 = W |
| Material rates | — | items/s or fluid units/s |
| `recipe.energy` | seconds at crafting speed 1 | ÷ crafting speed |
| Belt speed | tiles per tick | × 480 = items/s, both lanes, unstacked |
| Inserter rotation, extension | turns per tick, tiles per tick | see [inserters](#inserter-throughput) |
| Emissions | `emissions_per_second` in pollution/s, `emissions_per_joule` in pollution/J | pollution/s |

`q` below is the entity's quality. `get_x(q)` is a prototype method that takes quality, so the game applies the quality scaling.

## Calculations

### Aggregation and net rates

`calc-util.lua:add_rate` (42–88). Every calculation adds into one table.

```text
key = type / name / quality [+ temperature]
bucket[input|output].rate     += amount        # per second, or W for power and heat
bucket[input|output].machines += 1             # one per contribution, not per unique entity
bucket[...].machine_counts[entity_name] += 1
rate = max(rate, 0); rate < 0.00001 → 0
drop the bucket when both machine counters are 0
```

- Removal (`invert`) subtracts the same values and never creates a bucket.
- Power, heat and pollution are stored as dummy items `rcalc-power-dummy`, `rcalc-heat-dummy` and `rcalc-pollution-dummy`.
- A material with input and output above 0 is an **intermediate** (`gui-rates.lua:update_display_data`, 454–463).

### Entity dispatch

`calc.lua:process_entity` (85–157). One entity can pass through several calculations.

```text
skip blacklisted names
e = prototype.emissions_per_second[pollutant] or 0
if type in (burner-generator, generator):  power out = get_max_power_output(q) * 60
elif electric energy source:               electric()
elif fluid energy source:                  fluid_fuel()
elif heat energy source:                   heat()
if entity has a burner:                    burner()
by type: assembling-machine | furnace | rocket-silo → crafting()
         beacon, boiler, lab, generator, mining-drill, offshore-pump, reactor → own routine
e > 0 → pollution output; e < 0 → pollution input
```

The selection tool only picks the entity types in `prototypes/item.lua`. Fusion generators and reactors, agricultural towers, asteroid collectors and thrusters are not in it.

### Crafting rates, ingredients and products

`calc-util.lua:process_crafter` (216–279). Assembling machines, furnaces and rocket silos.

```text
recipe, rq = entity.get_recipe()
if none and furnace: recipe, rq = previous_recipe
seconds_per_craft = recipe.energy / entity.crafting_speed

for each ingredient:
    input/s = ingredient.amount / seconds_per_craft          # productivity never applies

P = 1 + min(entity.productivity_bonus + recipe.productivity_bonus,
            recipe.prototype.maximum_productivity)
for each product except research-progress:
    n       = util.product_amount(product)                   # expected amount per craft
    ignored = min(n, product.ignored_by_productivity or 0)
    output/s = (ignored + (n - ignored) * P) / seconds_per_craft
```

`util.product_amount` is not part of the mod. It is in Factorio's `data/core/lualib/util.lua` (checked in 2.1.23):

```text
n = amount, or (amount_min + amount_max) / 2
n += extra_count_fraction            if present
n *= independent_probability         if present
n *= shared_probability.max - min    if present
```

| Inputs | Output |
|---|---|
| Recipe energy (s), ingredients and products; effective crafting speed; productivity bonuses (fraction); productivity cap | items/s or units/s per material, quality and product temperature |

- Item ingredients and products take the **recipe** quality. Fluids are always `normal`.
- A furnace with no current or previous recipe reports `no-recipe` and no material rates. Its energy is still counted.
- Rocket silos are treated as crafting continuously. Launch time is not modeled.
- No cap of one craft per tick is applied in 3.4.2. The changelog for 2.4.0 mentions one and a `max-crafting-speed` error type is still declared, but nothing raises it.
- Fluid input temperatures are not handled. The 2.4.0 changelog says this is "due to their complexity".

### Fluid and multi-output recipes

No separate method. Each ingredient and product is its own row in the loop above, fluids included. Probability, ranges and productivity exclusions are applied per product. Shared probability is reduced to each product's expected share, so correlation between outputs is not represented. Outputs at different temperatures stay in separate buckets.

### Mining and resource extraction

`calc-util.lua:process_mining_drill` (479–592).

```text
entities = everything in a square of side 2 * (mining_drill_radius + 0.01) centred on the drill
for each entity:
    seen resource name        → occurrences += 1, total += 1
    category not supported    → skip
    total += 1
    needs fluid, drill has no fluidbox → skip   (already counted in total)
    mining_time = mineable.mining_time
    if infinite: mining_time /= amount / normal_resource_amount   # first patch entity seen
speed = prototype.mining_speed * (1 + speed_bonus) * (1 + productivity_bonus)

for each resource:
    ops = speed / mining_time * occurrences / total
    fluid input/s = (fluid_amount / 10) * ops / (1 + productivity_bonus)
    for each product: output/s = util.product_amount(product) * ops
```

| Inputs | Output |
|---|---|
| Mining speed, radius (tiles), resource categories, fluidbox presence; resource mining time (s), products, required fluid and amount, infinite flag, normal amount; resource entities and their amounts under the drill; speed and productivity bonuses | products/s and required fluid units/s, always `normal` quality |

- "Ten mining operations per fluid consumed" is the author's comment on the `/ 10`.
- `mining_speed` and `mining_drill_radius` are read from the prototype without a quality argument.
- `resource_drain_rate_percent`, patch depletion and belt stacking are not used.
- No resources found reports `no-mineable-resources`.

### Offshore pump

`process_offshore_pump` (597–605). `output units/s = get_pumping_speed(q) * 60`, for the fluid currently in the pump. No rate if it holds none. Normal pumps only contribute their power use.

### Burner fuel

`process_burner` (95–148). Any entity with a burner.

```text
fuel = currently_burning, else first item in the fuel inventory, else error no-fuel
E = get_max_energy_usage(q) * (1 + consumption_bonus)               # J/tick
fuel items/s = E * 60 / (burner.effectivity * fuel.fuel_value)
burnt_result, if any: output at the same rate
pollution/s += burner.emissions_per_joule[pollutant] * E * 60 * fuel.fuel_emissions_multiplier
```

Fuel value is in J. Fuel and burnt result take the fuel's quality, but the fuel value is read from the item prototype.

### Electric power

`process_electric_energy_source` (286–343).

```text
electric-energy-interface: out = power_production * 60; in = power_usage * 60; stop
E = get_max_energy_usage(q) or 0
if 0 < E < max_int53:
    P = E * (1 + consumption_bonus)
    if E != drain: P += drain
    power in (W) = P * 60
    pollution/s += emissions_per_joule[pollutant] * E * (1 + consumption_bonus) * 60   # no drain
G = get_max_energy_production(q)
if 0 < G < max_int53:
    if solar-panel: G *= surface.solar_power_multiplier
                        * surface["solar-power"] / default["solar-power"]
    power out (W) = G * 60
```

`max_int53` comes from the mod's library dependency `flib`. Generators and burner generators skip this routine and use `get_max_power_output(q) * 60`. Electric power input is hidden by default in the GUI, but is always calculated.

### Fluid-fuelled and fluid-heated machines

`process_fluid_energy_source` (350–398).

```text
fluid = fluidbox 1 (boilers: the last fluidbox), else error no-input-fluid
E = get_max_energy_usage(q) * (1 + consumption_bonus)
if scale_fluid_usage:
    if burns_fluid and fuel_value > 0:  units/s = E * 60 / (fuel_value * effectivity)
    else:  dT = current fluid temperature - default_temperature
           if dT > 0:                   units/s = E * 60 / (dT * heat_capacity * effectivity)
           else:                        no rate, no error
else:                                   units/s = fluid_usage_per_tick / effectivity * 60
return pollution/s = emissions_per_joule[pollutant] * E * 60     # replaces e, not added to it
```

### Boiler

`process_boiler` (177–210). Only `boiler_mode = output-to-separate-pipe`. The author notes that `heat-fluid-inside` produces and consumes no fluid, so only its energy source counts.

```text
for side in (input fluidbox 1, output fluidbox 2):
    Tmin  = prototype.minimum_input_temperature or that fluid's default_temperature
    units/s = get_max_energy_usage(q) * 60 / ((target_temperature - Tmin) * fluid.heat_capacity)
```

No input fluid reports `no-input-fluid`. No output fluid leaves out the output row. `consumption_bonus` is not applied to the fluid rates.

### Generator

`process_generator` (403–420). `input units/s = get_fluid_usage_per_tick(q) * 60`. Power output is set in the dispatch step. Fluid temperature does not change either value.

### Heat and reactors

`process_heat_energy_source` (425–436), `process_reactor` (610–624).

```text
heat consumed (W) = get_max_energy_usage(q) * (1 + consumption_bonus) * 60
reactor heat out (W) = get_max_energy_usage(q) * (1 + neighbour_bonus) * (1 + consumption_bonus) * 60
```

Reactor fuel goes through the burner routine.

### Labs

`calc.lua:new_calculation_set` (47–72), `process_lab` (441–474).

```text
units_per_second_at_speed_1 = 1 / (current_research.research_unit_energy / 60)
L = units_per_second_at_speed_1 * (1 + speed_bonus) * get_researching_speed(q)
    * science_pack_drain_rate_percent / 100
for each research ingredient:
    packs/s = ingredient.amount * L / (item.get_durability() or 1)
```

Errors: `no-active-research`, or `incompatible-science-packs` if the lab rejects any ingredient. Pack quality is always `normal`. `force.laboratory_speed_modifier` is stored as `speed_modifier` but not used.

**The author's own caveats, carried over as written:**

- `TODO: Lab rates are wrong somehow. :(` (line 452)
- `XXX: Due to a bug with entity_speed_bonus, we must subtract the force's lab speed bonus and convert it to a multiplicative relationship` (lines 453–454). No subtraction appears in the code below the comment.
- `TODO: Select quality` (line 469)
- Changelog 3.4.0: "Lab rates are incorrect. This will be fixed in a future update." Changelog 3.4.1: "Fixed that lab rates were incorrect. (#230, #231)". The TODO remains in 3.4.2.

### Beacons, modules, productivity and speed

The mod has **no module or beacon formula**. `process_beacon` (168–172) only reports `no-power`. The effects reach the calculations as `entity.crafting_speed`, `speed_bonus`, `productivity_bonus`, `consumption_bonus` and `pollution_bonus`. See [Runtime gaps](#runtime-gaps-values-the-mod-reads-but-does-not-compute).

### Quality

- Machine quality scales rates through the `get_x(q)` methods and `entity.crafting_speed`.
- Material quality is a label: recipe quality for items, `normal` for fluids, mining and labs.
- **Not supported:** the chance of producing a higher quality, quality module effects on output mix, and recycling loops as a quality process.

### Belt equivalents

`gui-util.lua:get_divisor` (97–155), `gui-rates.lua:update_display_data` (403–514).

```text
belts = items_per_second / (belt_speed * 480)
```

Items only. Full compression of both lanes, no belt stacking. Power, heat, pollution and fluids are filtered out.

### Container, wagon and tank equivalents

Same functions. `T` is 1, 60 or 3600 for per second, minute or hour.

```text
containers or cargo wagons per period = items_per_second * T / inventory_slots / item.stack_size
tanks or fluid wagons per period      = units_per_second * T / fluid_capacity
```

Relevant to GFOE's train logistics. No quality argument is passed for either capacity.

### Inserter throughput

`gui-util.lua:calc_inserter_cycles_per_second` (74–93) and `get_divisor`.

```text
a = angle between pickup and drop vectors (acos of the clamped dot product)
ticks = max(2 * ceil(a / 2π / rotation_speed(q)),
            2 * ceil(|len_pickup - len_drop| / extension_speed(q)))
cycles/s = 60 / ticks
S = 1 + inserter_stack_size_bonus + (bulk ? force bulk bonus : force inserter bonus)
divisor = cycles/s * S
value = items_per_second / divisor / min(item.stack_size, S)
```

The last line is what the code does: stack size enters in the divisor and again per item (`gui-rates.lua` 448–452). It is recorded as written and not checked. Settle it before porting.

The author's caveat: rates are estimates that assume container-to-container transfer and default pickup and drop positions. Belts or altered positions give different rates.

### Machine ratios and repeated modules

`gui-rates.lua` (290–299, 416–426).

```text
per_machine   = rate / machines
net           = output.rate - input.rate                       # rounded to 0.00001
net_machines  = net / (output.rate / output.machines)          # + surplus producers, - shortfall
N copies      : every rate and machine count * N               # manual multiplier; watts too
```

`net_machines` assumes all producers of that material are alike. `machines` counts contributions, so an entity that adds one material twice counts twice.

### Error states

`no-recipe`, `no-fuel`, `no-input-fluid`, `no-mineable-resources`, `no-power`, `no-active-research`, `incompatible-science-packs`. They accompany partial results and never stop the calculation.

## Runtime gaps: values the mod reads but does not compute

The game supplies these already computed. The formulas are not in the mod and are **not reconstructed here**.

| Value read | Used for | Already includes (per runtime API docs) | Data GFOE would need |
|---|---|---|---|
| `LuaEntity.crafting_speed` | crafting | modules, beacons | base speed per quality, module effects per quality, module slots per quality, beacon data below, effect receiver base effects |
| `LuaEntity.speed_bonus` | mining, labs | force, modules, beacons | same, plus research speed modifiers |
| `LuaEntity.productivity_bonus` | crafting, mining | force, modules, beacons | module and base productivity, mining and lab research levels |
| `LuaRecipe.productivity_bonus` | crafting | the force's research for that recipe | `change-recipe-productivity` technology effects and the levels researched |
| `LuaEntity.consumption_bonus` | power, fuel, heat | not stated | module consumption effects, beacon data |
| `LuaEntity.pollution_bonus` | crafter pollution | not stated | module pollution effects, beacon data |
| `LuaEntity.neighbour_bonus` | reactor heat | current neighbours | prototype `neighbour_bonus` and reactor adjacency |
| `get_x(quality)` methods | power, fluid, research, pumping, inserters | quality | values exported for each quality |
| `LuaForce` stack bonuses | inserters | research | researched levels |

Beacon data GFOE would need: `distribution_effectivity`, `distribution_effectivity_bonus_per_quality_level`, `profile`, supply area per quality, module slots, allowed effects and categories, quality multipliers, and beacon and machine positions.

**Proposed ways to close the gap,** in order of preference:

1. **No modules, beacons or research bonuses** (today's GFOE assumption): every bonus is 0 and crafting speed is the prototype speed. Nothing more is needed.
2. **Capture computed values.** Extend the exporter to build each configuration GFOE supports (machine, quality, modules, beacons) in its scratch world and read the `LuaEntity` values back. This keeps the game as the authority. Untested: powering beacons and whether values update before the first tick.
3. **Reconstruct the formulas** from another trusted source. Needs separate approval and its own verification.

## Data sources

### Embedded constants

| Value | Meaning | Source |
|---|---|---|
| 60 | ticks per second | throughout |
| 480 | belt speed to items/s | `gui-util.lua` 140 |
| 10 | mining operations per `fluid_amount` | `calc-util.lua` 537 |
| 1, 60, 3600 | per second, minute, hour | `gui-util.lua` 167–173 |
| 0.00001 | rate zero threshold | `calc-util.lua` 80 |
| `buffer-depot`, `fluid-depot`, `fuel-depot`, `request-depot` | skipped entities (Transport Drones) | `calc.lua` 74–80 |
| entity type list | what can be selected | `prototypes/item.lua` 3–36 |

### Dynamic data and the existing exporter

Everything else comes from the running game. [experimental/game_data](../experimental/game_data) already exports part of it headlessly (`gfoe-game-data/1`). It was read, not changed or run.

| Family | Already exported | Missing |
|---|---|---|
| Recipes | ingredients, products (with amounts, probability, temperature and productivity exclusions as returned), energy, categories, enabled, hidden, allowed effects and module categories, maximum productivity, surface conditions | `emissions_multiplier` |
| Crafting machines | crafting speed, categories, fixed recipe, module slots, allowed effects and categories, effect receiver, footprint | energy usage, energy source details, `emissions_per_second` |
| Mining drills | mining speed, resource categories, drain rate, module fields, footprint | mining radius, fluidbox presence, energy usage and source, emissions |
| Resources | **complete**: category, mining time, products, required fluid and amount, infinite flag and amounts | — |
| Belts | **complete**: belt speed | — |
| Inserters | rotation and extension speed, stack size bonus, pickup and drop positions | `bulk` |
| Wagons | cargo slots, fluid capacity | — |
| Items | type, stack size, placement, module effects and category | `fuel_value`, `fuel_categories`, `burnt_result`, `fuel_emissions_multiplier`, tool durability |
| Fluids | default and max temperature | `heat_capacity`, `fuel_value` |
| Entity types not exported at all | — | beacon, lab, boiler, generator, burner generator, offshore pump, reactor, solar panel, electric energy interface, container, logistic container, storage tank |
| Quality | — | qualities, per-quality machine and module values |
| Technologies | prerequisites, recipe unlocks | other effects (recipe productivity, mining productivity, stack sizes, lab speed), research unit ingredients, energy and count |
| Surfaces and map | location surface properties and defaults | solar multiplier, pollutant type, current research, researched levels, resource amounts (GFOE map captures hold these amounts) |

**Proposed exporter work** (not done): add the missing prototype fields and entity types to `control.lua`, add them to `schema.json` and `reader.py`, and give the format a new version. The schema currently restricts entity `type` to the exported list, so new types fail validation until it changes. Force, surface and map values belong in a separate capture from a player's world, not in the stock prototype snapshot.

## Mapping to GFOE

Paths are under `experimental/`.

| Calculation | GFOE today | Missing | Proposed integration point |
|---|---|---|---|
| Per-machine craft rate | `gfoe/production.py:machine_rate`, `gfoe/production_layouts.py:layout` (`craft_ceiling_per_min`) | effective speed instead of the fixed `SPEEDS` table | one pure `rates` function used by both |
| Ingredient demand | `production.py:balances`, `requirements`, `gfoe/engine.py:net_targets` | productivity: divide by effective yield, not `recipe.amount`, in all three | same three functions |
| Recipes and machines | 12 recipes in `gfoe/recipes.py`, 6 machine speeds | exported data as the source | loader over `game_data/reader.py` |
| Multi-output and fluids | rejected | product lists, expected yields, byproduct and recipe-choice policy (**not provided by the mod**), pipe links | `recipes.py:Recipe`, `production.py`, `districts/adapter.py` |
| Productivity, speed, modules, beacons | none | bonuses per machine configuration, runtime gaps above | a machine configuration passed to `rates` |
| Quality | none | per-quality machine values, quality on material keys | same, later |
| Mining | ore is a declared `raw_limits` rate | drill rate and patch coverage | new step beside `raw_limits`, using captured resource positions and amounts |
| Belt equivalents | `districts/planner.py:Policy.belt` = 900/min, `reader.py:unstacked_items_per_second` (same ×480 rule) | belt tier choice | set `Policy.belt` from the chosen belt |
| Containers, wagons, tanks | `districts/planner.py:interface` computes `wagons_per_min` from `WAGON` = 40 stacks and optional `stacks`, which `adapter.py` does not supply | stack sizes from data, fluid wagons, chests and tanks | `districts/adapter.py` and district links |
| Inserters | layout geometry only | throughput check | layout catalog validation |
| Fuel | `engine.py:unmodeled` with `BURNER_KW`, `COAL_KJ` | effectivity, fuel choice, burnt result, fuel as planned demand | exported energy and fuel fields into `unmodeled`, later into demand |
| Power | `engine.py:unmodeled` with `ELECTRIC_KW` and 1/30 drain | drills, inserters, beacons, pollution | same |
| Labs, boilers, generators, reactors, pumps | none | all | only when power or research is planned |
| Net rates and ratios | `requirements` (`required_machines`, `utilization`, `excess_capacity`) | surplus and shortfall per material for a built layout | layout or district audit |

**Difference to keep in mind.** The mod reports **maximum** rates with every machine running. GFOE plans **demanded** rates and reports utilization. Use the mod's formulas for capacity and keep GFOE's demand model for consumption. For power, GFOE already charges working machines for use and every built machine for drain, while the mod charges every machine for both.

### Capacity and ratios for repeated production modules (Proposed)

Inputs needed for one module:

- per recipe step: machine name, count and quality, and its effective speed and bonuses
- recipe energy, ingredients, products and productivity cap
- which materials pass by direct insertion
- per port: material, medium, belt tier and lanes used, or pipe
- fuel or power per machine
- footprint and repeat offset (already in `production_layouts.py`)
- inserter configuration, if inserters are to limit capacity

```text
in_i, out_i = count_i * per-machine rates                      # from the crafting formula
internal material m: ratio_m = supply_m / demand_m
scale s = min(1,
              supply_m / demand_m              for each direct-insertion material,
              port_capacity / port_rate        for each belt or inserter limit)
module output = s * out_final
copies = ceil(required * (1 + growth) / module output)
totals = copies * module (machines, inputs, outputs, fuel, power)
```

Only the per-machine rates, net ratios and multiplication by N come from the mod. The bottleneck `min` is a GFOE rule. For example, `PRODUCTION_LAYOUTS.md` notes that cable supply caps the paired cable and circuit cell at 180 circuits/min, while `districts/planner.py:bank` limits module size by belt load. A single `s` suits a chain ending in one product. Multi-output modules need a stated byproduct policy first.

## Licence and attribution

Calculation methods are derived from **Rate Calculator 3.4.2** by raiguard, <https://codeberg.org/raiguard/RateCalculator>. Archive `RateCalculator_3.4.2.zip`, SHA-256 `9b92849a4d95ec25910000748cbcace2171098bdb3bedc96c267f727fc7775b5`. The mod itself is not vendored. Keep this notice with any port:

```text
MIT License

Copyright (c) 2020-2023 Caleb Heuer <ch@raiguard.me>

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

The archive's icon notices (Font Awesome 5, CC BY 4.0, and Icons8) cover artwork that was not copied. `util.product_amount` is Wube Software's code in Factorio's core library. It is described here, not copied.

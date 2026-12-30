# Production District Planner v0.2: design and prototype

Turns a calculated production plan into modular districts with sizes, interfaces and reserved growth. It does not choose positions, routes or blueprints. Graphical Preview 0.1 connects the prototype to Production Planner v0.1 through [adapter.py](adapter.py). Spatial placement follows the district audit in the [local API](../gfoe/API.md).

Baseline: `67ee79fadcbcfc5023e01e6d2d8710155d792cf7` on `main`. Branch: `claude/production-district-design`.

```text
python -B -m experimental.districts circuits          # or science, mall, path/to/plan.json
python -B -m experimental.districts science --growth 1 --belt 1800 --place electronic-circuit=central
python -B -m experimental.districts mall --json
python -B -m experimental.districts experimental/gfoe/production_plan.json --json
python -B -m unittest experimental.districts.test_districts
```

## Boundaries

| Stage | Decides | Must not decide |
|---|---|---|
| Production plan (v0.1) | Recipes, rates, machine type and count, feasibility | Where anything goes |
| **District planning (this)** | Grouping, central or distributed production, module sizes, reserves, interface rates, reuse | Coordinates, orientation, routes |
| Spatial placement (later) | District position and rotation, terrain, station access, located ports | Recipes or rates |
| Physical construction (existing engines) | Smelter fit, belts, rails, blueprints | District grouping |

Every interface has `"port": null` because an unlocated demand has no routable port in the [unified architecture](../../GFOE_UNIFIED_ARCHITECTURE.md). Placement fills it in later.

## How it works

1. **Reuse.** Use idle machines at every matching existing site, then empty slots there, then construct the rest. The recipe and machine must both match. Existing sites are always protected. The planner never proposes redevelopment and always reports it as 0.
2. **Start districts.** Each mine stands alone. Science packs share a district until it holds 96 pack machines, and mall products do the same. Small factories stay together and large ones split.
3. **Place each supplier after its consumers.** For a shared item, compare one central district with production beside each consumer. The lower weighted cost wins, and the player can override it for any step.
4. **Size the modules.** One module holds one recipe and is limited by what its belts can carry. Small mall recipes share mixed rows of up to 12 machines and four solid inputs.
5. **Reserve growth.** Count empty slots first, then reserve whole modules until 50% more output fits.
6. **Audit.** A separate check recomputes balances, machine counts, reserves and existing capacity.

Manufacturing can join manufacturing, science or mall districts. Processing joins only other processing, so smelting stays with the Smelter Optimizer. A step stays central if it has several products, if several steps make its item, or if it is part of a recipe loop.

### Central or distributed

Each cost is divided by the worse of the two options, then weighted.

| Weight | Cost |
|---|---|
| Construction 20% | Machines after rounding up at each site |
| Logistics 35% | Whole belts between districts, counting only belts added to links a consumer already has |
| Space 15% | Module area including reserves |
| Expandability 30% | Producer sites to extend, plus links that need another belt at the planned growth |

`throughput_ratio` is solid items out per solid item in. Cable (2.0) expands, so it tends to sit beside its consumer. Gears (0.5) and steel (0.2) compress, so shipping the product saves belts once flows fill them. The belt counts carry this into the score.

### Headroom

These are multiples of planned output, kept separate because the smallest one limits growth.

- **Production**: installed machines against required machines. No building needed.
- **Spatial**: every empty slot and reserved module filled.
- **Logistics**: belts in use now. `reserved_belts` lists how many to leave room for.

### Footprints

A module is two rows of machines around a shared output belt, with input belts outside. The formula gives 55 × 11 for 48 stone furnaces with a two-tile gap, and a test checks that this equals `gfoe.model.Bank`. Assembler footprints use the same formula and have not been checked against a real build. District sizes add a four-tile border and four tiles between columns.

## Worked examples

Synthetic rates, assembling machine 2, stone furnaces, yellow belts, 50% growth.

| Example | Result |
|---|---|
| **Circuits**, 900/min | One district, about 39 × 64. 10 circuit and 15 cable machines, one reserved module each. Takes 900 iron and 1,350 copper plates/min. |
| **Circuits with an old site** | Reuses 2 idle machines, fills 3 empty slots and builds 5 new circuit machines. Half the cable is made in the new district. The rest gets its own district to supply the old site. |
| **Science**, 90/min red and green | One science district, about 62 × 82, with its own gears, circuits, inserters and belts. Iron and copper smelting stay separate. |
| **Science**, 900/min | Red and green split into two districts, each making its own gears. 8 iron and 3 copper smelter modules built, 4 and 1 reserved. |
| **Mall**, five products | One district, about 44 × 53. Five products share one row, with a second row reserved. Gears, circuits and cable are made inside. |

Four products sharing one item show both outcomes: circuits at 20/min each are made centrally, and cable at 1,500/min each is made beside each product.

## Data

Input step, defined in [contract.py](contract.py). Rates are per minute for the whole step.

```json
{"id": "copper-cable", "recipe": "copper-cable", "category": "manufacturing",
 "machine": "assembling-machine-2", "machine_size": [3, 3], "machines": 15,
 "inputs": {"copper-plate": 1350}, "outputs": {"copper-cable": 2700}}
```

A plan also has `targets`, `supplies` from outside, and optional `stacks`, `fluids` and `existing` sites such as:

```json
{"site": "old", "recipe": "electronic-circuit", "machine": "assembling-machine-2",
 "machines": 6, "committed": 4, "free_slots": 3}
```

Output district, shortened:

```json
{"id": "electronic-circuit", "kind": "manufacturing", "protected": false, "size": [39, 64],
 "modules": [{"id": "electronic-circuit/electronic-circuit", "machine": "assembling-machine-2",
   "steps": {"electronic-circuit": {"share": 1.0, "required": 10.0, "machines": 10}},
   "machines": 10, "slots": 10, "built_modules": 1, "reserved_modules": 1,
   "module_size": [22, 13], "direct": ["copper-cable"]}],
 "inputs": [{"item": "iron-plate", "rate": 900.0, "medium": "belt", "belts": 1, "reserved_belts": 1,
   "wagons_per_min": 0.225, "port": null}],
 "headroom": {"production": 1.0, "spatial": 2.0, "logistics": 1.0}}
```

The result also lists `links` between districts, `decisions` with scores and reasons, `unmet` rates and `warnings`.

## Approaches compared

| Approach | Verdict |
|---|---|
| Fixed rules, such as always making cable on site | Simplest, but cannot apply the approved weights or adapt to scale |
| **Rules plus one two-way score per shared item** | **Chosen.** Explainable, repeatable, no dependencies |
| Joint optimization of all districts | Defer until real plans show the simple method choosing badly |

## Provisional input assumptions

- `machines` is the exact requirement and may be fractional. Rounded counts work but build slightly more.
- A plan lists production still needed. Output already committed at existing sites is not included.
- The plan chooses the machine, so assisted machine selection stays with the planner before this one.
- Fuel is listed as a step input if it needs a belt.
- `module_machines` fixes a module's size, as with the 48-furnace catalog module.
- An input plan that does not balance still produces districts. The shortage appears in `unmet` and `complete` is false.

## Limitations

- Not tested in Factorio. Sizes are estimates and belt counts are nominal capacity, not verified delivery.
- An item that expands and has a single local consumer is assumed to be inserted directly. The ratios and layout for that are not checked.
- Suppliers are chosen one at a time, so the result is not a proven optimum.
- New production for an existing site gets its own district, because space beside the old site is unknown here.
- Fluids count as one pipe with no flow limit. Beacons, modules, power, quality and Space Age mechanics are not modeled.
- Mall products leave by chest in practice, but the interface lists them as one belt each.
- Nothing limits a district's final size by default. `plan_districts(raw, instances=True)`, used by the [production-driven engine](../../GFOE_PRODUCTION_ENGINE.md), repeats districts instead.

## Acceptance criteria for v0.2

Met by this prototype:

- [x] Every step is fully assigned and targets are never lowered. Shortages are reported.
- [x] The audit passes on all examples and 400 random plans, and rejects tampered results.
- [x] Reuse comes before expansion, and expansion before construction. Protected sites never lose machines.
- [x] Reserves cover the requested growth, and the three headrooms are reported separately.
- [x] The smelter footprint matches the existing catalog bank.
- [x] The same input always gives the same output, and the input is not changed.

Still needed for v0.2:

- [x] A merged v0.1 plan runs through an adapter, with its totals matching v0.1.
- [ ] One circuit module and one mall row are built in Factorio and compared with their estimated sizes.

## Decisions for Harry

1. **Default growth reserve.** The prototype uses 50%. More reserve means larger districts.
2. **Largest district.** The master plan leaves the base grid cell undecided. A maximum side length would let the planner split oversized districts.

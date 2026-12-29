# Production District Planner v0.1 · independent technical review

The approved architecture is sound for v0.1 if the material calculation stays exact, small and separate from placement. The main risk is at the join with existing GFOE code, which assumes whole-number rates and automation science only. Two existing functions give wrong answers for fractional demand without raising an error.

Reviewed from `main` at `67ee79f`. Codex's branch was not inspected. No production code, tests, MASTER.md or TASKS.md were changed. The [reference scenarios](experimental/gfoe/reference/production_v01_scenarios.json) hold the exact expected values.

## Fix or guard first

| # | Failure | Evidence | Mitigation |
|---|---|---|---|
| F1 | `ceildiv` under-builds for fractions. `ceildiv(Fraction(1,2), 90)` returns 0 machines, and `ceildiv(Fraction(9001,10), 900)` returns 1 module instead of 2. | Run on `main`. `layouts()` returns one 900/min module for a demand of 900.1. | Use `math.ceil(Fraction)` in the planner. Round each ore up to a whole number once, after adding all demand, before calling existing code. |
| F2 | Float rounding adds machines. 630 items/min at 0.5 s, speed 0.75 and +40% needs exactly 5 machines, but floats give 6. | `math.ceil((630/60)/(1.4*0.75/0.5))` returns 6. | Use `Fraction` from input to the final rounding. Never fix it with a tolerance. |
| F3 | `solve()` only knows two iron per copper. To cover S1 (900 iron, 1,350 copper) it needs q = 1,350, so it builds three iron modules where one is enough. | `RATIO` is used in `solve`, `audit`, `limits` and `transfer`. | Call `layouts()` and `allocate()` for each ore with its own demand. Do not convert a general plan to SPM. |
| F4 | District land can overlap planned smelters. `World.clear()` still reports a chosen smelter bank as free. | Run on the synthetic fixture. | Also subtract prior and selected banks, their spare slots, and connector tiles from `transfer.routes`. |
| F5 | Ore can be promised twice. `allocate()` starts from full patch capacity on every call. | `offers()` in `model.py`. | Add all demand for an ore and call once, or reduce patch capacity by committed withdrawals first. |
| F6 | Installed machines are treated as free to use. | `solve()` plans the total rate, so installed units serve the new target. It has no record of commitments. | Keep separate installed, committed, surplus and planned values (see Existing capacity). |

## Material calculation

**Balance.** For each item, produced = used + delivered + declared surplus. Work in crafts/min. With bonus `p`, a craft yields `amount × (1 + p)` and still uses its full ingredients.

**Order of work.** Choose one recipe per item, sort the graph from products to raw materials, add all demand for an item, and only then expand its recipe. This handles several targets and shared intermediates without double-counting. Two shortcuts fail: expanding an item on first visit misses later demand, and skipping a target because it is also an intermediate loses its delivery.

**Machines.** `ceil(crafts/min × seconds ÷ (60 × speed))`, once per recipe in each shared pool. Splitting a pool across districts keeps the crafts but can add machines. S3 needs 32 assemblers when shared and 34 when each target is planned alone.

**Productivity.** Three rules cause most errors:

- Productivity modules also slow the machine. Assembling machine 3 with four level 3 modules runs at speed 0.5.
- Recipes must allow productivity. In base 2.1.23, belts, inserters, pipes and rails do not.
- Returned catalysts get no bonus. Kovarex at +20% nets 1.2 uranium-235 per craft, not 9.2.

Recipe productivity is capped at +300% by default.

**Coal.** Furnace fuel and coal ingredients share one limit. S2b needs 79.38/min for fuel and 67.5/min for plastic.

## Existing capacity

| State | Meaning | Can supply a new target? |
|---|---|---|
| Installed | Built, at its nominal rate | Only through surplus |
| Committed | Rate already promised to a use | No |
| Surplus | `max(0, installed − committed)`, unknown if commitment is unknown | Yes, once in total |
| Planned | Approved but not built, owned by a plan | No, unless the player links the two plans |

- **Surplus is per stage.** Reusing circuit capacity still uses cable, iron and copper. In S5, 300 circuits/min are spare but the spare cable supports only 120, so cable also needs six new machines.
- **Existing assemblers start as unknown.** `extract.py` reads structure names and boxes but no recipes. Protect them and count zero surplus until the player declares a recipe and commitment.
- **Flag over-commitment.** If committed exceeds installed, report the deficit. Do not hide it as zero surplus.
- **Earlier proposals list assemblers without positions.** `gfoe-proposal-1` stores only gear and pack counts, and rejects any other machine type. Give the planner its own versioned format and ask for the location of those machines.

## Centralized or on site

Moving a stage by `x` tiles from its consumer towards its source changes hauling by `x × (output − input)` items/min. This gives a simple rule for belts:

| Stage | Items out per item in | Stacks out per stack in | Default |
|---|---:|---:|---|
| Copper cable | 2 | 1 | Next to its consumer. S1 needs 2,700 cable/min (3 belts) or 1,350 copper (1.5 belts) |
| Iron stick | 2 | 2 | Next to its consumer |
| Pipe, transport belt | 1 | 1 | Either. Let rounding and space decide |
| Iron gear wheel | 1/2 | 1/2 | Near plates, or shared |
| Circuit, with cable on site | 2/5 | 1/5 | Shared module |
| Inserter | 1/3 | 4/5 | Shared by belt. Little gain by train |
| Steel plate | 1/5 | 1/5 | Near smelting |
| Ore to plate | 1 | 1/2 | No belt gain. Halves train loads |

Belts carry items, while wagons carry stacks. Use the column that matches the link. Productivity raises the output side, so recalculate with the chosen modules.

**Practical grouping for v0.1**

1. Join a stage to its consumer if it makes more items than it uses, or if it has only one consumer.
2. Keep a fluid stage and its solid-item consumers in one district. Fluids cross only as declared boundary supply.
3. Treat a compact item with two or more consumers as a candidate shared module.
4. Build only three candidates: all shared, all on site, and the mix from rules 1 to 3. Check and score each one.
5. Split any module whose inlet or outlet needs more than one belt (900 items/min).

Call the result the best of the candidates checked, not the optimum.

## Scoring

Meet every target, protection and capacity rule first. Then score the feasible candidates, lower being better:

`0.20 C/C₀ + 0.35 L/L₀ + 0.15 S/S₀ + 0.30 H`

| Term | Meaning | Avoid |
|---|---|---|
| C | New construction units, as in the current model | Charging for reused assets |
| L | Item-tiles/min over every leg, counted once | The current model already includes smelter outlet to map reference. Replace that leg with the real district distance |
| S | New tiles used or reserved, including spare slots | Treating reservations as free |
| H | Unmet share of requested headroom, 0 to 1 | Rewarding headroom beyond the request |

- **Use fixed references.** Calculate C₀, L₀ and S₀ once from the all-shared, no-reuse plan for the same request, and save them with the result. Scaling between the best and worst candidate lets a poor extra option swap the top two. The scenario file has a worked case.
- **Explain the weights correctly.** A 35% weight means that a logistics change of 1% of the reference moves the score by 0.0035. It does not mean logistics decides 35% of the result.
- **Show close calls.** Report each term, and say when moving one weight by five points changes the winner.
- **Keep the preference order simple.** Reuse already lowers C. Use reuse, expand, construct only to break near-ties. Leave redevelopment out of automatic selection and offer it separately for approval.
- **Do not mix scores.** Keep the existing smelter score inside smelter selection and this one between districts.

## Headroom

Measure spare room as `capacity ÷ load − 1` for each stage and link. Report the lowest value, because an average hides the bottleneck.

- **Production:** counts surplus left after rounding. S5 ends with 1/35 (2.9%) even though iron smelting has 5/7.
- **Space:** counts only reserved slots that pass the terrain and protection checks.
- **Logistics:** counts free belt and port capacity. Train capacity is unknown in GFOE today, so report it as unknown.

H is `1 − min(1, lowest known headroom ÷ requested headroom)`. A reserved slot can count towards production growth only when its belts and inputs can also grow. The current one-spare-per-bank rule is a workable default.

## Railway and smelter interfaces

- **Smelter catalog 0 makes iron and copper plates only,** at 900/min per module and four modules per ore. Steel (S2b, S4) and stone brick have no module, so report them as unmet interfaces. Forty-eight stone furnaces could smelt 900 bricks/min, but one inlet belt of stone supports only 450.
- **Rail is evidence of a route, not a rate.** Capacity and verified delivery are `None`. A plan can be "feasible in the model" and must keep those fields empty.
- **Components matter.** Do not supply a district from a station in another disconnected rail component, and carry blocked services through as unmet dependencies.
- **Reuse the identity checks.** Store the dataset and fixture digest, and reject a prior plan from another capture.
- **Keep map conventions.** Use half-open tile boxes, the 512 × 512 window and the default cliff protection.

## When a plan cannot be made

| Case | v0.1 behavior |
|---|---|
| Limit too low | Report `feasible: false`, each shortfall and the binding limit. S6 needs 825 iron ore/min with 600 available |
| Several recipes for an item | Use a listed default and show it, or ask. Space Age adds a second gear recipe |
| Loop (kovarex, coal liquefaction) | Detect it and refuse by name |
| Byproducts (advanced oil) | Refuse unless every extra output has a declared use. Never drop it, because a full tank stops the refinery |
| Unknown item, recipe or machine category | Refuse by name. Never treat it as free supply |
| Unscanned or out-of-window land | Block it and report "unknown", apart from "occupied" |
| Search limit reached | Say the search stopped. Do not call the target impossible |

## Reference scenarios

All use base 2.1.23 recipes, normal quality and rates per minute. Unless stated, they use assembling machine 2, chemical plants and stone furnaces without modules. "Machines" excludes furnaces.

| Scenario | Iron / copper ore | Machines | Modules iron / copper | Checks |
|---|---:|---:|---:|---|
| S1 · 900 circuits | 900 / 1,350 | 25 | 1 / 2 | 10 circuit and 15 cable machines |
| S1b · same, with productivity | 642.86 / 688.78 | 23 | 1 / 1 | Module speed penalty and bonus |
| S2 · 90 logistic science | 495 / 135 | 19 | 1 / 1 | Two-stage gears, two belts per craft |
| S2b · 45 chemical science | 540 / 337.5 | 42 | 1 / 1 | Steel, 1,687.5 petroleum gas, 146.88 total coal |
| S3 · 90 automation, 90 logistic, 60 circuits, 60 belts | 825 / 315 | 32 | 1 / 1 | Shared gears (255), circuits (150) and belts (150) |
| S4 · construction mall, seven items | 1,185 / 190 | 18 | 2 / 1 | Products used inside other products, 60 steel |
| S5 · 450 more circuits, partly committed factory | +450 / +675 | +8 | +1 / +1 | 2 circuit and 6 cable machines added |
| S6 · S3 with 600 iron ore | 600 available | n/a | n/a | Infeasible. Uniform scale 8/11 |

The file also has 13 invariants, 13 expected edge-case outcomes, the values that common mistakes produce, the haul ratios and the scoring checks. Read numbers with `Fraction(str(x))` and compare them exactly. Map its field names to the implementation's own.

**How they were checked.** Recipes were matched automatically to the official game data at tag 2.1.23. Each material plan was calculated by graph expansion and by solving the linear equations, and compared with hand-worked values. The finished file was rechecked from its own contents. Nothing was tested in Factorio, and S5's existing factory is invented.

## Scope for v0.1

**Essential**

1. Exact fractions, one balance per item, and rounding once per pool
2. One explicit recipe and machine per item, with category and productivity checks
3. Several targets with shared intermediates (S3) and mall chains (S4)
4. The four capacity states, with unknown treated as unavailable
5. Separate iron and copper demand passed to `layouts()` and `allocate()`
6. Land checks that include banks, spares and connector belts
7. Three grouping candidates, fixed scoring references and a score breakdown
8. Clear refusals and shortfalls, with redevelopment never chosen automatically
9. Tests for S1 to S6 and the invariants

**Can wait**

- Loops, oil cracking and automatic recipe choice
- Beacons, quality, research bonuses and planets beyond Nauvis
- Steel and brick smelter modules
- Splitting one recipe across many districts, or a mixed-integer solver
- Train throughput and burst demand for malls
- Automatic detection of existing recipes and commitments

## Decisions for Harry

1. **Is a target additional or a factory total?** The current solver treats it as a total. This review assumes additional. I suggest requiring the request to say which.
2. **What gives way when targets cannot all be met?** S6 scales everything equally. I suggest that as the default, with an optional player priority order.
3. **How much headroom is requested by default?** The architecture gives a 30% weight but no amount. I suggest 25%, plus one reserved slot per module. This is a judgment, not a measured value.

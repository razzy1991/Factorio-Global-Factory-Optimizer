# GFOE research checkpoint

Paused for Harry's review on 2026-12-28. The input adapter and a partial production and placement model run offline. No solver comparison has run. There is no evidence yet that coordinating the districts improves the result.

## Workspace and sources

The global optimizer checkout started at `8a47b0a` with a tracked README and local copies of [MASTER.md](MASTER.md) and [FACTORY_MASTER_PLAN.md](FACTORY_MASTER_PLAN.md). Both copies initially matched the neighboring railway checkout. The railway checkout at `a0bb3fb` also contains local captures and a standalone smelter project outside its tracked release. Keep those inputs local.

The read-only review covered the railway checkout's AGENTS, handoff, station architecture and operations specifications, physical worker and signal code, Construction v1 export, Bridge and map exporter, catalog, and both smelter planners.

- The railway README and build chain reach v0.15.2. AGENTS still names v0.12.1. The separate station specification exists locally. Preserve its five ownership classes and assisted approval rules. Stage 10B.1 has standalone authority checks. The experimental model implements only fixed occupancy and owner-specific spare space.
- `src/worker152.js` tries paired through approaches and rolls back failures. `src/app121.js` keeps approved expansion strategic. `src/export141.js` separates component export from approval. In all nine preview routes, top-level `stationConnections` says `unresolved`, while `result.stationConnections` says `connected`. The adapter checks the latter alongside `result.status`. It does not rerun geometry or certify service.
- The local Smelter Optimizer v0.2.0 in `Factorio Smelter Optimizer/districts.js` adds demand sizing, port scoring and reserved spare modules beyond the integrated v0.14.0 placement tool. The experiment uses catalog design 0 and the same two-tile gap. It does not export blueprints.
- Format 2 includes occupied boxes, stocks, ghosts and rail data. It lacks a reliable production and utilization ledger. The developed map contains 433 furnaces. None gets automatic credit for spare capacity. The Bridge can place partial groups of ghosts on a disposable copy. GFOE never invokes it.

## Saved work

[extract.py](experimental/gfoe/extract.py) checks the dataset against the raw map SHA-256, joins replay patch coordinates to ore amounts, verifies station port positions, and records input hashes. Each fixture contains a 512 × 512 tile window around world origin. Unknown cells stay blocked. The model protects existing infrastructure, ghosts, terrain and the hypothetical railway proposal. The mask also excludes tree cells and rocks as a conservative smelter screen. It makes no change to railway clearance policy.

| Fixture | Seed | Tick | Structures | Existing rails | Ghosts | Free tiles after terrain | After factory | After proposed railway |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [user](experimental/gfoe/data/user.json) | 2538765433 | 17738166 | 18,342 | 698 | 215 | 175,069 | 128,577 | 112,202 |
| [imported](experimental/gfoe/data/imported.json) | 2079941852 | 72001 | 45 | 0 | 0 | 166,988 | 166,988 | 141,525 |

Counts of entities cover each full capture. Tile counts cover the window only. The two proposed railway networks have two and three components respectively. Treat the ports as conditional supply points. All costs and rates remain estimates.

[model.py](experimental/gfoe/model.py) expresses the target in automation science packs per minute. One gear consumes two iron plates. Each pack uses one gear and one copper plate. The ratios follow the local 2.1.23 base recipes. [Wube recipe definitions](https://github.com/wube/factorio-data/blob/master/base/prototypes/recipe.lua)

The model screens four rotations of 11 × 55 tile modules on an eight-tile grid. It caps supply by assumed feed, ore stock over the planning horizon, four assumed output lines per material and an external coal allowance. Allocation takes the cheapest available sources first for a shared unloading point. Distance uses straight-line estimates upstream and Manhattan distance downstream. No belt path, train capacity, power network or science assembly site has been validated.

## Focused check

An in-memory Python 3.11.1 check passed on both fixtures. At 720 automation packs/min over 120 minutes, the model requested 1,440 iron ore/min and 720 copper ore/min. It returned 32 shortlisted rows per material on each map. Both maps had at least one non-overlapping pair of two iron modules and one copper module. The lock validator rejected an intentionally overlapping pair on each map. These checks cover arithmetic and footprint screening only.

Run this check in PowerShell from the global optimizer root. It needs only the Python standard library and the two saved fixtures.

```powershell
@'
from experimental.gfoe.model import ORES, RATIO, LINE, World, Request, locks, limits
from experimental.gfoe.model import allocate, layouts, ceildiv, overlaps, validate_locks
for name in ("user", "imported"):
    w, req = World(name), Request()
    options = []
    for ore in ORES:
        demand = req.spm * RATIO[ore]
        flows, cost = allocate(w, req, ore, demand)
        assert sum(flows.values()) == demand and cost > 0
        rows = list(layouts(w, req, locks(w), ore, demand))
        assert len(rows) == 32
        assert all(w.clear(b.box) and b.built == ceildiv(demand, LINE) for b, in rows)
        options.append(rows)
    pair = next(dict(zip(ORES, (i, c))) for i in options[0] for c in options[1]
                if not overlaps(i[0].box, c[0].box))
    validate_locks(w, pair)
    try:
        validate_locks(w, {ore: options[1][0] for ore in ORES})
    except ValueError as e:
        assert str(e) == "Overlapping banks"
    else:
        raise AssertionError("overlap accepted")
    print(name, limits(w, req))
'@ | python -B -
```

To regenerate the fixtures, use the original local railway checkout with its ignored captures. Choose a new output directory. The extractor refuses to overwrite files.

```powershell
python -B -m experimental.gfoe.extract '..\Factorio Railway Optimizer\Factorio Railway Optimizer' .\replay-check
```

## Resume point

1. Add a shared evaluator for material balance, new construction, transport, budget, prior locks and spare capacity. The current `Request` includes budget and preference fields that no solver enforces yet. Add gear and pack machine counts. Validate each candidate before comparing costs.
2. Compare iron-first selection, coordinated repair of competing choices, and complete enumeration over identical finite shortlists. Maximize feasible rate first. Compare normalized costs at equal output. An exhaustive result certifies only the chosen candidates. Keep route search limits distinct from proved infeasibility.
3. Add a planning CLI, prior-proposal output and same-snapshot expansion replay. Check dataset mismatch, depletion, capacity shortfalls, ownership, ties and budget limits. Run representative benchmarks, record machine-readable outcomes and time input preparation separately.
4. Write `GFOE_ARCHITECTURE.md`, `GFOE_MATHEMATICAL_MODEL.md`, `GFOE_RESEARCH_REPORT.md` and `GFOE_ROADMAP.md`. Replace the temporary MASTER link with the findings. Stop for review before production integration.

Initial references for the solver study include [minimum-cost flow](https://developers.google.com/optimization/flow/mincostflow), [CP-SAT statuses](https://developers.google.com/optimization/cp/cp_solver), [logic-based decomposition](https://johnhooker.tepper.cmu.edu/planning2.pdf) and [objective priorities](https://docs.gurobi.com/projects/optimizer/en/current/features/multiobjective.html). No solver libraries were installed.

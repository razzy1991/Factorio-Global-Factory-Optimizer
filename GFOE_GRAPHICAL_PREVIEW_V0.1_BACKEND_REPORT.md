# Graphical Preview 0.1 backend

[Draft PR #11](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/11)
starts at `0467ca7`, including merged PRs #8 and #10. Before this change, the two
planners ran separately. The backend now accepts an original map export and a
v0.1 request, audits district accounting and proposes estimated sites for review.
Claude Code owns the frontend separately.

## Run

From the repository root with Python 3.11 and no additional packages, run

```powershell
python -B -m experimental.gfoe.api
```

The default address is `http://127.0.0.1:8765`. Use `--port` to change the port.
See [API.md](experimental/gfoe/API.md) for the shared types and a small example.
With the server running, this PowerShell check uses only the public example.

```powershell
$base = 'http://127.0.0.1:8765/api'
Invoke-RestMethod "$base/health"
$example = ((Get-Content -Raw experimental/gfoe/API.md) -split '```json')[1].Split([char]96)[0]
Invoke-RestMethod "$base/plan" -Method Post -ContentType application/json -Body $example
```

To inspect the checked-in infeasible case without the server, run

```powershell
python -B -m experimental.districts experimental/gfoe/production_plan.json --json
```

## What the results mean

- The adapter uses requested production and exact operating output divided by
  per-machine capacity. It splits inputs proportionally between idle and new output.
  The existing 20 circuits/min in the example still consume 20 plates and 60 cable/min.
  v0.1 supplies no idle machine counts, locations, empty slots or stack sizes.
  Reuse is reported in rates. Machine sizes are estimated from the selected base
  machine. Headroom follows the production request. A pooled machine cap can
  prevent a distributed choice if local rounding would exceed the cap.
- The district audit checks shares, machines, growth, interfaces, balances and
  reported shortages. The checked-in request still achieves 28 of 60 packs/min
  of each science type. The raw deficits are 170 iron and 80 copper ore/min.
  HTTP 422 preserves the full result and the standard error object.
- The scanner starts with unknown terrain closed and opens generated coverage
  only with water data. The existing replay mask now also supports export bounds.
  Obstacles are rounded outwards. The default excludes cliffs, reserves,
  infrastructure, ore, water, enemies and earlier estimates. See API.md for the
  reservation sources. Trees and rocks incur clearing cost.
- Larger footprints go first. Intersections of tile rows find legal origins for
  each entire rectangle. A deterministic sample favors declared reuse sites, then
  expansion sites, then new land. The approved 20/35/15/30 weights rank clearance,
  proximity to linked supply or districts, compactness and surrounding free space.
  The search is greedy. A partial result cannot establish impossibility or optimality.
  No redevelopment, routing, construction export, save edits or optimizer edits.

## Verification at `ceb2b1d`

The local HTTP smoke test sent each private Format 2 capture through the running
service, first with the checked-in request and then with raw limits of 500 iron
and 200 copper ore/min and no machine caps. The second request retained the
same targets, headroom, installed capacity and commitments. Times are single
loopback measurements in seconds including JSON handling.

| Capture | Map HTTP 200 | Original HTTP 422 | Feasible HTTP 200 | Estimated sites on feasible plan |
|---|---:|---:|---:|---:|
| Developed | 0.88 | 0.96 | 0.97 | 4/4 |
| Lightly built | 0.23 | 0.29 | 0.32 | 4/4 |

The fixture tests independently checked every placement against the original
obstacles, generated chunks, bounds and other estimates. Zero protected overlaps.
A one-chunk circuit request retained one placed and two unplaced districts.
100 small seeded masks matched exhaustive tile checks. A separate seed-31 run
of 300 requests matched production feasibility and raw shortages in every audit.

```powershell
python -B -m unittest -v experimental.districts.test_adapter experimental.gfoe.test_preview experimental.gfoe.test_api
$tests = Get-Content .github/workflows/tests.yml | ForEach-Object { $_.Trim() } | Where-Object { $_ -like 'experimental.*.test_*' }
python -B -m unittest -v $tests
```

- All 21 focused tests passed. The [workflow](.github/workflows/tests.yml) now
  includes the original district tests plus all three integration test modules.
- Without private inputs, 88 passed and 14 explicitly skipped in 6.27 s.
  With private inputs, all 102 passed in 19.46 s. See [TASKS.md](TASKS.md)
  for the private capture locations.
- The original local full run failed the pre-existing Smelter release pin because
  the sibling checkout has CRLF endings. For the successful run, a temporary
  test tree contained copies of the same sources, fixtures and offline releases.
  Only the temporary Smelter v0.2.0 HTML copy was converted to LF, reproducing
  the exact SHA-256 required by `physical.cjs`. The original files and pin are
  unchanged. Running the full suite against that CRLF checkout still hits the pin.
- Legacy coarse water cells were exercised synthetically. Neither frontend
  integration nor Factorio construction, routing, delivery or sustained operation
  has been verified. Stop for Harry's review.

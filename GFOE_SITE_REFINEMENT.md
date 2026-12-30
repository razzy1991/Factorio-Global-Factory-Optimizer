# Site refinement and rotation · Architecture V2 Step 3a

[Draft PR #20](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/20) compares `6f182ba4dac0463cb01c4b01ceaed8aa21c4c1a8` (merged #19, including #18) with `e55f11a`. All three [Step 3a targets](GFOE_OVERHAUL_ROADMAP.md) pass. The two private previews trade higher haul for the selected layouts. Review those results before proceeding.

## Placement and preview

The planner tests the full estimated rectangle, including growth space, in both orientations. It takes the first tier with a legal fit across both shapes, in reuse, expansion, open-land order. Each eligible ore center gets an exact nearest legal candidate. The search scans every legal row and checks the nearest set bit on each side of the projected center. For unmarked banks without a located customer the selected supply cluster sets the ten-tile proximity limit, subject to player reuse. The independent gate checks all suitable patches and both rotations with other sites fixed.

The existing weighted cost ranks sampled edges and anchors. Up to four starts per orientation descend through legal neighbors, including diagonals, for at most 32 steps each. Equal scores prefer 0°, then y and x. One existing replay can shorten located haul while keeping all placed districts and their preferred tiers. A square needs only one search. The search can miss better sites. It uses the existing map diagonal and does not retry pairs.

The [API](experimental/gfoe/API.md) reports `orientation` in degrees for placed rectangles. The canonical estimate stays fixed. The map and inspector show the same dimensions and angle. Chrome imported synthetic maps, requested 900 iron plates/min with zero headroom, generated the plans and selected the bank. Loopback HTTP timed out, so a browser test harness served the actual GUI files and sent the browser requests to the local Python `api.dispatch` function. Health, map and plan returned 200. The screenshots show the live rendered responses. Direct browser-to-server transport remains unverified here.

- [Turned](experimental/gui/screenshots/turned.png) · 0/1 → 1/1. The 39×19 estimate fits the 25×84 strip at 90° as 19×39, top left (−9, −27).
- [Sampling](experimental/gui/screenshots/sampling.png) · 39×19 at 0°, top left (−20, −42). The bank leaves eight tiles between it and the ore.

| Sampling map | Baseline score gap | Step 3a gap | Selected cost and probe optimum |
|---|---:|---:|---:|
| 256² | 6.15% | 0.00% | 0.0448900193 |
| 1024² | 12.30% | 0.00% | 0.0112225048 |
| 4096² | 86.14% | 0.00% | 0.0028056262 |

The [probe](experimental/gfoe/engineering/probe.py) enumerates the near-ore window for the selected shape. These are single-site cost gaps, with no claim of global optimality. The maximum distance above the nearest legal ore-side center fell from 11.998 to 8.029 tiles on `separate` and `competing`, 10.998 to 7.999 on `stock`, and 11.998 to 7.999 on `forest`. All four now meet the ten-tile mark.

## Equal-output comparison

The [approved references](GFOE_ARCHITECTURE_V2.md#approved-haul-references) retain their original dimensions and coordinates. Fixed comparisons explicitly restore the unturned geometry so live rotation cannot change the reference. The nine known verdicts hold. Haul is rounded item-tiles/min, with unrounded comparisons at 125% per case. The scorer supplies the same receivers and existing ports as before.

| Case | Baseline | Step 3a | Result |
|---|---:|---:|---|
| separate | 65,706 | 58,535 | Pass |
| competing | 65,706 | 58,535 | Pass |
| stock | 31,953 | 29,253 | Pass |
| forest | 32,853 | 29,253 | Pass |
| distributed | 376,507 | 361,227 | Pass |
| central | 306,006 | 306,006 | Pass |
| protected | 92,757 | 89,352 | Pass |
| circuits | 74,779 | 71,629 | **Over 59,539** |
| mall | 33,093 | 30,240 | Pass |
| science | 84,621 | 75,300 | Pass |
| established | 69,194 | 60,397 | Pass |
| expansion | 105,089 | 88,175 | Pass |

Haul passes rise from 8/12 to 11/12. All placement marks rise from 4/12 to 11/12. Both `central` banks turn, improving the unrounded result by 0.51 without changing the approved comparator. All 28 sites are clear of protection and each other, all 22 new ore links are correct, and both reuse cases retain 225/225 idle plates/min. Production and district outputs match the baseline on all 12 cases and both private maps. Adjacent copy room stays at 27/28 overall, with `protected` dropping from 3/3 to 2/3 and `expansion` rising from 2/3 to 3/3.

The circuit chain follows the mines 600 tiles east exactly and falls from 80,179 to 71,702. With the receiver fixed at (100, 150), the shifted chain falls from 133,052 to 78,342 and the separate final leg rises from 60,325 to 87,807. Both explicitly marked receiver cases meet their limits.

## Runtime and private checks

Five calls per case on the same host, timing `integrated_plan` with inputs already loaded. The 60 synthetic calls went from 38.71 to 65.47 ms median and 69.63 to 215.80 ms inclusive p95. The full engineering `run` took 0.787 → 1.510 s. These are local observations, excluding browser time.

| Local capture | Mapped haul | Adjacent copy room | Median ms |
|---|---:|---:|---:|
| Developed | 68,600 → 82,685 (+20.5%) | 2/4 → 4/4 | 778 → 1,159 |
| Lightly built | 90,890 → 94,412 (+3.9%) | 4/4 → 4/4 | 304 → 572 |

Both complete 4/4 with zero overlaps and both ore links correct. The developed map's ore legs account for most of the increase, 19,916 → 32,871. The lightly built increase is mostly between districts, 42,728 → 45,704. The weighted score rewards clear surrounding land as well as shorter trips. The private comparisons include only mapped links and have no approved haul ceiling. Only aggregate results are published.

## Checks and limits

Run from the repository root.

```sh
python -B -m experimental.gfoe.engineering.run
python -B -m experimental.gfoe.engineering.probe
python -B -m experimental.gfoe.engineering.gates
node --test experimental/gui/tests/*.test.mjs
```

The [workflow](.github/workflows/tests.yml) GFOE and district modules passed 132 Python tests with no skips, including both private previews. The six physical tests used a temporary copy of the local inputs with the pinned Smelter release converted from CRLF to LF and verified against the existing SHA-256. The original file failed the byte check. GUI tests passed 102/102. `git diff --check` passed.

`chambers` remains 1/2 without guidance and 2/2 with it. Seven objectives remain unsupported. Seven of 12 cases still exceed eight tiles of movement at +50% demand, with a different mix of failures. The grove padding and tree probes pass, while padding `protected` to 4096² moves a center 23.85 tiles. Covered and water-ringed ore remain eligible. The one-minute probe retains the nine-million-unit source. These are estimates of legal rectangles and straight-line haul. Belt routes, mining rates, imported builds and sustained delivery remain unverified in Factorio.

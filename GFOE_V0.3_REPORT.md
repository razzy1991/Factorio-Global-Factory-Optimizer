# GFOE v0.3 · Physical material distribution

The restricted developed layout connected two iron inlets and one copper inlet simultaneously. The default developed searches each connected one iron and one copper inlet after moving the iron bank. All connectors are review-only proposals. Verified delivery and sustained SPM remain unknown.

## Results

First run on the pinned local fixtures with default cliff protection. Times include input checks, railway audit, fitting and routing. Build estimates count incremental units. Haul is in item-tiles/min. The middle cost column uses the v0.2 formula on the selected transfer layout, which can differ from the first fitted layout.

| Case | Checked / active | Belt tiles | Local SPM | Build first / selected / revised | Haul selected / revised | Pairs / trials / states | Seconds |
|---|---:|---|---:|---|---|---|---:|
| Developed 720 | 2/3 | 592, 79 | 450 | 1641 / 1721 / 2205 | 841320 / 1188360 | 21 / 9 / 250000 | 4.47 |
| Developed 900 | 2/3 | 92, 592 | 450 | 1663 / 1743 / 2227 | 1057500 / 1493100 | 21 / 9 / 250000 | 4.91 |
| Restricted 900 | 3/3 | 623, 72, 68 | 900 | 1671 / 1671 / 2164 | 992700 / 1436400 | 5 / 1 / 105954 | 4.07 |
| Lightly built 720 | 1/3 | 103 | 0 | 1831 / 1831 / 1820 | 1238400 / 1230480 | 1 / 1 / 250000 | 3.76 |
| Lightly built 900 | 1/3 | 103 | 0 | 1853 / 1853 / 1842 | 1548000 / 1538100 | 1 / 1 / 250000 | 3.70 |

Nine of 15 active inlets connected. The four default searches reached the state limit. The developed 720 incumbent had no surface walk to its second iron inlet under that trial's reservations. At 900 the remaining iron approach conflicted. Both lightly built searches retained copper before exhausting the budget on iron. These outcomes leave other layouts open.

The developed first fit yielded one iron connector. Scoped feedback skipped 65 and 58 pairs containing previously rejected banks at 720 and 900 respectively. Each run skipped 92 assignment orders with known failed combinations and reused seven checked paths. The restricted run rejected four pairs before connecting all three. The earlier 597-step copper walk omitted station seams, directions and simultaneous reservations.

## Evidence and limits

The optional transfer review binds allocated services to distinct wagon belts and checked catalog inlets. It separates the capture mask from owner clearances, checks straight approaches against equipment and locks, and reserves paths during each trial. A separate replay checks directions, adjacency, neighboring feeds, exclusive cells, revision and assigned flow. A changed layout requires revalidation. Installed modules without a checked inlet entity remain unresolved.

The coordinator tries distance-ranked assignments and reverse orders within the same modeled rate, retaining the strongest checked subset. It stops at the first complete layout or the configured limits. The revised estimate replaces connected hub legs with actual belt counts and flow-weighted lengths, keeps estimates for missing legs and checks the hard budget. The shortlist and sequential A* can miss better combinations.

Local SPM assumes nominal belt flow, available ore and all other inputs. The developed selected circuits clear but uranium service 81 still hits 12 rail pieces. Lightly built services 8 and 27 hit seven and one respectively. No train capacity or concurrent operation was measured. Mining, coal, power, downstream distribution and assembly remain open. No player approval or deployment was issued.

## Reproduction

Use Python 3.11, Node 22, the pinned sibling releases and private v0.2 inputs described in [the previous report](GFOE_V0.2_REPORT.md). Keep generated JSON and SVGs local. Use fresh output names.

```powershell
python -B -m unittest experimental.gfoe.test_transfer experimental.gfoe.test_integration experimental.gfoe.test_gfoe
python -B -m experimental.gfoe.replay_v03 --out local-v03
python -B -m experimental.gfoe.integrate user --spm 900 --area 0 50 90 138 --transfer --out review.json --overlay routes.svg
```

All 19 tests passed. Seven scenarios reproduced twice with identical decisions apart from timings. The one-pair restricted run preserved copper-only export. A 92-state run kept one checked 88-tile iron belt. The five main cases retained 1,044 smelter entities each. The JSON contains the original model and a separate transfer incumbent with its matching partial export. Tile triples use world coordinates and Factorio directions. Defaults are 32 sites, 64 physical attempts, 64 assignment trials and 250,000 expanded states.

**Next review** — compare a single underground crossing against the same blocked iron approach and the long copper detour. A crossing could relieve local contention. The current evidence cannot establish a shortcut through protected terrain or resolve blocked rail services.

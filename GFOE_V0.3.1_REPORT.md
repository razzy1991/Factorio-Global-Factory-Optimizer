# GFOE v0.3.1 · Belt connectivity and construction export

Mixed routing connected **11 of 15** active inlets, up from nine on surface belts. Both developed defaults gained the second iron feed. Restricted copper stayed at 623 tiles. Two searches exhausted the state budget, down from four.

## Same fixtures and default cliff protection

Each connection exports one group. Lengths include buried travel. Entity counts exclude 1,044 smelter entities per case. Costs show connector units and revised plan units with estimates for missing legs. Work counts physical attempts, assignment trials and expanded states. Seconds sum first-run input, rail and coordination timings through search, excluding final serialization. An asterisk marks exhaustion.

| Case | Mode | Groups / active | Conditional SPM | Lengths | Surface + pairs | Entities | Units / plan | Work | Seconds |
|---|---|---:|---:|---|---|---:|---|---|---:|
| Developed 720 | Surface | 2/3 | 450 | 592, 79 | 671 + 0 | 671 | 671 / 2205 | 21 / 9 / 250000* | 3.41 |
| Developed 720 | Mixed | 3/3 | 720 | 592, 79, 115 | 780 + 1 | 782 | 788 / 2222 | 21 / 7 / 31538 | 3.15 |
| Developed 900 | Surface | 2/3 | 450 | 92, 592 | 684 + 0 | 684 | 684 / 2227 | 21 / 9 / 250000* | 3.17 |
| Developed 900 | Mixed | 3/3 | 900 | 592, 79, 115 | 780 + 1 | 782 | 788 / 2244 | 21 / 7 / 31538 | 3.28 |
| Restricted 900 | Surface | 3/3 | 900 | 623, 72, 68 | 763 + 0 | 763 | 763 / 2164 | 5 / 1 / 105954 | 3.27 |
| Restricted 900 | Mixed | 3/3 | 900 | 623, 72, 68 | 763 + 0 | 763 | 763 / 2164 | 5 / 1 / 33409 | 2.59 |
| Lightly built 720 | Surface | 1/3 | 0 | 103 | 103 + 0 | 103 | 103 / 1820 | 1 / 1 / 250000* | 2.74 |
| Lightly built 720 | Mixed | 1/3 | 0 | 103 | 103 + 0 | 103 | 103 / 1820 | 1 / 7 / 250000* | 4.63 |
| Lightly built 900 | Surface | 1/3 | 0 | 103 | 103 + 0 | 103 | 103 / 1842 | 1 / 1 / 250000* | 3.38 |
| Lightly built 900 | Mixed | 1/3 | 0 | 103 | 103 + 0 | 103 | 103 / 1842 | 1 / 7 / 250000* | 4.64 |

## Findings

- Developed iron crosses beneath copper with one maximum-span pair after reassignment. Restricted copper exits east of its station with destination access to the west. Station reservations and rail exclusions block the direct return. The route goes around the southeastern loading site. A five-tile span cannot cross those continuous exclusions.
- Surface A* repeatedly expands different headings on long detours. Mixed A* retains one ordinary arrival per tile and separate forced straight arrivals, caches tile checks and considers jumps across obstructions only. Manhattan distance remains a lower bound. This pruning can miss a useful heading. Distance ordering, reverse trials and revalidated paths remain. The coordinator skips identical timed-out walks within a fit and stops at first full fit. Optimality is unknown.
- Lightly built iron searches spread into large open areas from the inlets. A relaxed clearance check found wagon exits 2 and 3 enclosed. A 45,000-state walk limit freed trials for other wagons, but checking spans increased runtime. Remaining failures are inconclusive. Both selected rail services still hit cliffs. Developed ore circuits clear while uranium service 81 remains blocked.
- Only ordinary belts at nominal 900 items/min are supported. The [base prototype](https://raw.githubusercontent.com/wube/factorio-data/master/base/prototypes/entity/transport-belts.lua) allows five tiles between centers. Buried spans can cross surface belts and their clearance. Other capture protections, station reservations, approaches and expansion locks remain. Replay checks straight seams, alignment, reach, collisions, existing mouth proximity and overlapping same-axis pairs. One surface belt costs one planning unit and a pair costs eight by assumption. Haul uses physical length times assigned flow.

## Reproduce locally

Use [pinned inputs](GFOE_V0.2_REPORT.md) and fresh paths. Defaults are 64 physical attempts, 64 trials and 250,000 states. Tune with --physical-budget, --trials, --states and --walk-states (mixed only).

~~~powershell
python -B -m unittest experimental.gfoe.test_connectors experimental.gfoe.test_transfer experimental.gfoe.test_integration experimental.gfoe.test_gfoe
python -B -m experimental.gfoe.replay_v03 --compare --out review-v031
python -B -m experimental.gfoe.integrate user --spm 900 --underground --out mixed.json --overlay mixed.svg
~~~

Use --transfer alone for surface routing. In transfer.connector_groups each standalone Construction v1 plan has group-local entity IDs, external dependencies, a service reference and a [blueprint string](https://wiki.factorio.com/Blueprint_string_format). Match it to transfer.partial_export for the selected banks. The original smelter-only export remains separate. White dashed spans mark tunnels in local SVGs. Keep previews and plans private.

All 23 tests passed. Ten configurations reproduced twice apart from timing. Decoded positions, directions, roles and IDs matched reviewed entities. Tiny surface and mixed budgets retained one 88-tile export each. One restricted physical attempt retained only the copper smelter. No in-game import, operation or delivery was tested. Conditional SPM assumes nominal flow and all other inputs. No deployment is authorized.

**Recommended next milestone** — verify one exported crossing and both seams on an isolated test surface with explicit approval before testing sustained flow.

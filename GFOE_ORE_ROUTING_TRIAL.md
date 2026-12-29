# GFOE ore routing trial · Claude Code

Both lightly built cases now connect **3 of 3** ore feeds, up from 1, in surface and mixed routing. All five mixed cases connect every feed, 15 of 15 instead of 11. The plates are not solved: the new iron smelters sit in pockets that belts cannot leave under the current railway clearance rule.

Starting commit `b07810a9161ea9fb9f3877b05b7bb76918db99f5`. Default limits: 64 physical attempts, 64 trials, 250,000 states.

## Cause

The proposed railway and its clearance enclose the iron station. A search without a budget found no path from any wagon exit to the selected smelter, and all 32 shortlisted iron sites were cut off in the same way. Wagon exits 2 and 3 open into pockets of 13 tiles. Exit 1 leads only to the ground north and east of the railway, and exit 4 only to the ground west of it. No budget would have connected those sites.

## Change

- After 40,000 states in one walk, `Regions` tests whether the two ends can be joined at all. It ignores headings, reach, belt spacing and smelter footprints, so a closed region is a proof that also holds after smelters move. Every tile visited spends a state. Running out is still reported as running out.
- Sites proven unable to add a feed are skipped before a physical attempt.
- When a gap is proven, `relocate.py` offers the nearest sites inside the pockets that the exits can reach, with one bank per pocket if needed. Installed banks never move. The usual fitter, belt checks, spare footprint, build budget and search window still apply.
- No collision, clearance, station, rail, cliff or expansion rule changed.

## Results

Work counts physical attempts, trials and states. An asterisk marks an exhausted budget. Seconds sum input, rail and coordination time in one run with several cases running at once, so compare them only roughly.

| Case | Mode | Feeds before | Feeds after | Conditional SPM | Lengths | Pairs | Work | Seconds |
|---|---|---:|---:|---:|---|---:|---|---:|
| Developed 720 | Surface | 2/3 | 2/3 | 450 | 592, 79 | 0 | 21 / 9 / 250000* | 4.2 |
| Developed 720 | Mixed | 3/3 | 3/3 | 720 | 592, 79, 115 | 1 | 21 / 7 / 31538 | 3.6 |
| Developed 900 | Surface | 2/3 | 2/3 | 450 | 92, 592 | 0 | 21 / 9 / 250000* | 4.0 |
| Developed 900 | Mixed | 3/3 | 3/3 | 900 | 592, 79, 115 | 1 | 21 / 7 / 31538 | 3.7 |
| Restricted 900 | Surface | 3/3 | 3/3 | 900 | 623, 72, 68 | 0 | 5 / 1 / 126781 | 3.5 |
| Restricted 900 | Mixed | 3/3 | 3/3 | 900 | 623, 72, 68 | 0 | 5 / 1 / 33409 | 3.6 |
| Lightly built 720 | Surface | 1/3 | 3/3 | 720 | 64, 45, 103 | 0 | 3 / 6 / 145822 | 2.6 |
| Lightly built 720 | Mixed | 1/3 | 3/3 | 720 | 64, 45, 103 | 0 | 3 / 6 / 145627 | 3.1 |
| Lightly built 900 | Surface | 1/3 | 3/3 | 900 | 64, 45, 103 | 0 | 3 / 6 / 145822 | 2.5 |
| Lightly built 900 | Mixed | 1/3 | 3/3 | 900 | 64, 45, 103 | 0 | 3 / 6 / 145627 | 3.0 |

## Known limits

- **Plates cannot be brought together by belt yet.** On the lightly built map all three smelter banks have outlets proven apart from each other. `plate_outlets_apart` reports this. The old site had the opposite problem: ore could not get in. Conditional SPM assumes the plates are delivered.
- Splitting iron into two banks also splits its coal and power supply. Neither is routed.
- Both selected lightly built ore services still cross protected cliffs, so no ore delivery is verified. Developed uranium service 81 is still blocked.
- The proof can add states to a long surface search. Restricted surface rose from 105,954 to 126,781. Mixed developed and restricted cases used the same states as before.
- The nearest reachable sites are tried first. No claim is made that they are optimal.
- Not tested in Factorio.

## Checks

All 31 tests passed: the 23 existing tests, unchanged, plus 8 new ones. Every replay case ran twice with identical results apart from timing. The cases ran as separate processes, using the checks in `replay_v03`. Its two lightly built expectations now require three feeds; no other expectation changed.

~~~powershell
python -B -m unittest experimental.gfoe.test_connectors experimental.gfoe.test_transfer experimental.gfoe.test_relocate experimental.gfoe.test_integration experimental.gfoe.test_gfoe
python -B -m experimental.gfoe.replay_v03 --compare --out <new private folder>
~~~

**Suggested next step** — decide how belts may cross the planned railway, for example buried under one track at a time or through a gap left in the plan. That would address both the ore and the plates, and might make split smelters unnecessary.

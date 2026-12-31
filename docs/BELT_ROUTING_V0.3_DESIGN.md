# Belt Routing v0.3 design · Distribution networks

Design only, for Harry's review. Baseline `fb313fc` (merged #38 and #39). No runtime file, contract, fixture or layout was changed.

**In short**

- Two different problems are both reported as missing ports. Large plans contain circuit districts that have no belt ports at all. Mid-size plans have ports, but the router uses each output once and lets other routes block port exits.
- Extending the current router fixes the second problem. In a throwaway trial, 28 districts went from 8,550 to **11,250 of 11,250/min** on fast belts.
- No router can fix the first. It comes from a choice in the district planner, which needs its own small milestone.

**Decisions.** Harry approved v0.3a and v0.3b after #40 merged, both to Claude Code.

**Rechecked against merged #40** (`5ee6abe`). `districts.links`, their order, `ports_required` and `policy.belt` are unchanged. 3C.2 added [`route-invalidation.mjs`](../experimental/gui/src/route-invalidation.mjs), which follows merges when an edit removes a route. v0.3a must make it follow branches too.

## 1. Why ports run out

I re-ran the published benchmark plans with the stand-in banks and grouped the unmet flow by its actual cause. Fast belts:

| Unmet /min | Plan | Reported as | Actual cause | Kind |
|---:|---|---|---|---|
| 900 | 28 districts | Ports | Two copper banks each serve two circuit districts. An output that already feeds a belt is skipped. | Allocation |
| 1,800 | 28 districts | Blocked | Two copper outputs have another route lying across the tile in front of them. The router does not keep unused port exits clear. | Allocation |
| 36,000 | 85 districts | Ports | All 10 circuit districts are estimated rows with **no ports**: 27,000 cable and 9,000 iron. | Physically unavailable |
| 6,750 | 85 districts | Ports | One copper output has to feed several cable entries. | Allocation |
| 4,500 | 85 districts | Blocked | Copper outputs blocked at the exit, as above. | Allocation |

No case came from failing to discover a port that exists. Every port in these layouts was found.

**Why the large plan has no circuit ports.** Up to 6 times the reference targets, cable is made inside each circuit district, which matches the paired layout with one entry each for copper and iron. From 7 times (6,300 circuits/min) the planner moves cable into districts of its own. No layout exists for circuits fed with cable by belt, so those districts become estimates without ports.

The switch is a counting problem. [`Planner.scores`](../experimental/districts/planner.py) charges the shared option for one producer site to extend, but the engine then builds 30 cable districts. At 10 times the reference the shared option ties on machines, needs 45 belts instead of 20 and takes more space. It wins 0.730 to 0.746 on that count alone.

**What this means for the 85-district number**

- Perfect distribution could reach at most 13,500 of 49,500/min, all of it copper into cable. No circuit district would receive anything.
- With cable kept beside circuits, the same targets need 55 districts instead of 85 and 22,500/min between districts instead of 49,500. The current router already connects 17,550 of that.

## 2. Recommended approach

Keep the engine's links as the allocation and extend the router's `connect` step. No new solver.

| Question | Answer |
|---|---|
| One source, several destinations | Yes. Branch from a belt already leaving the output, through a splitter. This mirrors today's merge. |
| Several suppliers, several consumers | Already allocated by `districts.links`. Branching plus merging can build every such link. The router does not reallocate. |
| Parallel chains | Each chain keeps its own entry and limit. One link may feed several entries, such as the two copper lanes of a cable module. |
| Second feed points | Defer. The largest chain needs 1,350/min and a fast entry carries 1,800. It would only help on basic belts, where the existing advice is to use fast. |
| Unequal district rates (3C.1) | Links and port loads already carry each district's own rate. Splitters need a priority, below. |

**Rules**

1. **Keep exits clear.** Hold the first outside tile of every port that has a link, including ore and target links, until its own route uses it. Tunnels may still pass below.
2. **Branch.** A splitter replaces a straight surface tile of a belt leaving the source and the branch starts at its second half. As with merges, both halves and the branch start stay outside districts. The tile behind the second half is held free so nothing feeds in there.
3. **One origin per branch point.** Branch only before the first merge on a belt, and merge only after its last branch. Everything at a splitter then has one source or one sink, so items cannot reach the wrong district.
4. **Shared capacity.** A branch counts on its parent from the port to the splitter, and a merge counts from the splitter to the entry. Planned flow is the smallest of the link's remainder, room at the output and room at the entry. Connected throughput sums links, never segments, so nothing counts twice.
5. **Splitter priority.** Plain splitters share 50/50, which is wrong when districts run at different rates. Example: two banks of 900 serving 1,200 and 600 deliver 1,200 and 450 with plain splitters. So at each branch the side leading to the source's last link, in engine order, gets the leftovers. At each merge the side coming from the sink's last link does. Everything else has priority.

Rule 5 follows from the engine filling links in order. In a simple flow model of 1,500 random unequal cases, plain splitters left 757 short, by up to 562/min. With the rule none were short.

### Trial evidence

I tried rules 1 to 4 on scratch copies of the router, about 50 changed lines in two files. Nothing was kept. No tile overlapped and no belt exceeded its tier. The 85-district figures stopped at the search limit.

| Connected /min, fast belts | v0.2b | Exits kept clear | Branching | Both |
|---|---:|---:|---:|---:|
| Reference, 6 districts (2,250) | 2,250 | 2,250 | 2,250 | **2,250** |
| 28 districts (11,250) | 8,550 | 10,350 | 10,350 | **11,250** |
| Same targets as 85, cable beside circuits, 55 districts (22,500) | 17,550 | 20,250 | 19,800 | **22,500** |
| 85 districts (49,500) | 2,250 | 3,375 | 6,975 | **6,750** |

"Branching" was measured without rule 1. If only internal links hold their exits, the last cell rises to 11,700 and the others stay the same. I still recommend holding ore exits, because otherwise routes cover entries that ore belts will need, as happens at four copper banks in the 28-district plan today.

With both, every circuit district is fully fed in the 28-district plan (5 of 5, up from 2) and in the 55-district
plan (10 of 10, up from 3). On basic belts 28 districts go from 8,100 to 9,000, and all that remains is belt capacity.

## 3. Steps

| Step | Player benefit | Area | Depends on |
|---|---|---|---|
| **v0.3a · Branching and clear exits** | Mid-size factories connect fully | Router | 3C.2 merged |
| **v0.3b · Keep cable beside its circuits** | Large circuit factories get usable ports and 30 fewer districts | District planner | Harry's approval, no overlap with 3C.2's GUI work |
| **v0.3c · Only if measurements call for it** | More links at the search limit, or a layout for belt-fed cable | Router or layouts | Results of a and b |

v0.3a and v0.3b are independent and can merge in either order.

**v0.3b in detail, corrected during implementation.** This design first proposed charging the shared option for every district it would create. That repairs circuits but merges gears into science districts, which have no layout. Red science at 6,300/min would go from full port coverage to 18,900/min without ports. Instead cable now uses the existing rule that keeps a product beside its consumer when that matches a layout, as steel already does. It applies when cable and circuits both use assembling machine 2.

Of 144 single-product plans, the 7 that change all have fewer districts and less flow without ports, with at most 1.4% more machines. The count itself stays as it was. Plans up to 6 times the reference keep the same districts. Larger unlocked plans regenerate differently.

## 4. Changes to components and contracts

| Component | v0.3a change |
|---|---|
| `belt-grid.mjs` | Hold and release port exits. `splitPoints`, the mirror of `mergePoints`. `findPath` accepts several starts, as it already accepts several goals. |
| `belts.mjs` | Third pass in `connect` for outputs in use. Room at the output. Loads for branches. Splitter priorities. Shortfall text for a branch with no room. |
| `belt-view.mjs` | Count branch splitters in the route text. No new controls. |
| Route records, browser only | Optional `from: {route, at, side}` beside today's `join`, and a priority side on splitter entities. |
| API, engine, `policy.belt`, saves, exports, fixtures | None |

District sizes, identities, locks and placement are only read, as in v0.2b.

**Dependency on 3C.2.** All three files are in `experimental/gui/`, which Codex owns in [#40](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/40). v0.3a must wait for that merge and then recheck how 3C.2 clears stale routes after an edit. No 3C.2 output is needed as input. If 3C.2 changes `districts.links`, `ports_required` or link order, revisit rules 4 and 5.

## 5. Acceptance for v0.3a

Measured with the existing stand-in plans, fast belts unless stated.

| Scenario | Target |
|---|---|
| Reference | 2,250 of 2,250. Basic stays 1,800 with 450 belt capacity. |
| 28 districts | 11,250 of 11,250, and 5 of 5 circuit districts fully fed (2 today). Basic at least 9,000. |
| 85 districts | Above 2,250. Report the figure and the 36,000 without ports. Not a target for full connection. |
| One bank to two districts at 450 each | Both connected through one splitter. Replaces today's test that expects 450 and 0. |
| One bank to both copper lanes of a cable module | Both lanes fed |
| Two banks of 900 to districts using 1,200 and 600 | 1,200 and 600 delivered under the splitter priorities |
| 3C.1 circuit districts at 900, 450 and 90/min | Each link carries its own rate, also with half the copper supply |
| No ground for a branch splitter | Unmet flow reported as blocked ground, with no tier advice |
| 250 random maps, `STRESS` for more | Items followed through every splitter. No tile used twice, no belt over capacity, no item at the wrong district, unmet parts add up. |
| Time | Within twice v0.2b in the same run for 6 and 28 districts, with the same search limits |
| Plan before and after routing | Identical |

Also report **fully fed districts**, not only items/min. Feeding cable districts raises the total in the largest plan while no circuit can be made.

## 6. Limitations and deferred features

- Figures use synthetic maps and stand-in banks. The pinned bank catalog, private maps and the game were not tested. The trial had no splitter priorities, and the flow model is not a game simulation.
- The 55-district plan connected fully in one synthetic map, just as the search limit was reached. That does not show large factories will connect in general.
- When supply is short the total stays right, but the first districts in link order fill first. The report's share per district is then an estimate.
- Flow is modeled in whole belts. Lane balance and inserter limits are still ignored.
- Deferred: second feed points, belt balancers, shared main buses, mixed-item lanes, reallocating links by distance, ore and target connections, a circuit layout fed with cable by belt, route export.

## 7. Prompt for v0.3a

```text
Implement GFOE Belt Routing v0.3a: branching and clear port exits.

Do not start until the 3C.2 pull request (#40) is merged into main. Then fetch main, record the
commit, and read AGENTS.md, MASTER.md, TASKS.md, docs/BELT_ROUTING_V0.3_DESIGN.md and the current
belts.mjs, belt-grid.mjs and belt-view.mjs. Recheck that 3C.2 left districts.links, their order,
ports_required and policy.belt unchanged, and how it clears stale routes. Re-run bench-belts.mjs on
the standin.py plans for a fresh baseline. If anything differs from the design, stop and tell Harry.

Create claude/belt-routing-v03a. Claim the task in TASKS.md and open a draft PR before changing code.

Implement rules 1 to 5 of section 2, each with tests first:
1. Hold the first outside tile of every port with a link until its own route uses it.
2. Branch from a belt already leaving an output, through a splitter. Reuse the merge, tunnel and
   search code. Let findPath take several starts.
3. Branch only before the first merge on a belt. Merge only after its last branch.
4. Count each branch on its parent belt back to the port. Cap flow by link, output and entry.
5. Give splitter entities the priority side the design describes.

Commit rule 1 separately and record its benchmark result alone.

Do not change the API, engine, district planner, layouts, fixtures, placement, saves or exports.
No new controls. Keep the search limits, the tier comparison and its advice rules. Do not add
second feed points, balancers, buses, or ore and target routes.

Meet the acceptance table in section 5. Extend the existing item-following test to branches and
check that splitter priorities deliver each link's rate. Run the full GUI tests and the live belt
check. Report connected throughput, fully fed districts, unmet causes, entities and time against the
fresh baseline, and say what was not tested in Factorio. If 28 districts does not reach 11,250,
report why instead of raising search limits.

Update the belt routing section of experimental/gui/README.md, MASTER.md and your TASKS.md row.
Set the status to Review and stop for Codex's review, then Harry.
```

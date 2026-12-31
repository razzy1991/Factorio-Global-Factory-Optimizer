# Tasks - Claude Code and Codex

Who is working on what. MASTER.md records what has been verified; this file records who owns the next change.

## Active

| Task | Owner | Status | Branch | Files or area | Next step |
|---|---|---|---|---|---|
| Manual district management 3C.1 | Codex | Review | codex/manual-district-management-v01 | Engine, production, districts, focused tests and engine API docs | Baseline `4bc9b13` (#37). Code `b3367ff`. [Draft #39](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/39) for independent Claude review then Harry. Unequal rates verified against the contract confirmed on #38. |
| Belt routing v0.2a | Claude Code | Review | codex/belt-routing-v02a | GUI routing (belts, belt-grid, belt-worker, belt-view, app, renderer, schema), module bridges in experimental/gfoe layouts, belt list in the catalog API, tests, their docs | Baseline `01913f6` (merged #36). Code `83b2a39`. Reference connects 1,800 of 2,250/min. [Results and limits](experimental/gui/README.md#belt-routing-v02a). Harry reviews [draft #37](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/37). Splitters and merging are v0.2b and need separate approval. Stop here. |

### Graphical Preview 0.1 backend coordination

[PR #11](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/11) publishes the [0.1 contract](experimental/gfoe/API.md) for Claude before implementation. Use port 8765, exclusive bounds, terrain rectangles, and read the full plan alongside `error` on HTTP 422.

Contract clarification after `a66bb69` for frontend validation. HTTP 400 covers unsupported options and preview limits (64 MiB, 64 million tiles, 10,000 new machines with reserves). The response shapes are unchanged.

Private exports relative to `../Factorio Railway Optimizer/Factorio Railway Optimizer/` (see `experimental/gfoe/extract.py`):
developed `bridge/factory-bridge-v0.15.1/exports/nauvis-2538765433-t17738166-2/map.json`
and lightly built `map.json`. Keep exports and derived map data local.

## Not started

Suggestions only. Harry decides which go ahead and who takes them.

- Import one exported belt crossing in Factorio and check it. Needs Harry's PC.

## How a trial works

For now, Claude Code and Codex each build the same coding task separately, and Harry picks which result to merge. Harry can also give a task to one agent, which then skips to the next section.

1. **Set up.** Harry approves the task and how it will be judged. Both agents start from the same `main` commit, on `claude/<task>` and `codex/<task>`. Each adds its own row to Active, marked Trial, with the starting commit.
2. **Build separately.** Each agent opens its own draft pull request into `main`. Do not read, copy or change the other agent's branch or pull request until Harry has picked. Both may change the same files.
3. **Report the same things.** In the pull request, give the starting commit, the checks run and their results, the agreed measure before and after, what was tested in Factorio, and known limits. Then set the status to Review and stop.
4. **Harry picks.** Harry compares tests passed, how well it works in Factorio and how easy it is to follow, then merges one. Close the other pull request without merging and keep its branch for reference.
5. **Start again from the winner.** Both agents start the next task from the updated `main`, on new branches.

## How to claim and hand over work

1. **Check.** Fetch, then read this file on `main` and look at the open pull requests. An open pull request is a live claim, even if its row has not been merged here yet. In a trial, the other agent's pull request does not block yours.
2. **Claim.** Only take work Harry has approved. Create a branch (`claude/<task>` or `codex/<task>`), add or update your row in Active, push it and open a draft pull request before changing anything else.
3. **Stay in your area.** One agent per branch. Outside a trial, each task has one owner, and if you need files another active task lists, agree the order with Harry first.
4. **Hand over.** Outside a trial, one agent can pass a task to the other. Push everything, set the status to Handover, and write the next step in the row. In the pull request, say what is done, what is not, which checks ran and their results, and any input that exists only on Harry's PC. The next agent changes Owner to itself before continuing on that branch.
5. **Finish.** Update MASTER.md with the verified result, set the status to Review and stop. Only Harry decides what merges into `main`. Remove finished rows in the next pull request.

Status is one of: Working, Handover, Blocked, Review.

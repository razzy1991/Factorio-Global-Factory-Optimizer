# Tasks - Claude Code and Codex

How Claude Code and Codex claim, hand over and finish work. Open pull requests show who is working on what. Checkpoint files in [docs/checkpoints](docs/checkpoints/README.md) record what has been verified.

## Active

Open pull requests are the list of active work: [open pull requests](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pulls). Each pull request's description says who owns it, its status and its next step. Do not add rows here, because every pull request that edits this file conflicts with the others.

Status is one of: Working, Handover, Blocked, Review. Put it at the top of the pull request description.

## Local map exports and the 0.1 contract

[PR #11](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/11) publishes the [0.1 contract](experimental/gfoe/API.md) for Claude before implementation. Use port 8765, exclusive bounds, terrain rectangles, and read the full plan alongside `error` on HTTP 422.

Contract clarification after `a66bb69` for frontend validation. HTTP 400 covers unsupported options and preview limits (64 MiB, 64 million tiles, 10,000 new machines with reserves). The response shapes are unchanged.

Private exports relative to `../Factorio Railway Optimizer/Factorio Railway Optimizer/` (see `experimental/gfoe/extract.py`):
developed `bridge/factory-bridge-v0.15.1/exports/nauvis-2538765433-t17738166-2/map.json`
and lightly built `map.json`. Keep exports and derived map data local.

## Not started

Suggestions only. Harry decides which go ahead and who takes them.

- Import one exported belt crossing in Factorio and check it. Needs Harry's PC.
- Deferred by Harry: Mining Patch Planner research.

## How a trial works

For now, Claude Code and Codex each build the same coding task separately, and Harry picks which result to merge. Harry can also give a task to one agent, which then skips to the next section.

1. **Set up.** Harry approves the task and how it will be judged. Both agents start from the same `main` commit, on `claude/<task>` and `codex/<task>`. Each opens its own draft pull request with Trial in the title and the starting commit in the description.
2. **Build separately.** Each agent works only on its own branch and pull request. Do not read, copy or change the other agent's branch or pull request until Harry has picked. Both may change the same files.
3. **Report the same things.** In the pull request and its checkpoint file, give the starting commit, the checks run and their results, the agreed measure before and after, what was tested in Factorio, and known limits. Then set the status to Review and stop.
4. **Harry picks.** Harry compares tests passed, how well it works in Factorio and how easy it is to follow, then merges one. Close the other pull request without merging and keep its branch for reference.
5. **Start again from the winner.** Both agents start the next task from the updated `main`, on new branches.

## How to claim and hand over work

1. **Check.** Fetch, then read this file on `main` and look at the open pull requests. An open pull request is a live claim. In a trial, the other agent's pull request does not block yours.
2. **Claim.** Only take work Harry has approved. Create a branch (`claude/<task>` or `codex/<task>`), push it and open a draft pull request before changing anything else. Start its description with the owner, Working, the starting commit and the files or area it will change.
3. **Stay in your area.** One agent per branch. Outside a trial, each task has one owner, and if you need files another open pull request lists, agree the order with Harry first.
4. **Hand over.** Outside a trial, one agent can pass a task to the other. Push everything, set the status to Handover in the pull request description, and write the next step there. Also say what is done, what is not, which checks ran and their results, and any input that exists only on Harry's PC. The next agent changes the owner in the description to itself before continuing on that branch.
5. **Finish.** Write the verified result to a new checkpoint file in [docs/checkpoints](docs/checkpoints/README.md), set the status to Review and stop. Do not edit MASTER.md or TASKS.md. Only Harry decides what merges into `main`.


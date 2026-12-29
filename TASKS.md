# Tasks - Claude Code and Codex

Who is working on what. MASTER.md records what has been verified; this file records who owns the next change.

## Active

| Task | Owner | Status | Branch | Files or area | Next step |
|---|---|---|---|---|---|
| Set up the Claude Code and Codex handoff | Claude Code | Review | `claude/project-thread-iz3e8k` | AGENTS.md, CLAUDE.md, TASKS.md, test workflow | Harry reviews the pull request |

## Not started

Suggestions only. Harry decides which go ahead and who takes them.

- Make the 12 tests that need private or missing inputs runnable from a fresh clone.
- Route ore on the lightly built map, where both ore services are still blocked.
- Import one exported belt crossing in Factorio and check it. Needs Harry's PC.

## How to hand work over

1. **Check.** Fetch, then read this file on the default branch and look at the open pull requests. An open pull request is a live claim, even if its row has not been merged here yet.
2. **Claim.** Only take work Harry has approved. Create a branch (`claude/<task>` or `codex/<task>`), add or update your row in Active, push it and open a draft pull request before changing anything else.
3. **Stay in your area.** One owner per task and one agent per branch. If you need files another active task lists, agree the order with Harry first.
4. **Hand over.** Push everything, set the status to Handover, and write the next step in the row. In the pull request, say what is done, what is not, which checks ran and their results, and any input that exists only on Harry's PC. The next agent changes Owner to itself before continuing on that branch.
5. **Finish.** Update MASTER.md with the verified result, set the status to Review and stop. Harry reviews and merges. Remove finished rows in the next pull request.

Status is one of: Working, Handover, Blocked, Review.

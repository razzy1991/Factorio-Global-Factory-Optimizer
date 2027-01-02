# Merge-safe handoff

[PR #55](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/55) from `f837c9f`. Only documentation changed.

- Pull requests no longer edit MASTER.md or TASKS.md. Each one adds its own file here instead, so two pull requests no longer conflict over those files.
- The open pull requests are the list of active work. Each one's description gives its owner, status and next step.
- AGENTS.md carries the rule, so Codex and Claude Code follow it alike.
- Out-of-date lines corrected: #51, #53, #12, #13 and #35 are merged.

**Verified.** Every relative link in the changed files points to a file that exists. No code or tests changed.

**Not verified.** Open pull requests #52 and #54 still edit MASTER.md and TASKS.md under the old rule. Each will need its MASTER.md text moved into a checkpoint file here, and its TASKS.md row dropped, before it merges. Older design documents still quote the old instructions in their prompts.

Next: Harry's review.

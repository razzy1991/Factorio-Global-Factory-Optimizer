# Checkpoints

Each pull request records what it verified in one new file here. Pull requests never edit the same file, so they don't conflict, and nothing needs updating after a merge.

## Add yours

1. Name the file `YYYY-MM-DD-<agent>-<task>.md`, with the day you open the pull request and the branch name after its prefix. For example, branch `codex/map-exporter` opened on 2 January 2027 is `2027-01-02-codex-map-exporter.md`.
2. Use the headings below. Keep it short, and link the longer instructions rather than copying them.
3. Update the same file as the work changes. Do not edit another pull request's file, MASTER.md or TASKS.md.

```markdown
# <Title>

[PR #<n>](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/<n>) from `<starting commit>`. Code checked at `<commit>`. [Use, limits and replay](<link>)

- What a player or agent can now do, in two or three lines.

**Verified.** Checks run and their results.

**Not verified.** What was not checked, especially anything in Factorio or needing private data.

Next: <next step>.
```

## Reading them

Files on `main` are merged work, newest last by name. Checkpoints from before 2 January 2027 are in [MASTER.md](../../MASTER.md).

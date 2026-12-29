# Codex prompt: finish Production District Planner v0.2

Use after Production Planner v0.1 and the district prototype are both merged, and Harry has approved this task.

> Connect Production Planner v0.1 to the district planner in `experimental/districts/`.
>
> Read AGENTS.md, TASKS.md, MASTER.md and `experimental/districts/DESIGN.md`. Branch from latest `main` as `codex/district-integration`, record the starting commit and claim the task in TASKS.md.
>
> **Build**
> 1. Add `experimental/districts/adapter.py` with one function that turns a v0.1 result into the plan dictionary checked by `contract.load`. Read v0.1's merged interface as it is. If a field is missing, list it in the pull request and do not guess a value.
> 2. Let the command line accept a v0.1 result file. Keep the synthetic examples working.
> 3. Add the district tests to `.github/workflows/tests.yml`, then update TASKS.md and MASTER.md.
>
> **Check**
> - For at least one real v0.1 plan, item rates, machine requirements and targets match before and after the adapter, and `audit` passes.
> - A v0.1 plan that misses its target stays incomplete, with the same shortage.
> - Exact machine requirements are passed on unrounded if v0.1 provides them.
> - All district tests and existing GFOE tests pass.
>
> **Do not** change grouping rules, weights or v0.1 calculations, or add placement, routing, blueprints, a GUI or new dependencies. Report wrong-looking district choices with the plan that caused them.
>
> Open a draft pull request with the starting commit, checks run, results and known limits. Do not merge.

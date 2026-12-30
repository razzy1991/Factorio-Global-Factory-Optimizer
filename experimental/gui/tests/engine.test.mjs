// The production-driven engine answers with everything /api/plan does, so today's validator accepts it.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { validatePlan } from "../src/schema.mjs";

const load = (name) => JSON.parse(readFileSync(new URL(`../../gfoe/fixtures/engine/${name}.response.json`, import.meta.url), "utf8"));

test("engine examples pass the current plan checks", () => {
  for (const name of ["complete", "existing-supply", "partial", "infeasible"]) {
    const plan = validatePlan(load(name));
    assert.equal(plan.engine, "gfoe-engine/0.1");
    assert.deepEqual(plan.instances.map((i) => i.id).sort(), plan.placements.map((p) => p.id).sort());
  }
});

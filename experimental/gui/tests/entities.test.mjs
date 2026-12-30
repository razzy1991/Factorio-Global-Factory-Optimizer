import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { drawEntities } from "../src/entities.mjs";
import { validatePlan } from "../src/schema.mjs";

const belt = { name: "transport-belt", x: 1.5, y: 2.5, direction: 4 };
const layout = { status: "schematic", entities: [belt], reserves: [] };

test("a quarter turn carries the belt center and direction with the site", () => {
  const calls = [];
  const ctx = new Proxy({}, { get: (_, key) => (...args) => calls.push([key, ...args]) });
  drawEntities(ctx, { layout, orientation: 90 }, [40, 60, 120, 100], 10);
  assert.deepEqual(calls.slice(0, 7), [
    ["save"], ["translate", 160, 60], ["rotate", Math.PI / 2], ["scale", 10, 10],
    ["save"], ["translate", 1.5, 2.5], ["rotate", Math.PI / 2],
  ]);
  assert.ok(calls.some(([op]) => op === "stroke"));
  calls.length = 0;
  drawEntities(ctx, { layout, orientation: 0 }, [40, 60, 100, 120], 2);
  assert.ok(!calls.some(([op]) => op === "fillRect"));
});

test("reject mislabeled, out-of-bounds or non-cardinal layouts", () => {
  const data = JSON.parse(readFileSync(new URL("../fixtures/plan-complete.json", import.meta.url)));
  const p = data.placements[0];
  p.layout = structuredClone(layout);
  validatePlan(data);
  p.layout.status = "validated";
  assert.throws(() => validatePlan(data), /plate bank/);
  p.layout.status = "schematic";
  p.layout.entities[0].x = -1;
  assert.throws(() => validatePlan(data), /outside district/);
  p.layout.entities[0] = { ...belt, direction: 2 };
  assert.throws(() => validatePlan(data), /one of/);
});

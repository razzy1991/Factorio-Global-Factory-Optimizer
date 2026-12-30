import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { destinationText, markAt, pinAt } from "../src/destinations.mjs";
import { activeDestinations, defaultForm } from "../src/request.mjs";
import { describePlan } from "../src/results.mjs";
import { validatePlan } from "../src/schema.mjs";

const load = (name) => JSON.parse(readFileSync(new URL(`../fixtures/plan-${name}.json`, import.meta.url), "utf8"));
const map = { bounds: { min_x: -128, min_y: -128, max_x: 128, max_y: 128 }, terrain: [
  { x: -64, y: -32, width: 128, height: 64, kind: "generated" }, { x: 90, y: 0, width: 9, height: 9, kind: "tree" }] };

test("a click marks the tile under the pointer, and never unscanned land", () => {
  assert.deepEqual(markAt(map, { x: 10.7, y: -3.2 }), { x: 10, y: -4 });
  assert.deepEqual(markAt(map, { x: -64, y: 31.9 }), { x: -64, y: 31 });
  for (const at of [{ x: 64, y: 0 }, { x: -64.1, y: 0 }, { x: 0, y: 32 }, { x: 92, y: 2 }]) assert.equal(markAt(map, at), null);
});

test("a pin is grabbed by its head or tip, nearest first", () => {
  const view = { x: 0, y: 0, scale: 2 }, marks = { inserter: { x: 50, y: 50 }, "iron-plate": { x: 60, y: 50 } };
  assert.equal(pinAt(marks, view, 101, 101), "inserter");
  assert.equal(pinAt(marks, view, 101, 84), "inserter");
  assert.equal(pinAt(marks, view, 121, 84), "iron-plate");
  assert.equal(pinAt(marks, view, 160, 100), null);
});

test("only current targets are sent, and a product keeps its mark while its row changes", () => {
  const form = defaultForm();
  form.destinations = { "automation-science-pack": { x: 1, y: 2 }, inserter: { x: 3, y: 4 } };
  assert.deepEqual(activeDestinations(form), { "automation-science-pack": { x: 1, y: 2 } });
  form.targets.push({ item: "inserter", rate: "5" });
  assert.deepEqual(activeDestinations(form).inserter, { x: 3, y: 4 });
});

const row = (change) => ({ item: "iron-plate", x: null, y: null, basis: "supply", haul: null,
  legs: [{ from: "processing-1", rate: 900, tiles: null }], ...change });

test("a marked product shows each trip and an unmarked one explains the fallback", () => {
  const marked = destinationText(row({ x: 120, y: -40, basis: "marked", haul: 31500, legs: [
    { from: "processing-1", rate: 900, tiles: 35.04 }, { from: "existing", rate: 60, tiles: null }] }));
  assert.equal(marked.title, "120, -40");
  assert.match(marked.lines[0], /35 tiles from processing-1/);
  assert.match(marked.lines[1], /existing machines.*unknown/i);
  const fallback = destinationText(row({}));
  assert.equal(fallback.title, "Not marked");
  assert.match(fallback.lines[0], /ore/);
  assert.match(fallback.lines[0], /not counted/);
  assert.match(destinationText(row({ basis: "none" })).lines[0], /no matching ore/i);
  assert.match(destinationText(row({ basis: "existing" })).lines[0], /existing machines/i);
  assert.match(destinationText(row({ x: 1, y: 1, basis: "marked" })).lines[0], /no site/i);
});

test("the plan view carries destinations and the reason for each site", () => {
  const plan = load("complete");
  assert.deepEqual(describePlan(plan).destinations, []);
  plan.destinations = [row({})];
  plan.placements[0].reason = "Near linked districts.";
  assert.equal(describePlan(plan).destinations.length, 1);
  assert.equal(describePlan(plan).districts.find((d) => d.id === plan.placements[0].id).why, "Near linked districts.");
});

test("a wrong destination field is named", () => {
  const plan = load("complete");
  plan.destinations = [row({})];
  validatePlan(plan);
  for (const [change, field] of [[{ basis: "guess" }, "basis"], [{ x: 1.5 }, "x"], [{ legs: null }, "legs"]]) {
    plan.destinations = [row(change)];
    assert.throws(() => validatePlan(plan), (e) => e.field === `destinations[0].${field}`);
  }
});

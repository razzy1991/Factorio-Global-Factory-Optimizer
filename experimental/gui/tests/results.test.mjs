import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { clearingCounts, describePlan, exportPlan, portLoads } from "../src/results.mjs";

test("clearing includes growth space and counts overlapping entries once, excluding edge and corner touches", () => {
  const footprint = { x: -20, y: 27, width: 39, height: 19 };
  const box = (kind, x, y) => ({ kind, x, y, width: 4, height: 4 });
  const trees = [];
  for (let x = -120; x < 120; x += 4) {
    for (let y = -120; y < 120; y += 4) trees.push(box("tree", x, y));
  }
  assert.deepEqual(clearingCounts(footprint, trees), { tree: 60, rock: 0, cliff: 0 });
  assert.deepEqual(clearingCounts(footprint, [
    ...trees, box("rock", 18, 45), box("cliff", -21, 26), box("generated", 0, 30),
    box("rock", 19, 40), box("rock", -24, 40), box("cliff", 0, 23),
    box("tree", 0, 46), box("rock", 19, 46),
  ]), { tree: 60, rock: 1, cliff: 1 });
  assert.deepEqual(clearingCounts(footprint, []), { tree: 0, rock: 0, cliff: 0 });
  assert.equal(clearingCounts(null, trees), null);
});

test("port loads separate the plan from full use, and leave fuel unplanned", () => {
  const row = { kind: "out", item: "copper-cable", ports: 1, planned: 900, full: 1080, belts: 1.2, capacity: 900, enough: true };
  const coal = { kind: "in", item: "coal", ports: 2, planned: null, full: null, belts: null, capacity: 450, enough: null };
  assert.deepEqual(portLoads({ ports_required: [row, { ...row, planned: 1000, enough: false }, coal, { ...row, full: 900 }] }), [
    { label: "Out · Copper cable", planned: 900, full: 1080, limit: 900, status: "Full use is over" },
    { label: "Out · Copper cable", planned: 1000, full: 1080, limit: 900, status: "Over the limit" },
    { label: "In · Coal × 2", planned: null, full: null, limit: 450, status: "Not planned" },
    { label: "Out · Copper cable", planned: 900, full: 900, limit: 900, status: "Fits" }]);
  // Fast belts double what the port carries. The need stays the same.
  assert.deepEqual(portLoads({ ports_required: [{ ...row, planned: 1000, enough: false }] }, 2),
    [{ label: "Out · Copper cable", planned: 1000, full: 1080, limit: 1800, status: "Fits" }]);
  assert.deepEqual(portLoads({}), []);
});

const load = (name) => JSON.parse(readFileSync(new URL(`../fixtures/plan-${name}.json`, import.meta.url), "utf8"));

test("the three outcomes have different titles and explanations", () => {
  const seen = ["complete", "partial", "infeasible"].map((n) => describePlan(load(n)).outcome);
  assert.equal(new Set(seen.map((o) => o.title)).size, 3);
  assert.match(seen[1].detail, /2 of 7/);
  assert.match(seen[2].detail, /46\.6%/);
});

test("a plan just short of its targets is never rounded up to 100%", () => {
  const plan = load("infeasible");
  plan.production.uniform_fraction = "9999/10000";
  assert.match(describePlan(plan).outcome.detail, /99\.9%/);
});

test("a partial plan with every site placed explains the material gap", () => {
  const plan = load("complete");
  plan.status = "partial";
  Object.assign(plan.districts, { complete: false, unmet: { "iron-plate": 3 } });
  const view = describePlan(plan);
  assert.match(view.outcome.detail, /materials do not balance/i);
  assert.doesNotMatch(view.outcome.detail, /undefined|but \.?$/);
  assert.ok(view.shortages.some((s) => s.item === "iron-plate" && s.missing === "3"));
});

test("no outcome claims verified construction or sustained output", () => {
  for (const name of ["complete", "partial", "infeasible"]) {
    const { outcome } = describePlan(load(name));
    assert.match(outcome.caveat, /not verified/i);
    assert.doesNotMatch(outcome.title + outcome.detail, /verified|ready|guarantee/i);
  }
});

test("an infeasible plan shows requested, achievable and missing rates", () => {
  const view = describePlan(load("infeasible"));
  const row = view.targets.find((t) => t.item === "automation-science-pack");
  assert.deepEqual([row.requested, row.achieved, row.deficit], ["60", "28", "32"]);
  assert.ok(view.shortages.some((s) => s.item === "automation-science-pack" && s.missing === "32"));
  assert.ok(view.shortages.some((s) => s.item === "copper-ore" && s.kind === "Ore limit"));
  assert.ok(view.shortages.some((s) => s.item === "copper-plate" && s.kind === "Machine cap"));
  assert.deepEqual(view.limits.map((l) => l.item), ["copper-ore"]);
});

test("machine rows compare the requested plan with the achievable one", () => {
  const copper = describePlan(load("infeasible")).machines.find((m) => m.item === "copper-plate");
  assert.equal(copper.requested, 4);
  assert.equal(copper.achievable, 2);
  assert.equal(describePlan(load("complete")).machines[0].achievable, null);
});

test("placed districts come with a footprint and missing ones with a reason", () => {
  const { districts } = describePlan(load("partial"));
  const by = Object.fromEntries(districts.map((d) => [d.id, d]));
  assert.equal(by["science-1"].reason, null);
  assert.equal(by["science-1"].footprint.width, 50);
  assert.equal(by["mall-1"].footprint, null);
  assert.match(by["mall-1"].reason, /no site was selected/i);
  assert.match(by["processing-1"].reason, /no eligible land/i);
  assert.ok(by["mall-1"].estimate[0] > 0);
});

test("a status without a matching warning still has a reason", () => {
  const plan = load("partial");
  plan.warnings = ["mall-10: unrelated"];
  const mall = describePlan(plan).districts.find((d) => d.id === "mall-1");
  assert.match(mall.reason, /no site/i);
  assert.doesNotMatch(mall.reason, /unrelated/);
});

test("planner and district warnings are both kept, once each", () => {
  const plan = load("complete");
  plan.districts.warnings = ["extra", plan.warnings[0]];
  assert.deepEqual(describePlan(plan).warnings, [...plan.warnings, "extra"]);
});

const context = { request: { targets: {} }, options: {}, summary: { bounds: { min_x: 0 }, dataset: "secret-seed" }, when: new Date("2026-12-29T10:00:00Z") };

test("a partial plan exports in full", () => {
  const plan = load("partial");
  delete plan._demo;
  const { filename, data } = exportPlan({ plan, ...context });
  assert.equal(filename, "gfoe-plan-partial-20261229-100000.json");
  assert.deepEqual(data.result, plan);
  assert.equal("_demo" in data, false);
  assert.match(data.notice, /not verified/i);
});

test("an exported demo plan is labelled in its name and content", () => {
  const { filename, data } = exportPlan({ plan: load("complete"), ...context });
  assert.match(filename, /^gfoe-DEMO-plan-complete/);
  assert.equal(data._demo, true);
});

test("the export leaves out the private map and its seed", () => {
  assert.doesNotMatch(JSON.stringify(exportPlan({ plan: load("complete"), ...context }).data), /secret-seed/);
});

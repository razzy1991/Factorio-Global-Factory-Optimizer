import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { validateHealth, validateMap, validatePlan } from "../src/schema.mjs";

const load = (name) => JSON.parse(readFileSync(new URL(`../fixtures/${name}.json`, import.meta.url), "utf8"));
const fails = (run, field, pattern = /./) =>
  assert.throws(run, (e) => e.name === "SchemaError" && e.field === field && pattern.test(e.message) || assert.fail(`${e.field}: ${e.message}`));
const broken = (name, change) => () => { const data = load(name); change(data); validatePlan(data); };

test("good responses pass", () => {
  validateHealth({ version: "0.1", status: "ok" });
  validateMap(load("map-result"));
  for (const name of ["plan-complete", "plan-partial", "plan-infeasible"]) validatePlan(load(name));
});

test("health must be the supported version", () => {
  fails(() => validateHealth({ version: "9", status: "ok" }), "version", /0\.1/);
  fails(() => validateHealth(null), "response");
});

test("map errors name the exact entry", () => {
  const bad = (change) => () => { const m = load("map-result"); change(m); validateMap(m); };
  fails(bad((m) => delete m.bounds), "bounds");
  fails(bad((m) => { m.bounds.max_x = m.bounds.min_x; }), "bounds.max_x");
  fails(bad((m) => { m.terrain[3].width = 0; }), "terrain[3].width");
  fails(bad((m) => { m.terrain[1].kind = "lava"; }), "terrain[1].kind");
  fails(bad((m) => { m.resources[2].name = 7; }), "resources[2].name");
  fails(bad((m) => { m.structures = {}; }), "structures");
});

test("the malformed fixture reports its failing field", () => {
  fails(() => validatePlan(load("plan-malformed")), "placements[0].width", /whole number/);
});

test("plan errors name the exact entry", () => {
  fails(broken("plan-complete", (p) => { p.version = "2"; }), "version");
  fails(broken("plan-complete", (p) => { p.status = "done"; }), "status");
  fails(broken("plan-complete", (p) => delete p.production), "production");
  fails(broken("plan-complete", (p) => { p.warnings = [1]; }), "warnings[0]");
  fails(broken("plan-complete", (p) => { p.production.targets["automation-science-pack"].achieved = "lots"; }),
    "production.targets.automation-science-pack.achieved");
  fails(broken("plan-complete", (p) => { p.production.required.products.inserter.required_machines = 1.5; }),
    "production.required.products.inserter.required_machines");
  fails(broken("plan-complete", (p) => { p.districts.districts[1].inputs[0].rate = null; }), "districts.districts[1].inputs[0].rate");
  fails(broken("plan-infeasible", (p) => delete p.production.achievable), "production.achievable");
});

test("placed districts need coordinates and unplaced ones must not have them", () => {
  fails(broken("plan-complete", (p) => { p.placements[0].x = null; }), "placements[0].x");
  fails(broken("plan-partial", (p) => { p.placements[0].x = 4; }), "placements[0].x", /null/);
});

test("orientation matches the dimensions of a placed district", () => {
  const data = load("plan-complete"), site = data.placements[0];
  site.orientation = 90;
  fails(() => validatePlan(data), "placements[0].orientation");
  [site.width, site.height] = [site.height, site.width];
  validatePlan(data);
  site.orientation = 180;
  fails(() => validatePlan(data), "placements[0].orientation");
});

test("placements and districts must match one to one", () => {
  fails(broken("plan-complete", (p) => { p.placements[0].id = "ghost-9"; }), "placements[0].id", /ghost-9/);
  fails(broken("plan-complete", (p) => { p.placements[1].id = p.placements[0].id; }), "placements[1].id", /twice/);
  fails(broken("plan-complete", (p) => { p.placements.pop(); }), "placements", /science-1/);
});

test("a plan is partial if district materials do not balance, even with every site placed", () => {
  const plan = load("plan-complete");
  Object.assign(plan, { status: "partial" });
  Object.assign(plan.districts, { complete: false, unmet: { "iron-plate": 3 } });
  validatePlan(plan);
  plan.status = "complete";
  fails(() => validatePlan(plan), "status", /balance/);
});

test("a status that contradicts the content is refused", () => {
  fails(broken("plan-partial", (p) => { p.status = "complete"; }), "status", /mall-1/);
  fails(broken("plan-complete", (p) => { p.status = "partial"; }), "status");
  fails(broken("plan-infeasible", (p) => { p.status = "complete"; }), "status", /production/);
});

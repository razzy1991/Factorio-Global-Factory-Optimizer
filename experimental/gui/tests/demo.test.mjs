import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { createApi } from "../src/api.mjs";
import { demoFetch, SCENARIOS, showsDemoData } from "../src/demo.mjs";

const folder = new URL("../fixtures/", import.meta.url);
const load = async (name) => readFileSync(new URL(name, folder), "utf8");
const run = (scenario) => createApi({ base: "", fetch: demoFetch(scenario, load) })
  .plan({ mapText: "{}", request: {}, options: {} }).then((p) => p.status, (e) => e.kind + (e.kind === "http" ? e.status : ""));

test("every fixture is flagged as demo data", () => {
  const names = readdirSync(folder).filter((n) => n.endsWith(".json"));
  assert.ok(names.length >= 8);
  for (const name of names) assert.equal(JSON.parse(readFileSync(new URL(name, folder), "utf8"))._demo, true, name);
});

test("each scenario reaches its own state through the normal API client", async () => {
  const states = {};
  for (const { id } of SCENARIOS) states[id] = await run(id);
  assert.deepEqual(states, {
    complete: "complete", partial: "partial", infeasible: "infeasible", unreachable: "unreachable",
    "error-400": "http400", "error-500": "http500", malformed: "malformed",
  });
});

test("the demo map keeps its flag after validation", async () => {
  const map = await createApi({ base: "", fetch: demoFetch("complete", load) }).map("{}");
  assert.equal(map._demo, true);
});

test("the banner shows for demo mode or any flagged data, and only then", () => {
  assert.equal(showsDemoData({ demoMode: true }), true);
  assert.equal(showsDemoData({ demoMode: false, plan: { _demo: true } }), true);
  assert.equal(showsDemoData({ demoMode: false, map: { _demo: true } }), true);
  assert.equal(showsDemoData({ demoMode: false, summary: { demo: true } }), true);
  assert.equal(showsDemoData({ demoMode: false, map: {}, plan: {}, summary: { demo: false } }), false);
  assert.equal(showsDemoData({ demoMode: false, map: null, plan: null, summary: null }), false);
});

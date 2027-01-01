import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beltTiers, routeBelts } from "../src/belts.mjs";
import { beltLoad, diagnose, rejection } from "../src/diagnostics.mjs";

const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url)));
const engine = name => read(`../../gfoe/fixtures/engine/${name}.response.json`);
const { plan, map } = read("belt-reference.json");
plan.instances = engine("complete").instances;
const [basic, fast] = beltTiers(900);
const proposal = tier => ({ ...routeBelts(plan, map, {}, tier), tier: tier.name });

test("healthy reference distinguishes full and excess capacity from delivery", () => {
  const result = diagnose(plan, proposal(fast));
  assert.deepEqual(result.health, { meeting: 6, below: 0, disconnected: 0, bottlenecks: 0, conflicts: 0 });
  assert.equal(result.links.length, 3);
  assert.equal(result.nodes.get("iron-plate-1").production, "Full");
  const circuit = result.nodes.get("electronic-circuit-1");
  assert.equal(circuit.connectivity, "Complete");
  assert.deepEqual(circuit.products, [
    { item: "electronic-circuit", requested: 900, installed: 1350, achievable: 900, status: "Excess" },
  ]);
});

test("limited engine output reduces achievable rates even on unschematized sites", () => {
  const { health, nodes } = diagnose(engine("infeasible"));
  assert.equal(health.below, 6);
  assert.equal(nodes.get("iron-plate-1").products[0].achievable, 450);
  assert.equal(health.disconnected, null);
  assert.equal(health.bottlenecks, null);
});

test("basic belt bottleneck reports router cause and both affected endpoints", () => {
  const result = diagnose(plan, proposal(basic));
  assert.equal(result.health.bottlenecks, 1);
  const row = result.links.find(r => r.unmet);
  assert.equal(row.unmet, 450);
  assert.equal(row.shortfalls[0].kind, "belt");
  assert.match(result.nodes.get(row.to).issues.join(), /input · copper-plate/);
  assert.match(result.nodes.get(row.from).issues.join(), /output · copper-plate/);
  assert.deepEqual([900, 450, 449, undefined].map(n => beltLoad(n, 900)), ["Saturated", "Partial", "Under 50%", "Unknown"]);
});

test("missing ports disconnect internal links, external endpoints do not count and stale totals are unknown", () => {
  const blocked = structuredClone(plan);
  blocked.placements.find(p => p.id === "electronic-circuit-1").layout.ports = [];
  const routes = routeBelts(blocked, map, {}, fast);
  const result = diagnose(blocked, routes);
  assert.equal(result.health.disconnected, 4);
  assert.equal(result.health.bottlenecks, 3);
  assert.equal(result.nodes.get("electronic-circuit-1").issues.length, 3);
  assert.ok(result.links.every(r => r.status === "Disconnected"));
  assert.equal(diagnose(blocked, { ...routes, invalidated: 0 }).health.bottlenecks, null);
});

test("rejections label the attempted footprint and affected site without changing the plan", () => {
  const ghost = { id: "iron-plate-1", x: 3, y: 4 };
  for (const [reason, status] of [["overlaps copper-plate-1 or its access space", "Overlap"],
    ["protected rail or its clearance", "Protected"], ["water", "Terrain"], ["unscanned terrain", "Terrain"]]) {
    const conflict = rejection("iron-plate-1: " + reason + ".", ghost);
    const result = diagnose(plan, null, conflict);
    assert.equal(result.health.conflicts, 1);
    assert.equal(result.nodes.get(ghost.id).placement, status);
    if (status === "Overlap") assert.equal(result.nodes.get("copper-plate-1").placement, status);
    assert.equal(result.conflicts[0].ghost, ghost);
  }
  assert.equal(rejection("Connection refused", ghost), null);
  assert.equal(diagnose(plan).health.conflicts, 0);
  const partial = diagnose(engine("partial"));
  assert.equal(partial.health.conflicts, 3);
  assert.equal(partial.health.meeting, 5);
});

test("partial flow leaves the chain incomplete while a missing input propagates downstream", () => {
  const source = "copper-plate-1", sink = "electronic-circuit-1";
  const row = { from: source, to: sink, item: "copper-plate", requested: 900, connected: 450, unmet: 450 };
  const partial = diagnose(plan, { rows: [row] });
  assert.equal(partial.health.disconnected, 0);
  assert.equal(partial.nodes.get(sink).connectivity, "Incomplete");
  const missing = diagnose(plan, { rows: [
    { ...row, connected: 900, unmet: 0 },
    { from: "unallocated", to: source, item: "copper-ore", connected: 0, unmet: 900 },
  ] });
  assert.equal(missing.nodes.get(source).connectivity, "Disconnected");
  assert.equal(missing.nodes.get(sink).connectivity, "Incomplete");
  assert.equal(missing.nodes.get("iron-plate-1").connectivity, "External only");
});

test("missing production or route readings are not zero or verified success", () => {
  const unknown = engine("infeasible");
  delete unknown.production.achievable;
  const result = diagnose(unknown, { rows: [{ from: "copper-plate-1", to: "electronic-circuit-1" }] });
  assert.equal(result.nodes.get("copper-plate-1").production, "Unknown");
  assert.equal(result.health.meeting, null);
  assert.equal(result.health.below, null);
  assert.equal(result.health.bottlenecks, null);
  assert.equal(result.health.disconnected, null);
});

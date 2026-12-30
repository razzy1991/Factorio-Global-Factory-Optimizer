import test from "node:test";
import assert from "node:assert/strict";
import { buildRequest, defaultForm } from "../src/request.mjs";
import { checkReplay, emptyDecisions, fixedSites, identities, mapId, patchAt, readSave, rotate, saveData } from "../src/planner.mjs";
import { validatePlan } from "../src/schema.mjs";
import { readFileSync } from "node:fs";

const form = defaultForm();
form.destinations = { "iron-plate": { x: -7, y: 4 } };
const planned = { form, request: buildRequest(form).request,
  options: { allow_cliff_removal: false, destinations: form.destinations } };
const site = { id: "processing-1", status: "placed", x: -20, y: 10, width: 20, height: 33, orientation: 0 };
const plan = {
  placements: [site, { ...site, id: "other" }, { ...site, id: "missing", status: "unplaced" }],
  districts: { districts: [{ id: site.id, modules: [{ machine: "stone-furnace", steps: { "iron-plate": {} } }] }] },
};

test("two turns restore the site even across odd dimensions at negative coordinates", () => {
  const turned = rotate(site);
  assert.deepEqual([turned.width, turned.height, turned.orientation], [33, 20, 90]);
  assert.deepEqual(rotate(turned), site);
});

test("edits hold every placed district, replans hold locks and manual sites", () => {
  const d = emptyDecisions();
  assert.deepEqual(fixedSites(plan, d), {});
  assert.deepEqual(Object.keys(fixedSites(plan, d, true)), [site.id, "other"]);
  d.locked.push(site.id);
  d.manual.push("other");
  assert.deepEqual(Object.keys(fixedSites(plan, d)), [site.id, "other"]);
  d.locked.pop();
  assert.deepEqual(Object.keys(fixedSites(plan, d)), ["other"]);
});

test("map and request identity, positions, lock, source and destination round trip", async () => {
  const file = { name: "map.json", digest: await mapId("map A") };
  const decisions = { locked: [site.id], manual: [site.id], ore: { [site.id]: [6, -4] } };
  const data = JSON.parse(JSON.stringify(saveData({ plan, file, decisions, planned })));
  const restored = readSave(data, file.digest);
  assert.deepEqual(restored.decisions, decisions);
  assert.deepEqual(restored.sizes[site.id], [20, 33]);
  const damaged = structuredClone(data);
  delete damaged.sizes;
  assert.throws(() => readSave(damaged, file.digest), /sizes/);
  assert.deepEqual(restored.options, planned.options);
  assert.deepEqual(restored.fixed[site.id], { x: -20, y: 10, orientation: 0 });
  const changed = await mapId("map B");
  assert.throws(() => readSave(data, changed), /Different map/);
  data.decisions.locked.push("missing");
  assert.throws(() => readSave(data, file.digest), /Invalid/);
  data.form.targets[0].rate = "500";
  assert.throws(() => readSave(data, file.digest), /request/);
});

test("a recycled district number, moved lock or wrong ore cannot pass replay", () => {
  const decisions = { ...emptyDecisions(), locked: [site.id] };
  const fixed = fixedSites(plan, decisions), prior = identities(plan);
  checkReplay(plan, prior, fixed, decisions);
  const resized = { ...plan, placements: [{ ...site, width: site.width + 1 }] };
  assert.throws(() => checkReplay(resized, prior, fixed, decisions, { [site.id]: [20, 33] }), /Locked footprint changed/);
  assert.throws(() => checkReplay(plan, {}, fixed, decisions), /Unmatched/);
  assert.throws(() => checkReplay({ ...plan, placements: [rotate(site)] }, prior, fixed, decisions), /preserve/);
  assert.throws(() => checkReplay(plan, prior, fixed, { ...decisions, ore: { [site.id]: [1, 2] } }), /ore/);
});

test("map pick uses closest matching marker within screen tolerance", () => {
  const a = { x: 1, y: 1 }, b = { x: 3, y: 2 }, view = { x: -5, y: 0, scale: 3 };
  assert.equal(patchAt([a, b], view, { x: 24, y: 5 }), b);
  assert.equal(patchAt([a, b], view, { x: 24, y: 28 }), null);
});

test("catalog orientation includes access even when the estimate differs", () => {
  const data = JSON.parse(readFileSync(new URL("../fixtures/plan-complete.json", import.meta.url)));
  const p = data.placements[0];
  Object.assign(p, { footprint_source: "catalog", catalog: { core: [55, 18], index: 4, access: 4 },
    orientation: 90, width: 26, height: 63 });
  validatePlan(data);
  p.width = 18;
  assert.throws(() => validatePlan(data), /orientation/);
});

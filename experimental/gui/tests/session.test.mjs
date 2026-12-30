import test from "node:test";
import assert from "node:assert/strict";
import { buildRequest, defaultForm } from "../src/request.mjs";
import { parseSave, readSave, saveData } from "../src/planner.mjs";
import { ImportError, parseExport } from "../src/importer.mjs";

const digest = "ab".repeat(32);
function saved() {
  const form = defaultForm();
  form.destinations = { "logistic-science-pack": { x: 3, y: -9 } };
  form.headroom = "12.5";
  const site = { id: "processing-1", status: "placed", x: -20, y: 10, width: 33, height: 20, orientation: 90 };
  const plan = { placements: [site], districts: { districts: [{ id: site.id, modules: [{ machine: "stone-furnace", steps: { "iron-plate": {} } }] }] } };
  return structuredClone(saveData({ plan, file: { name: "home.json", digest }, planned: { form, request: buildRequest(form).request,
    options: { allow_cliff_removal: false, destinations: form.destinations } },
  decisions: { locked: [site.id], manual: [site.id], ore: { [site.id]: [6, -4] } } }));
}
const read = (data) => readSave(parseSave(JSON.stringify(data)), digest);

test("a session survives the file round trip with targets, settings, turned site, override and lock", () => {
  const data = saved(), out = read(data);
  assert.deepEqual(out.form, data.form);
  assert.deepEqual(out.request, data.production_request);
  assert.deepEqual(out.fixed, { "processing-1": { x: -20, y: 10, orientation: 90 } });
  assert.deepEqual(out.decisions, { locked: ["processing-1"], manual: ["processing-1"], ore: { "processing-1": [6, -4] } });
  assert.deepEqual(readSave(parseSave("\ufeff" + JSON.stringify(data)), digest), out);
});

test("another tool may reorder the keys without changing the session", () => {
  const sorted = (v) => (Array.isArray(v) ? v.map(sorted) : v && typeof v === "object"
    ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, sorted(v[k])])) : v);
  const out = read(sorted(saved()));
  assert.deepEqual(out.request, saved().production_request);
  // Replay compares positions as text, so they must come back in the planner's own order.
  assert.equal(JSON.stringify(out.fixed["processing-1"]), '{"x":-20,"y":10,"orientation":90}');
});

test("unreadable, foreign and newer files each say what is wrong", () => {
  assert.throws(() => parseSave(""), /empty/);
  assert.throws(() => parseSave("{\"format\":"), /not valid JSON/);
  assert.throws(() => parseSave("[]"), /not a saved GFOE plan/);
  assert.throws(() => parseSave('{"bounds":{},"generated_chunks":[]}'), /map export.*Import map export/);
  assert.throws(() => parseSave('{"format":"gfoe-gui-export/0.1"}'), /report.*Save plan/);
  assert.throws(() => parseSave('{"format":"gfoe-planner/0.2"}'), /gfoe-planner\/0\.2.*gfoe-planner\/0\.1/);
});

test("a session from another map names that map and is refused", () => {
  assert.throws(() => readSave(saved(), "cd".repeat(32)), /home\.json.*Different map|Different map.*home\.json/);
});

test("malformed sessions name the wrong field instead of failing inside the page", () => {
  const cases = [
    [(d) => delete d.source, /source/], [(d) => { d.source.sha256 = 5; }, /source\.sha256/],
    [(d) => delete d.form, /form/], [(d) => { d.form.targets = {}; }, /form\.targets/],
    [(d) => { d.form.targets[0].item = "nuclear-reactor"; }, /form\.targets\[0\]\.item/],
    [(d) => { d.form.targets[0].rate = 60; }, /form\.targets\[0\]\.rate/],
    [(d) => { d.form.machines = null; }, /form\.machines/], [(d) => { d.form.machines.smelting = "campfire"; }, /form\.machines\.smelting/],
    [(d) => { d.form.installed = { "iron-plate": 5 }; }, /form\.installed\.iron-plate/], [(d) => delete d.form.raw, /form\.raw/],
    [(d) => { d.form.destinations["logistic-science-pack"].x = 1.5; }, /form\.destinations\.logistic-science-pack\.x/],
    [(d) => delete d.fixed, /fixed/], [(d) => { d.fixed["processing-1"].x = "4"; }, /fixed\.processing-1\.x/],
    [(d) => { d.fixed["processing-1"].orientation = 45; }, /fixed\.processing-1\.orientation/],
    [(d) => delete d.decisions, /decisions/], [(d) => { d.decisions.locked = "processing-1"; }, /decisions\.locked/],
    [(d) => { d.decisions.locked = ["elsewhere-1"]; }, /decisions\.locked\[0\]/],
    [(d) => { d.decisions.ore["processing-1"] = [1]; }, /decisions\.ore\.processing-1/],
    [(d) => { d.sizes["processing-1"] = [0, 4]; }, /sizes\.processing-1/], [(d) => delete d.districts, /districts/],
  ];
  for (const [damage, field] of cases) {
    const data = saved();
    damage(data);
    assert.throws(() => read(data), (e) => /^Invalid saved plan/.test(e.message) && field.test(e.message), `${damage}`);
  }
});

test("a hand-edited request that no longer matches its form is refused", () => {
  const data = saved();
  data.production_request.targets["automation-science-pack"] = "500";
  assert.throws(() => read(data), /request/);
});

test("importing a saved plan as a map points to Open plan", () => {
  assert.throws(() => parseExport(JSON.stringify(saved())), (e) => e instanceof ImportError && /Open plan/.test(e.message));
});

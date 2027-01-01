import test from "node:test";
import assert from "node:assert/strict";
import { buildRequest, defaultForm } from "../src/request.mjs";
import { parseSave, readSave, saveData } from "../src/planner.mjs";
import { ImportError, parseExport } from "../src/importer.mjs";

const digest = "ab".repeat(32);
function saved() {
  const form = defaultForm();
  form.destinations = { "electronic-circuit": { x: 3, y: -9 } };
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
  assert.throws(() => parseSave('{"format":"gfoe-planner/0.6"}'), /gfoe-planner\/0\.6.*gfoe-planner\/0\.5/);
});

test("0.1 retains the map check and goals but explicitly reports old positions, locks and sources", () => {
  const data = saved();
  assert.equal(data.format, "gfoe-planner/0.2");
  data.format = "gfoe-planner/0.1";
  delete data.form.supply;
  delete data.form.basis;
  delete data.production_request.existing_supply;
  delete data.production_request.target_basis;
  const original = structuredClone(data);
  const out = readSave(data, digest);
  assert.deepEqual(data, original);
  assert.deepEqual(out.form.targets, data.form.targets);
  assert.equal(out.request.target_basis, "net");
  assert.deepEqual(out.options.destinations, data.form.destinations);
  assert.match(out.migration, /positions .*processing-1.*locks .*processing-1.*ore choices .*processing-1/);
  assert.deepEqual(out.fixed, {});
  assert.deepEqual(out.decisions, { locked: [], manual: [], ore: {} });
  assert.throws(() => readSave(data, "wrong"), /Different map/);
});

test("a session from another map names that map and is refused", () => {
  assert.throws(() => readSave(saved(), "cd".repeat(32)), /home\.json.*Different map|Different map.*home\.json/);
});

test("malformed sessions name the wrong field instead of failing inside the page", () => {
  const cases = [
    [(d) => delete d.source, /source/], [(d) => { d.source.sha256 = 5; }, /source\.sha256/],
    [(d) => delete d.form, /form/], [(d) => { d.form.targets = {}; }, /form\.targets/],
    [(d) => { d.form.targets[0].item = "bad id"; }, /form\.targets\[0\]\.item/],
    [(d) => { d.form.targets[0].rate = 60; }, /form\.targets\[0\]\.rate/],
    [(d) => { d.form.machines = null; }, /form\.machines/], [(d) => { d.form.machines.smelting = "campfire"; }, /form\.machines\.smelting/],
    [(d) => { d.form.installed = { "iron-plate": 5 }; }, /form\.installed\.iron-plate/], [(d) => delete d.form.raw, /form\.raw/],
    [(d) => { d.form.destinations["electronic-circuit"].x = 1.5; }, /form\.destinations\.electronic-circuit\.x/],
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
  data.production_request.targets["iron-plate"] = "500";
  assert.throws(() => read(data), /request/);
});

test("importing a saved plan as a map points to Open plan", () => {
  assert.throws(() => parseExport(JSON.stringify(saved())), (e) => e instanceof ImportError && /Open plan/.test(e.message));
});

test("0.3 stores accepted management state and pending site releases with the original map check", () => {
  const legacy = saved(), data = {
    ...legacy,
    format: "gfoe-planner/0.3",
    management: {
      districts: { "processing-1": { explicit: true } }, links: [], retired: ["manual-1"],
      options: { fixed: legacy.fixed, reserved: [{ x: 4, y: 6, width: 3, height: 4 }] }, guards: [], retained: [],
    },
    decisions: { ...legacy.decisions, released: ["processing-1"] },
  };
  assert.deepEqual(read(data).management, data.management);
  assert.deepEqual(read(data).decisions, data.decisions);
  assert.throws(() => read({ ...data, management: null }), /management must be an object/);
  assert.throws(() => readSave(data, "wrong"), /Different map/);
});

const placed = { id: "blueprint-2", blueprint: "ab".repeat(32), ref: "cd".repeat(32), name: "Mall [item=pipe]",
  x: -4, y: 9, width: 12, height: 7, orientation: 270, estimated: true };

test("0.4 is written only when blueprints are placed, and restores them exactly", () => {
  const data = saved();
  assert.equal(data.format, "gfoe-planner/0.2");
  assert.equal(Object.hasOwn(data, "blueprints"), false);
  assert.deepEqual(read(data).blueprints, []);
  const plan = { placements: [], districts: { districts: [] } };
  const save = (blueprints, more) => saveData({ file: { name: "home.json", digest }, decisions: { locked: [], manual: [], ore: {} }, blueprints,
    planned: { form: data.form, request: data.production_request, options: data.options }, plan: { ...plan, ...more } });
  assert.equal(save([]).format, "gfoe-planner/0.2");
  const file = save([placed]);
  assert.equal(file.format, "gfoe-planner/0.4");
  assert.deepEqual(read(file).blueprints, [placed]);
  assert.equal(read(file).management, undefined);
  const state = { districts: {}, links: [], retired: [], options: { fixed: {}, reserved: [] }, guards: [], retained: [] };
  const managed = save([placed], { management: { state } });
  assert.equal(managed.format, "gfoe-planner/0.4");
  assert.deepEqual(read(managed).management, state);
});

test("a damaged blueprint placement is refused by field", () => {
  const cases = [["id", "mall"], ["blueprint", "../x"], ["ref", 4], ["name", null], ["x", 1.5], ["width", 0], ["height", -2],
    ["orientation", 45], ["estimated", "yes"]];
  const file = { ...saved(), format: "gfoe-planner/0.4" };
  for (const [key, value] of cases) {
    assert.throws(() => read({ ...file, blueprints: [{ ...placed, [key]: value }] }), new RegExp(`Invalid saved plan: blueprints\\[0\\]\\.${key}`), key);
  }
  assert.throws(() => read({ ...file, blueprints: [placed, placed] }), /blueprints\[1\]\.id/);
  assert.throws(() => read({ ...file, blueprints: Array(65).fill(placed) }), /64/);
  assert.throws(() => read({ ...file, blueprints: undefined }), /blueprints/);
});

const drawn = { id: "belt-3", owner: "player", tier: "Fast", path: [{ x: 4, y: -2, direction: 4 }, { x: 5, y: -2, direction: 4, type: "input" },
  { x: 9, y: -2, direction: 4, type: "output" }, { x: 10, y: -2, direction: 8 }],
  from: { site: "processing-1", kind: "out", item: "iron-plate" }, to: null };
const withBelts = (belts, blueprints, more) => {
  const data = saved();
  return structuredClone(saveData({ file: { name: "home.json", digest }, decisions: { locked: [], manual: [], ore: {} }, blueprints, belts,
    planned: { form: data.form, request: data.production_request, options: data.options }, plan: { placements: [], districts: { districts: [] }, ...more } }));
};

test("0.5 is written only when belts are drawn, and restores geometry, tier, direction, ends and owner exactly", () => {
  assert.equal(withBelts([], []).format, "gfoe-planner/0.2");
  assert.equal(withBelts([], [placed]).format, "gfoe-planner/0.4");
  assert.equal(Object.hasOwn(withBelts([], [placed]), "manual_belts"), false);
  assert.deepEqual(read(saved()).belts, []);
  const file = withBelts([drawn], []);
  assert.equal(file.format, "gfoe-planner/0.5");
  assert.deepEqual(read(file).belts, [drawn]);
  assert.deepEqual(read(file).blueprints, []);
  const state = { districts: {}, links: [], retired: [], options: { fixed: {}, reserved: [] }, guards: [], retained: [] };
  const full = read(withBelts([drawn], [placed], { management: { state } }));
  assert.deepEqual([full.belts, full.blueprints, full.management], [[drawn], [placed], state]);
});

test("proposed routes never reach a save", () => {
  const file = withBelts([{ ...drawn }], []);
  assert.deepEqual(Object.keys(file).filter((k) => /route|proposal/.test(k)), []);
});

test("a damaged belt is refused by field, and a reach that no longer fits is kept for the diagnostics", () => {
  const tile = (i, change) => ({ path: drawn.path.map((t, n) => (n === i ? { ...t, ...change } : t)) });
  const cases = [[{ id: "route" }, "id"], [{ owner: "router" }, "owner"], [{ tier: "Turbo" }, "tier"], [{ path: [] }, "path"], [{ path: drawn.path.slice(0, 1) }, "path"],
    [tile(0, { x: 1.5 }), "path\\[0\\]\\.x"], [tile(0, { direction: 2 }), "path\\[0\\]\\.direction"], [tile(1, { type: "tunnel" }), "path\\[1\\]\\.type"],
    [tile(0, { direction: 0 }), "path"], [tile(2, { type: undefined }), "path"], [{ from: { site: 4, kind: "out", item: null } }, "from"], [{ to: { site: "a", kind: "out", item: null } }, "to"]];
  for (const [change, field] of cases)
    assert.throws(() => read(withBelts([{ ...drawn, ...change }], [])), new RegExp(`Invalid saved plan: manual_belts\\[0\\]\\.${field}`), JSON.stringify(change));
  assert.throws(() => read(withBelts([drawn, drawn], [])), /manual_belts\[1\]\.id/);
  const long = { ...drawn, tier: "Basic", path: [drawn.path[0], drawn.path[1], { x: 12, y: -2, direction: 4, type: "output" }] };
  assert.deepEqual(read(withBelts([long], [])).belts, [long]);
});

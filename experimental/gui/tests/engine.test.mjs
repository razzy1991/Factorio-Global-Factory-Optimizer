// Real 3A fixtures, including unsupported products, limits, locks and repeated districts.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { validatePlan } from "../src/schema.mjs";
import { createApi } from "../src/api.mjs";
import { drawEntities } from "../src/entities.mjs";
import { checkReplay, emptyDecisions, identities, rejectedSites, releaseSite } from "../src/planner.mjs";
import { buildRequest, defaultForm } from "../src/request.mjs";

const load = (name) => JSON.parse(readFileSync(new URL(`../../gfoe/fixtures/engine/${name}.response.json`, import.meta.url), "utf8"));

test("catalog comes from the live GET endpoint, independently of schematic references", async () => {
  const defaults = { target_basis: "net", machines: { smelting: "stone-furnace", crafting: "assembling-machine-1" }, headroom: "0" };
  const payload = { engine: "gfoe-engine/0.1", raw: [], defaults, limits: { districts: 200, machines: 10000 },
    machines: { smelting: ["stone-furnace"], crafting: ["assembling-machine-1"] },
    products: { widget: { category: "crafting", ingredients: {} } } };
  const api = createApi({ base: "", fetch: async (url, init) => {
    assert.equal(url, "/api/catalog");
    assert.equal(init.method ?? "GET", "GET");
    return Response.json(payload);
  } });
  assert.deepEqual(await api.catalog(), payload);
  assert.deepEqual(defaultForm((await api.catalog()).defaults).machines, defaults.machines);
  payload.products = {};
  await assert.rejects(api.catalog(), /products/);
  payload.products = { x: { category: "crafting", ingredients: {} } };
  payload.belts = { "transport-belt": 900, "turbo-transport-belt": 3600 };
  assert.deepEqual((await api.catalog()).belts, payload.belts);
  payload.belts["turbo-transport-belt"] = 0;
  await assert.rejects(api.catalog(), /belts\.turbo-transport-belt/);
});

test("the live client posts engine requests and preserves all four fixture outcomes", async () => {
  for (const name of ["complete", "existing-supply", "partial", "infeasible"]) {
    const { map, production_request: request, options = {} } = JSON.parse(readFileSync(
      new URL(`../../gfoe/fixtures/engine/${name}.request.json`, import.meta.url)));
    const plan = load(name);
    const api = createApi({ base: "", fetch: async (url, init) => {
      assert.equal(url, "/api/engine/plan");
      assert.deepEqual(JSON.parse(init.body), { map, production_request: request, options });
      return Response.json(plan, { status: name === "infeasible" ? 422 : 200 });
    } });
    const result = await api.plan({ mapText: JSON.stringify(map), request, options });
    assert.deepEqual(result, plan);
    if (name === "existing-supply") {
      const form = { ...defaultForm(), basis: "gross", supply: { "iron-plate": "600" },
        installed: { "copper-plate": "450" }, committed: { "copper-plate": "150" } };
      form.targets[0].rate = "2700";
      assert.deepEqual(buildRequest(form).request.existing_supply, { "iron-plate": "600" });
      checkReplay(result, identities(result), options.fixed, { ...emptyDecisions(), locked: ["iron-plate-1"] });
    }
  }
});

test("unsupported targets can be the only gap, including the null 422 response", async () => {
  const data = load("complete"), partial = load("partial");
  const unsupported = partial.targets["plastic-bar"];
  data.status = "partial";
  data.targets["plastic-bar"] = unsupported;
  data.gaps.unsupported = partial.gaps.unsupported;
  validatePlan(data);
  Object.assign(data, { status: "infeasible", production: null, districts: null, targets: { "plastic-bar": unsupported },
    placements: [], instances: [], destinations: [], requirements: { products: {}, raw: {} }, unmodeled: [],
    error: { code: "infeasible", message: "None supported" } });
  data.gaps.missing_layouts = [];
  const api = createApi({ fetch: async () => Response.json(data, { status: 422 }) });
  const plan = await api.plan({ mapText: "{}", request: { targets: { "plastic-bar": 60 } } });
  assert.deepEqual(identities(plan), {});
  assert.throws(() => checkReplay(plan, {}, {}, { ...emptyDecisions(), locked: ["iron-plate-1"] }), /iron-plate-1/);
  assert.throws(() => validatePlan({ ...data, status: "complete" }), /targets|production/);
});

test("malformed rates, statuses, inconsistent readiness and absent instances fail validation", () => {
  for (const damage of [
    (d) => { d.requirements.products["iron-plate"].placed_capacity = "?" },
    (d) => { d.targets["iron-plate"].status = "operating" },
    (d) => { d.instances[0].layout.readiness = "construction-ready" },
    (d) => d.instances.pop(),
    (d) => { d.unmodeled[0].estimate = null },
  ]) {
    const plan = load("complete");
    damage(plan);
    assert.throws(() => validatePlan(plan));
  }
});

test("a rejected replan releases only explicitly selected decisions and keeps the undo snapshot", () => {
  const one = "iron-plate-1", ten = "iron-plate-10";
  const held = { locked: [one, ten], manual: [ten], ore: { [one]: [2, 7], [ten]: [4, 0] } };
  assert.deepEqual(rejectedSites("Unmatched districts: iron-plate-10.", held), [ten]);
  assert.deepEqual(releaseSite(held, ten), { locked: [one], manual: [], ore: { [one]: [2, 7] } });
  assert.deepEqual(held.locked, [one, ten]);
});

test("port loads are checked, and responses without them still open", () => {
  const change = (edit) => {
    const plan = load("complete");
    edit(plan.placements.find((p) => p.schematic).schematic, plan.districts.districts.find((d) => d.schematic).schematic);
    return () => validatePlan(plan);
  };
  assert.doesNotThrow(change((...all) => all.forEach((s) => delete s.ports_required)));
  assert.throws(change((...all) => all.forEach((s) => { s.ports_required[0].full = "270"; })), /ports_required\[0\]\.full/);
});

test("joined modules are checked, and responses without them still open", () => {
  const change = (edit) => {
    const plan = load("complete");
    edit(plan.placements.find((p) => p.schematic).layout);
    return () => validatePlan(plan);
  };
  assert.doesNotThrow(change((l) => { delete l.separate; l.ports.forEach((p) => delete p.modules); }));
  assert.doesNotThrow(change((l) => { l.separate = [{ kind: "in", items: ["iron-plate"], reason: "The gap between modules is blocked." }]; }));
  assert.throws(change((l) => { l.separate = [{ kind: "in", items: ["iron-plate"] }]; }), /separate\[0\]\.reason/);
  for (const modules of [[], [0, 0], [5], ["0"], [1.5]])
    assert.throws(change((l) => { l.ports[0].modules = modules; }), /modules/);
});

test("the whole repeated layout turns with its ports and locked envelope", () => {
  const plan = load("complete"), site = plan.placements.find((p) => p.schematic);
  const id = site.id, held = { ...emptyDecisions(), locked: [id] };
  checkReplay(plan, identities(plan), {}, held, { [id]: [91, 20] });
  assert.throws(() => checkReplay(plan, identities(plan), {}, held, { [id]: [39, 35] }), /Locked footprint/);
  assert.equal(site.layout.ports.length, 3);
  for (const orientation of [0, 90]) {
    const [w, h] = orientation ? [20, 91] : [91, 20];
    const points = [], stack = [];
    let x = 0, y = 0, angle = 0;
    const ctx = new Proxy({
      save() { stack.push([x, y, angle]); },
      restore() { [x, y, angle] = stack.pop(); },
      translate(u, v) {
        x += u * Math.cos(angle) - v * Math.sin(angle);
        y += u * Math.sin(angle) + v * Math.cos(angle);
      },
      rotate(a) {
        angle += a;
        if (stack.length === 2) points.push([x, y, Math.round(Math.cos(angle)), Math.round(Math.sin(angle))]);
      },
    }, { get: (target, key) => target[key] ?? (() => {}) });
    drawEntities(ctx, { ...site, orientation }, [0, 0, w], 1);
    assert.equal(points.length, 30 + 3);
    for (const [x, y] of points) assert.ok(x >= 4 && y >= 4 && x <= w - 4 && y <= h - 4);
    for (const [i, [x, y, dx, dy]] of points.slice(-3).entries()) {
      const out = i === 2, u = out ? 4 : 87, v = 4.5 + [0, 10, 11][i];     // one port per joined lane
      assert.ok(Math.abs(x - (orientation ? 20 - v : u)) < 1e-9);
      assert.ok(Math.abs(y - (orientation ? u : v)) < 1e-9);
      assert.equal(orientation ? dy : dx, out ? -1 : 1);
    }
  }
});

test("engine examples pass the current plan checks", () => {
  for (const name of ["complete", "existing-supply", "partial", "infeasible"]) {
    const plan = validatePlan(load(name));
    assert.equal(plan.engine, "gfoe-engine/0.1");
    assert.deepEqual(plan.instances.map((i) => i.id).sort(), plan.placements.map((p) => p.id).sort());
  }
});

// Placed blueprints in the plan request and in what the page says about them. Contract: experimental/gfoe/API.md.
import test from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { createApi } from "../src/api.mjs";
import { sitePorts } from "../src/manual-belts.mjs";
import { blueprintRows, planShare, sincePlan } from "../src/placement.mjs";
import { readSave, saveData } from "../src/planner.mjs";
import { buildRequest, defaultForm } from "../src/request.mjs";
import { blueprintStanding } from "../src/results.mjs";

const load = (name) => JSON.parse(readFileSync(new URL(`../../gfoe/fixtures/engine/${name}.response.json`, import.meta.url)));
const placed = (n, more) => ({ id: `blueprint-${n}`, blueprint: "ab".repeat(32), ref: "cd".repeat(32), name: "Iron column",
  x: 10 * n, y: 4, width: 6, height: 7, orientation: 0, estimated: false, ...more });
const key = "ef".repeat(32);
const reported = (b, more) => ({ ...b, installed: "75", theoretical: "75", operating: "50", product: "iron-plate", rate_basis: "logistics-limited",
  inputs: { "iron-ore": "75" }, operating_inputs: { "iron-ore": "50" }, machines: [], diagnostics: [], assumptions: [], blockers: [], ports: [], ...more });
const refused = (b, ...blockers) => ({ ...reported(b), product: undefined, installed: "0", operating: "0", inputs: {}, operating_inputs: {}, blockers });

test("only contract fields are sent, and an annotation only when one is chosen", () => {
  const [plain, chosen] = blueprintRows([placed(1, { layout: {}, lost: "x" }), placed(2, { annotation: key })]);
  assert.deepEqual(plain, placed(1));
  assert.deepEqual(chosen, placed(2, { annotation: key }));
});

test("a plan is compared with the blueprints on the map now", () => {
  const a = placed(1), b = placed(2), c = placed(3);
  const ids = ({ counted, pending, gone }) => [counted, pending, gone].map((list) => list.map((p) => p.id));
  const plan = [reported(a), refused(b, "No recipe")];
  assert.deepEqual(ids(sincePlan([a, b], plan)), [["blueprint-1", "blueprint-2"], [], []]);
  assert.deepEqual(ids(sincePlan([a, b, c], plan)), [["blueprint-1", "blueprint-2"], ["blueprint-3"], []]);
  // Moving or turning changes no rate. Another revision or original does.
  assert.deepEqual(ids(sincePlan([{ ...a, x: 90, orientation: 90, width: 7, height: 6 }, b], plan)), [["blueprint-1", "blueprint-2"], [], []]);
  assert.deepEqual(ids(sincePlan([{ ...a, annotation: key }, b], plan)), [["blueprint-2"], ["blueprint-1"], ["blueprint-1"]]);
  assert.deepEqual(ids(sincePlan([{ ...a, ref: key }, b], plan)), [["blueprint-2"], ["blueprint-1"], ["blueprint-1"]]);
  // A deleted blueprint matters only when the plan relied on it.
  assert.deepEqual(ids(sincePlan([], plan)), [[], [], ["blueprint-1"]]);
  assert.deepEqual(ids(sincePlan([a], undefined)), [[], ["blueprint-1"], []]);
});

test("counted blueprints go in the request and the rest only reserve space", () => {
  const a = placed(1), b = placed(2);
  assert.deepEqual(planShare([a, b], ["blueprint-1"]), { blueprints: [a], reserve: [b] });
  assert.deepEqual(planShare([a], ["blueprint-1"]), { blueprints: [a], reserve: [] });
  assert.deepEqual(planShare([a], []), { blueprints: undefined, reserve: [a] });
});

async function post(reply, input) {
  let text = "";
  const server = createServer((req, res) => {
    req.on("data", (c) => { text += c; }).on("end", () => res.writeHead(200, { "Content-Type": "application/json" }).end(JSON.stringify(reply)));
  });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  try {
    const api = createApi({ base: `http://127.0.0.1:${server.address().port}` });
    const result = await api.plan({ mapText: "{}", request: {}, options: {}, ...input }).catch((e) => e);
    return { result, sent: JSON.parse(text) };
  } finally {
    server.closeAllConnections();
    await new Promise((done) => server.close(done));
  }
}

test("blueprints are sent beside the map and every one needs a report back", async () => {
  const a = placed(1), plan = load("complete"), input = { blueprints: [a] };
  const good = await post({ ...plan, blueprints: [reported(a)] }, input);
  assert.deepEqual(good.sent.blueprints, [a]);
  assert.equal(good.result.blueprints[0].installed, "75");
  assert.equal(Object.hasOwn((await post(plan, {})).sent, "blueprints"), false);
  for (const [reports, field] of [[undefined, "blueprints"], [[], "blueprints"], [[reported(placed(2))], "blueprints"],
    [[reported(a, { installed: -1 })], "blueprints[0].installed"], [[reported(a, { blockers: "no" })], "blueprints[0].blockers"],
    [[reported(a, { product: undefined })], "blueprints[0].product"], [[reported(a, { inputs: { x: 1 } })], "blueprints[0].inputs.x"]]) {
    const { result } = await post({ ...plan, blueprints: reports }, input);
    assert.deepEqual([result.kind, result.field], ["malformed", field], JSON.stringify(reports));
  }
});

const digest = "0".repeat(64);
const saved = (blueprints, reports) => {
  const form = defaultForm(), plan = { placements: [], districts: { districts: [] }, blueprints: reports };
  return structuredClone(saveData({ file: { name: "home.json", digest }, decisions: { locked: [], manual: [], ore: {} }, blueprints, plan,
    planned: { form, request: buildRequest(form).request, options: { allow_cliff_removal: false, destinations: {} } } }));
};

test("a save records which blueprints its plan counted, so reopening gives the same plan", () => {
  const a = placed(1, { annotation: key }), b = placed(2), file = saved([a, b], [reported(a)]), out = readSave(file, digest);
  assert.equal(file.format, "gfoe-planner/0.4");
  assert.deepEqual(file.counted_blueprints, ["blueprint-1"]);
  assert.deepEqual([out.blueprints, out.counted], [[a, b], ["blueprint-1"]]);
  // Saves from before this version were planned with space alone.
  const old = saved([b], undefined);
  assert.equal(Object.hasOwn(old, "counted_blueprints"), false);
  assert.deepEqual(readSave(old, digest).counted, []);
  for (const [damage, field] of [[{ blueprints: [{ ...a, annotation: "latest" }] }, /blueprints\[0\]\.annotation/],
    [{ counted_blueprints: "blueprint-1" }, /counted_blueprints/], [{ counted_blueprints: ["blueprint-9"] }, /counted_blueprints\[0\]/]])
    assert.throws(() => readSave({ ...file, ...damage }, digest), (e) => /^Invalid saved plan/.test(e.message) && field.test(e.message));
});

test("the page says what a blueprint adds, or why it adds nothing", () => {
  const a = placed(1), counted = blueprintStanding(reported(a));
  assert.equal(counted.tag, "Up to 75 iron plate/min");
  assert.match(counted.lines.join(" "), /uses 50 of 75 iron plate\/min.*Needs 50 iron ore\/min/i);
  assert.doesNotMatch(counted.lines.join(" "), /belts inside/);
  assert.match(blueprintStanding(reported(a, { theoretical: "100" })).lines.join(" "), /belts inside it limit this from 100/);
  assert.match(blueprintStanding(reported(a, { operating: "0", operating_inputs: {} })).lines.join(" "), /uses 0 of 75/i);
  const not = blueprintStanding(refused(a, "No saved blueprint annotations"));
  assert.equal(not.tag, "Space only");
  assert.match(not.lines.join(" "), /No saved blueprint annotations/);
  assert.match(blueprintStanding(undefined).tag, /Space only until the next plan/);
});

test("ports reported for another revision are not used", () => {
  const port = { instance: "blueprint-1", kind: "in", medium: "belt", items: ["iron-ore"], position: [10, 4.5], normal: [-1, 0], capacity_per_min: "900", status: "verified" };
  const a = placed(1, { annotation: key }), plan = { blueprints: [reported(a, { ports: [port] })] };
  const ports = (b) => sitePorts({ plan, blueprints: [b], basic: 900, tier: { name: "Basic", rate: 900 } }).length;
  assert.deepEqual([ports(a), ports(placed(1)), ports({ ...a, annotation: "12".repeat(32) })], [1, 0, 0]);
});

import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { buildRequest, chain, defaultForm, MACHINES, RAW, RECIPES } from "../src/request.mjs";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const form = (change = {}) => ({ ...defaultForm(), ...change });

test("the catalog matches the planner's recipes.py", () => {
  const source = read("../../gfoe/recipes.py");
  const found = {};
  for (const [, name, body] of source.matchAll(/^ {4}"([\w-]+)": Recipe\(\{([^}]*)\}/gm)) {
    found[name] = [...body.matchAll(/"([\w-]+)": \d+/g)].map((m) => m[1]).sort();
  }
  assert.equal(Object.keys(found).length, 12);
  assert.deepEqual(Object.fromEntries(Object.entries(RECIPES).map(([k, r]) => [k, [...r.ingredients].sort()])), found);
  for (const name of [...MACHINES.crafting, ...MACHINES.smelting, ...RAW]) assert.ok(source.includes(`"${name}"`), name);
});

test("the starting form is a valid request with only planner fields", () => {
  const { request, errors } = buildRequest(defaultForm());
  assert.deepEqual(errors, []);
  assert.deepEqual(Object.keys(request).sort(),
    ["committed", "existing_supply", "headroom", "installed", "machine_caps", "machines", "raw_limits", "target_basis", "targets"]);
  assert.deepEqual(request.targets, { "iron-plate": "1800", "electronic-circuit": "900" });
  assert.equal(request.headroom, "0");
});

test("the chain reaches shared ingredients and ore", () => {
  assert.deepEqual([...chain(["iron-gear-wheel"])].sort(), ["iron-gear-wheel", "iron-ore", "iron-plate"]);
  assert.ok(chain(["logistic-science-pack"]).has("copper-ore"));
});

test("blank capacity is left out and typed capacity is sent", () => {
  const { request } = buildRequest(form({
    installed: { "electronic-circuit": "30", inserter: "" }, committed: { "electronic-circuit": "7.5" },
    caps: { "copper-plate": "2", inserter: " " },
  }));
  assert.deepEqual(request.installed, { "electronic-circuit": "30" });
  assert.deepEqual(request.committed, { "electronic-circuit": "15/2" });
  assert.deepEqual(request.machine_caps, { "copper-plate": 2 });
});

const problem = (change, field, pattern) => {
  const { request, errors } = buildRequest(form(change));
  assert.equal(request, null);
  const hit = errors.find((e) => e.field === field);
  assert.ok(hit, `no error on ${field}: ${JSON.stringify(errors)}`);
  assert.match(hit.message, pattern);
};

test("no targets", () => problem({ targets: [] }, "targets", /at least one/i));
test("the same product twice", () => problem({ targets: [{ item: "inserter", rate: "1" }, { item: "inserter", rate: "2" }] },
  "targets.1", /already/i));
test("a bad rate", () => problem({ targets: [{ item: "inserter", rate: "fast" }] }, "targets.0", /number/i));
test("committed above installed", () => problem({ installed: { inserter: "1/3" }, committed: { inserter: "0.34" } },
  "committed.inserter", /more than installed/i));
test("committed without installed", () => problem({ committed: { inserter: "1" } }, "committed.inserter", /more than installed/i));
test("a fractional machine cap", () => problem({ caps: { inserter: "1.5" } }, "caps.inserter", /whole/i));
test("needed ore can stay undeclared and existing supply is exact", () => {
  const { request } = buildRequest(form({ basis: "gross", supply: { "iron-plate": "2.5" } }));
  assert.deepEqual(request.raw_limits, {});
  assert.equal(request.target_basis, "gross");
  assert.deepEqual(request.existing_supply, { "iron-plate": "5/2" });
});
test("bad headroom", () => problem({ headroom: "lots" }, "headroom", /percent/i));

test("an ore the plan does not use may stay blank", () => {
  const { request, errors } = buildRequest(form({ targets: [{ item: "iron-gear-wheel", rate: "5" }], raw: { "iron-ore": "10", "copper-ore": "" } }));
  assert.deepEqual(errors, []);
  assert.deepEqual(request.raw_limits, { "iron-ore": "10" });
});

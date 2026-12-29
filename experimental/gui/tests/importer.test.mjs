import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parseExport } from "../src/importer.mjs";

const demo = readFileSync(new URL("../fixtures/map-export.json", import.meta.url), "utf8");
const small = (change = {}) => JSON.stringify({
  bounds: { left_top: { x: 0, y: 0 }, right_bottom: { x: 32, y: 64 } }, generated_chunks: [{ x: 0, y: 0 }], water_runs: [], ...change,
});
const rejects = (text, pattern) => assert.throws(() => parseExport(text), (e) => e.name === "ImportError" && pattern.test(e.message));

test("a real export shape gives bounds and entity counts", () => {
  const { summary } = parseExport(demo);
  assert.deepEqual(summary.bounds, { min_x: -192, min_y: -128, max_x: 192, max_y: 128 });
  assert.equal(summary.width, 384);
  assert.equal(summary.counts.rails, 190);
  assert.ok(summary.counts.resources > 1000);
  assert.equal(summary.demo, true);
});

test("the original text is kept for sending", () => {
  assert.equal(parseExport(small()).text, small());
});

test("a byte order mark is accepted", () => {
  assert.equal(parseExport("\ufeff" + small()).text, small());
});

test("empty Lua tables count as empty layers", () => {
  const { summary } = parseExport(small({ rails: {}, structures: {} }));
  assert.equal(summary.counts.rails, 0);
  assert.equal(summary.demo, false);
});

test("the export's own numbers are what is counted", () => {
  assert.equal(parseExport(small({ resources: [{ x: 1, y: 1, name: "coal" }] })).summary.counts.resources, 1);
});

test("text that is not JSON", () => rejects("PK\u0003\u0004zip", /not valid JSON/));
test("an empty file", () => rejects("  ", /empty/));
test("a list", () => rejects("[]", /object/));
test("missing bounds", () => rejects("{}", /bounds/));
test("a processed map result", () => rejects(JSON.stringify({ bounds: { min_x: 0 }, terrain: [] }), /processed/i));
test("a planning request", () => rejects(JSON.stringify({ targets: {}, raw_limits: {} }), /production request/i));
test("bounds that are not whole numbers", () => rejects(small({ bounds: { left_top: { x: 0.5, y: 0 }, right_bottom: { x: 32, y: 32 } } }), /bounds\.left_top\.x/));
test("bounds with no area", () => rejects(small({ bounds: { left_top: { x: 5, y: 0 }, right_bottom: { x: 5, y: 32 } } }), /right_bottom/));
test("missing chunks", () => rejects(small({ generated_chunks: undefined }), /generated_chunks/));
test("a layer of the wrong type", () => rejects(small({ resources: "many" }), /resources/));

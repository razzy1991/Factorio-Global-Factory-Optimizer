import test from "node:test";
import assert from "node:assert/strict";
import { indexEntries, matches } from "../src/library.mjs";
import { drawLibrary } from "../src/library-preview.mjs";

const entry = { id: "a", source: "File", path: ["Outer", "Inner"], name: "Row", description: "Iron lane",
  width: 9, height: 4, entity_count: 3, entity_types: { splitter: 2, inserter: 1 }, status: "ok" };
const other = { ...entry, id: "b", status: "warning", name: "Loop", path: ["Outer", "Separate"] };
const groups = indexEntries([entry, other, { ...entry, source: "Paste", path: [], name: "Copy" }]);
const search = (criteria) => matches(groups, { query: "", ...criteria }).map((e) => e.name);

test("search all originals and retain the matching source", () => {
  assert.deepEqual(search({ query: "copy" }), ["Copy"]);
  assert.deepEqual(search({ query: "IRON" }), ["Row", "Loop"]);
  assert.deepEqual(search({ query: "splitter" }), ["Row", "Loop"]);
  assert.deepEqual(search({ source: "Paste", query: "row" }), []);
  assert.deepEqual(search({ source: "File", book: '["Outer"]' }), ["Row", "Loop"]);
  assert.deepEqual(search({ book: '["Outer","Separate"]' }), ["Loop"]);
});

test("combine numeric and import filters with duplicates", () => {
  assert.deepEqual(search({ status: "duplicates", entity_countMin: "3", widthMax: "9" }), ["Row"]);
  assert.deepEqual(search({ status: "warning", heightMin: "4" }), ["Loop"]);
  assert.deepEqual(search({ entity_countMax: "0" }), []);
  assert.deepEqual(search({ heightMax: "3.5" }), []);
  assert.deepEqual(search({ widthMin: "10" }), []);
});

test("large previews retain subpixel belts and mark unsupported footprints at their full size", () => {
  const calls = [];
  const ctx = new Proxy({}, { get: (_, op) => (...args) => calls.push([op, ...args]) });
  const belt = { x: 1, y: 1, width: 1, height: 1, name: "transport-belt", direction: 4 };
  const layout = { tiles: [], entities: [belt, { ...belt, name: "boiler", x: 4, width: 3, height: 2 }] };
  drawLibrary(ctx, layout, { x: 0, y: 0, scale: .25 }, 100, 100);
  assert.deepEqual(calls.filter(([op]) => op === "fillRect").length, 2);
  calls.length = 0;
  drawLibrary(ctx, layout, { x: 0, y: 0, scale: 10 }, 100, 100);
  assert.deepEqual(calls.find(([op]) => op === "strokeRect"), ["strokeRect", 2.5, 0, 3, 2]);
  assert.ok(calls.some(([op, angle]) => op === "rotate" && angle === Math.PI/2));
  assert.equal(drawLibrary(ctx, layout, { x: 6, y: 0, scale: 10 }, 100, 100).length, 0);
});

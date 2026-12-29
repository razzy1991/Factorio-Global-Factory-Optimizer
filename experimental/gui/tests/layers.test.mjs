import test from "node:test";
import assert from "node:assert/strict";
import { formatLayers, LAYERS, parseLayers } from "../src/layers.mjs";

test("there are exactly six layers", () => {
  assert.deepEqual(LAYERS.map((l) => l.id), ["terrain", "resources", "structures", "districts", "labels", "grid"]);
});

test("every layer is on when the URL says nothing", () => {
  assert.equal(parseLayers("").size, 6);
  assert.equal(parseLayers("#other=1").size, 6);
});

test("each single toggle survives the URL", () => {
  for (const { id } of LAYERS) {
    const on = new Set(LAYERS.map((l) => l.id));
    on.delete(id);
    assert.deepEqual(parseLayers(formatLayers(on)), on);
  }
});

test("all layers off is kept, not reset", () => {
  assert.equal(parseLayers(formatLayers(new Set())).size, 0);
});

test("unknown layer names in the URL are ignored", () => {
  assert.deepEqual(parseLayers("#layers=grid,nonsense"), new Set(["grid"]));
});

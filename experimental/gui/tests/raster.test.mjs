import test from "node:test";
import assert from "node:assert/strict";
import { buildRasters, CHUNK, COLORS, SparseRaster } from "../src/raster.mjs";
import { districtAt, tileInfo } from "../src/hit.mjs";

test("rectangles fill whole tiles, across chunk edges and at negative coordinates", () => {
  const r = new SparseRaster();
  r.fill(-2, CHUNK - 1, 4, 2, 7);
  for (const [x, y] of [[-2, CHUNK - 1], [1, CHUNK], [-1, CHUNK], [0, CHUNK - 1]]) assert.equal(r.get(x, y), 7, `${x},${y}`);
  for (const [x, y] of [[-3, CHUNK], [2, CHUNK], [0, CHUNK + 1], [0, CHUNK - 2]]) assert.equal(r.get(x, y), 0, `${x},${y}`);
  assert.equal(r.chunks.size, 4);
});

const map = {
  bounds: { min_x: 0, min_y: 0, max_x: 32, max_y: 32 },
  // Obstacles listed first on purpose. Generated land must not hide them.
  terrain: [{ kind: "water", x: 2, y: 2, width: 3, height: 1 }, { kind: "generated", x: 0, y: 0, width: 32, height: 32 }],
  resources: [{ x: 5, y: 5, name: "iron-ore", amount: 1200 }, { x: 6, y: 5, name: "mystery-ore", amount: null }],
  structures: [{ kind: "rails", name: "straight-rail", x: 8, y: 8, width: 2, height: 2 },
    { kind: "reserved", name: "zones", x: 0, y: 0, width: 20, height: 20 }],
};

test("water is drawn above generated land whatever the order", () => {
  const { terrain } = buildRasters(map);
  assert.equal(terrain.get(3, 2), COLORS.terrain.water);
  assert.equal(terrain.get(3, 3), COLORS.terrain.generated);
  assert.equal(terrain.get(40, 0), 0);
});

test("unknown resources get a visible fallback colour", () => {
  const { resources } = buildRasters(map);
  assert.equal(resources.get(5, 5), COLORS.resources["iron-ore"]);
  assert.equal(resources.get(6, 5), COLORS.resources.other);
});

test("a reserved zone does not hide the structures inside it", () => {
  const { structures } = buildRasters(map);
  assert.equal(structures.get(8, 8), COLORS.structures.rails);
  assert.equal(structures.get(1, 1), 0);
});

test("pointing at a tile names what is there", () => {
  assert.deepEqual(tileInfo(map, 5.4, 5.9), ["Iron ore 1,200", "Zones (reserved)"]);
  assert.deepEqual(tileInfo(map, 9.9, 9.9), ["Straight rail", "Zones (reserved)"]);
  assert.deepEqual(tileInfo(map, 3.5, 2.5), ["Zones (reserved)", "Water"]);
  assert.deepEqual(tileInfo(map, 100, 100), ["Unknown land"]);
});

test("a click selects the placed district under it, excluding its far edge", () => {
  const placements = [{ id: "a", status: "unplaced", x: null }, { id: "b", status: "placed", x: 10, y: 10, width: 5, height: 5 }];
  assert.equal(districtAt(placements, 10, 14.9), "b");
  assert.equal(districtAt(placements, 15, 12), null);
});

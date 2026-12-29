import test from "node:test";
import assert from "node:assert/strict";
import { fitBounds, gridStep, knownBounds, MAX_SCALE, MIN_SCALE, panBy, screenToWorld, visibleBounds, worldToScreen, zoomAt } from "../src/viewport.mjs";

const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} is not ${b}`);

test("world x grows right and world y grows down on screen", () => {
  const view = { x: -10, y: -20, scale: 2 };
  assert.deepEqual(worldToScreen(view, -10, -20), { x: 0, y: 0 });
  assert.deepEqual(worldToScreen(view, 0, 0), { x: 20, y: 40 });
});

test("screen to world reverses world to screen", () => {
  const view = { x: -123.5, y: 77, scale: 3.7 };
  const s = worldToScreen(view, 41.25, -9);
  const w = screenToWorld(view, s.x, s.y);
  close(w.x, 41.25);
  close(w.y, -9);
});

test("dragging right moves the map right", () => {
  assert.deepEqual(panBy({ x: 0, y: 0, scale: 2 }, 10, -4), { x: -5, y: 2, scale: 2 });
});

test("zoom keeps the tile under the pointer in place", () => {
  const view = { x: 5, y: 9, scale: 1.5 };
  const before = screenToWorld(view, 300, 120);
  const after = screenToWorld(zoomAt(view, 300, 120, 2.2), 300, 120);
  close(after.x, before.x);
  close(after.y, before.y);
});

test("zoom stops at both limits without drifting", () => {
  assert.equal(zoomAt({ x: 0, y: 0, scale: 1 }, 0, 0, 1e9).scale, MAX_SCALE);
  assert.equal(zoomAt({ x: 0, y: 0, scale: 1 }, 0, 0, 1e-9).scale, MIN_SCALE);
  const top = { x: 3, y: 4, scale: MAX_SCALE };
  assert.deepEqual(zoomAt(top, 500, 500, 2), top);
});

test("fit shows the whole map, centred", () => {
  const bounds = { min_x: -100, min_y: -50, max_x: 300, max_y: 50 };
  const view = fitBounds(bounds, 840, 640, 20);
  const a = worldToScreen(view, -100, -50), b = worldToScreen(view, 300, 50);
  close(view.scale, 2);
  close(a.x, 20);
  close(b.x, 820);
  close(a.y, 640 - b.y);
});

test("fit still works before the canvas has a size", () => {
  const view = fitBounds({ min_x: 0, min_y: 0, max_x: 10, max_y: 10 }, 0, 0);
  assert.ok(Number.isFinite(view.x) && view.scale >= MIN_SCALE);
});

test("visible bounds cover the canvas", () => {
  assert.deepEqual(visibleBounds({ x: 1, y: 2, scale: 2 }, 100, 50), { min_x: 1, min_y: 2, max_x: 51, max_y: 27 });
});

test("grid lines never get closer than 48 pixels and use chunk steps", () => {
  assert.equal(gridStep(64), 1);
  assert.equal(gridStep(8), 8);
  assert.equal(gridStep(2), 32);
  for (const scale of [0.05, 0.3, 1, 5, 40]) assert.ok(gridStep(scale) * scale >= 48);
});

test("fit-to-map frames the scanned land, not the empty part of the export", () => {
  const bounds = { min_x: -2000, min_y: -2000, max_x: 2000, max_y: 2000 };
  const terrain = [{ kind: "generated", x: -64, y: 0, width: 32, height: 32 }, { kind: "generated", x: 32, y: 64, width: 32, height: 32 },
    { kind: "tree", x: 900, y: 900, width: 8, height: 8 }];
  assert.deepEqual(knownBounds({ bounds, terrain }), { min_x: -64, min_y: 0, max_x: 64, max_y: 96 });
  assert.deepEqual(knownBounds({ bounds, terrain: [] }), bounds);
});

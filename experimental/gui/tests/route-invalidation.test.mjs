import test from "node:test";
import assert from "node:assert/strict";
import { dropRoutes, invalidateRoutes } from "../src/route-invalidation.mjs";

const tile = (x, y, type) => ({ x, y, type, direction: 4 });
const line = (y) => ({ path: [tile(0, y), tile(1, y), tile(2, y)] });
const row = (n, ...routes) => ({ item: "iron-plate", from: `source-${n}`, to: "sink", routes });
const site = (id, x, y) => ({ id, status: "placed", x, y, width: 1, height: 1 });
const plan = (placements, changed, affected_links = []) => ({ placements, management: { changed, affected_links } });
const tier = { belt: "transport-belt", underground: "underground-belt", splitter: "splitter" };
const proposal = (...rows) => ({ rows, routes: rows.flatMap((r) => r.routes) });

test("link deltas, endpoints, old footprints and new tunnel crossings invalidate only affected routes", () => {
  const last = line(9);
  const start = proposal(row(1, line(1)), row(2, line(2)), row(3, line(3)),
    row(4, { path: [tile(0, 4, "input"), tile(4, 4, "output")] }), row(5, last));
  const old = { placements: [site("mover", 1, 2)] };
  const next = plan([site("mover", 2, 4)], ["mover", "source-3"], [row(1)]);
  const retained = invalidateRoutes(start, old, next, tier);
  assert.equal(retained.invalidated, 4);
  assert.deepEqual(retained.routes, [last]);
  assert.equal(retained.entities.length, 3);
  assert.equal(retained.plan, next);
  assert.deepEqual(invalidateRoutes(retained, next, plan([], [], [row(5)]), tier).routes, []);
});

test("crossing a split leg drops the entire merge while unrelated merge indices are remapped", () => {
  const trunk = (y) => ({ path: [tile(0, y), tile(1, y, "splitter"), tile(2, y)] });
  const feed = (y, route) => ({ path: [tile(0, y + 1)], join: { route, at: 1, side: { x: 1, y: y + 1 } } });
  const start = proposal(row(1, trunk(0)), row(2, feed(0, 0)), row(3, trunk(8)), row(4, feed(8, 2)));
  const retained = invalidateRoutes(start, { placements: [] }, plan([site("new", 2, 1)], ["new"]), tier);
  assert.equal(retained.invalidated, 2);
  assert.equal(retained.routes[1].join.route, 0);
  assert.equal(retained.entities.filter((e) => e.name === "splitter").length, 1);
});

test("a branch falls with the belt it leaves, and with ground its splitter needs", () => {
  const trunk = (y) => ({ path: [tile(0, y), tile(1, y, "splitter"), tile(2, y)] });
  const branch = (y, route) => ({ path: [tile(2, y + 1)], from: { route, at: 1, side: { x: 1, y: y + 1 }, priority: "left" } });
  const start = proposal(row(1, trunk(0)), row(2, branch(0, 0)), row(3, trunk(8)), row(4, branch(8, 2)));
  for (const [x, y] of [[1, 1], [0, 1], [2, 0]]) {      // second half, the tile behind it, the shared belt
    const retained = invalidateRoutes(start, { placements: [] }, plan([site("new", x, y)], ["new"]), tier);
    assert.equal(retained.invalidated, 2);
    assert.equal(retained.routes[1].from.route, 0);
    assert.equal(retained.entities.find((e) => e.name === "splitter").output_priority, "left");
  }
});

test("a placed blueprint drops only the routes under it and keeps the same plan", () => {
  const kept = line(1), current = plan([], []);
  const start = { ...proposal(row(1, kept), row(2, line(5)), row(3, { path: [tile(0, 8, "input"), tile(4, 8, "output")] })), plan: current };
  const retained = dropRoutes(start, [{ x: 2, y: 4, width: 2, height: 6 }], tier);
  assert.equal(retained.invalidated, 2);
  assert.deepEqual(retained.routes, [kept]);
  assert.equal(retained.plan, current);
  assert.equal(dropRoutes(start, [{ x: 40, y: 4, width: 2, height: 6 }], tier).invalidated, 0);
});

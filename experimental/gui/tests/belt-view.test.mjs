import test from "node:test";
import assert from "node:assert/strict";
import { chainText, drawRoutes, routeText, searchText } from "../src/belt-view.mjs";
import { drawEntities } from "../src/entities.mjs";

test("tunnel ends and spans are drawn apart from surface belts", () => {
  const path = [{ x: 0, y: 0, direction: 4 }, { x: 1, y: 0, direction: 4, type: "input" },
    { x: 5, y: 0, direction: 4, type: "output" }, { x: 6, y: 0, direction: 4 }];
  for (const scale of [1, 12]) {
    const fills = [], dashes = [], lines = [];
    let fillStyle;
    const ctx = new Proxy({}, {
      get: (_, name) => ({ fillRect: (x, y, w, h) => w === h && fills.push(fillStyle), setLineDash: (d) => dashes.push(d),
        lineTo: (...p) => lines.push(p) })[name] ?? (() => {}),
      set: (_, name, value) => { if (name === "fillStyle") fillStyle = value; return true; },
    });
    drawRoutes(ctx, [{ path }], (x, y) => ({ x: x * scale, y: y * scale }), scale);
    const tiles = fills;
    assert.equal(tiles.length, 4);
    assert.equal(new Set(tiles).size, 3);                  // surface, entrance, exit
    assert.equal(tiles[0], tiles[3]);
    assert.deepEqual(dashes.at(-1), []);
    assert.ok(dashes.some((d) => d.length));
    assert.ok(lines.some(([x, y]) => x === 5.5 * scale && y === .5 * scale));
  }
});

test("bridge belts between modules stand out from the modules' own belts", () => {
  const colors = (bridge) => {
    const seen = [];
    const ctx = new Proxy({}, { get: () => () => {}, set: (_, name, value) => { if (name === "fillStyle") seen.push(value); return true; } });
    drawEntities(ctx, { layout: { reserves: [], entities: [{ name: "transport-belt", x: .5, y: .5, direction: 12, bridge }] } }, [0, 0, 10], 8);
    return seen;
  };
  assert.notDeepEqual(colors(true), colors(undefined));
});

test("the report names lengths, tunnels, each module's share and the busiest belt", () => {
  const route = { path: Array(130), length: 131, undergrounds: 1 };
  assert.equal(routeText([route]), "130 belts · 131 tiles · 1 underground pair");
  assert.equal(routeText([route, { path: Array(10), length: 10, undergrounds: 0 }]), "130 + 10 belts · 131 + 10 tiles · 1 underground pair");
  assert.equal(routeText([]), "No route");
  const modules = [[4, 270, 900], [3, 270, 630], [2, 270, 360], [1, 90, 90], [0, 0, 0]]
    .map(([module, served, load]) => ({ module, demand: 270, served, load }));
  assert.equal(chainText({ kind: "in", limit: 900, modules }),
    "5 joined modules from the entry · 270/270, 270/270, 270/270, 90/270, 0/270 · busiest belt 900 of 900");
  assert.match(chainText({ kind: "out", limit: 900, modules }), /^5 joined modules towards the exit/);
  assert.equal(searchText({ orders: 5, visited: 12909, limited: false }), "5 link orders tried · 12,909 search steps");
  assert.equal(searchText({ orders: 1, visited: 7, limited: true }), "1 link order tried · 7 search steps · stopped by the search limit");
});

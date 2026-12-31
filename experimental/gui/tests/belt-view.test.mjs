import test from "node:test";
import assert from "node:assert/strict";
import { chainText, drawRoutes, routeText, searchText, unmetText } from "../src/belt-view.mjs";
import { beltColor, drawEntities } from "../src/entities.mjs";

const recorder = () => {
  const fills = [], dashes = [], lines = [];
  let fillStyle;
  const ctx = new Proxy({}, {
    get: (_, name) => ({ fillRect: (x, y, w, h) => fills.push([fillStyle, w, h]), setLineDash: (d) => dashes.push(d),
      lineTo: (...p) => lines.push(p) })[name] ?? (() => {}),
    set: (_, name, value) => { if (name === "fillStyle") fillStyle = value; return true; },
  });
  return { ctx, fills, dashes, lines };
};
const colors = (fills) => fills.map(([color]) => color);

test("tunnel ends, spans and splitters are drawn apart from surface belts", () => {
  const belts = [{ name: "fast-transport-belt", x: .5, y: .5, direction: 4 },
    { name: "fast-underground-belt", x: 1.5, y: .5, direction: 4, type: "input", to: { x: 5.5, y: .5 } },
    { name: "fast-underground-belt", x: 5.5, y: .5, direction: 4, type: "output" },
    { name: "fast-splitter", x: 6.5, y: 1, direction: 4 }];
  for (const scale of [1, 12]) {
    const { ctx, fills, dashes, lines } = recorder(), size = Math.max(2, scale);
    drawRoutes(ctx, belts, (x, y) => ({ x: x * scale, y: y * scale }), scale);
    const bodies = fills.filter(([, w, h]) => h === size && w >= size);
    assert.equal(bodies.length, 4);
    assert.equal(new Set(colors(bodies)).size, 4);
    assert.deepEqual(bodies.map(([, w]) => w / size), [1, 1, 1, 2]);      // a splitter is two tiles across the flow
    assert.deepEqual(dashes.at(-1), []);
    assert.ok(dashes.some((d) => d.length));
    assert.ok(lines.some(([x, y]) => x === 5.5 * scale && y === .5 * scale));
  }
});

test("every tier has its own color on routes and inside modules", () => {
  const seen = ["", "fast-", "express-", "turbo-"].map((prefix) => {
    const route = recorder(), module = recorder(), belt = { name: prefix + "transport-belt", x: .5, y: .5, direction: 0 };
    drawRoutes(route.ctx, [belt], (x, y) => ({ x, y }), 1);
    drawEntities(module.ctx, { layout: { reserves: [], entities: [{ ...belt, name: "transport-belt" }] } }, [0, 0, 10], 8,
      (e) => ({ ...e, name: belt.name }));
    assert.equal(colors(route.fills)[0], beltColor(belt.name));
    assert.ok(colors(module.fills).includes(beltColor(belt.name)));
    return beltColor(belt.name);
  });
  assert.equal(new Set(seen).size, 4);
});

test("splitters inside a district cover two tiles in every tier", () => {
  for (const name of ["splitter", "fast-splitter"]) {
    const { ctx, fills } = recorder();
    drawEntities(ctx, { layout: { reserves: [], entities: [{ name, x: 1, y: .5, direction: 0 }] } }, [0, 0, 10], 8);
    assert.equal(fills[0][1], 2);
  }
});

test("bridge belts between modules stand out from the modules' own belts", () => {
  const shades = (bridge) => {
    const seen = [];
    const ctx = new Proxy({}, { get: () => () => {}, set: (_, name, value) => { if (name === "fillStyle") seen.push(value); return true; } });
    drawEntities(ctx, { layout: { reserves: [], entities: [{ name: "transport-belt", x: .5, y: .5, direction: 12, bridge }] } }, [0, 0, 10], 8);
    return seen;
  };
  assert.notDeepEqual(shades(true), shades(undefined));
});

test("the report names lengths, tunnels, each module's share and the busiest belt", () => {
  const route = { path: Array(130), length: 131, undergrounds: 1 };
  assert.equal(routeText([route]), "130 belts · 131 tiles · 1 underground pair");
  assert.equal(routeText([route, { path: Array(10), length: 10, undergrounds: 0 }]), "130 + 10 belts · 131 + 10 tiles · 1 underground pair");
  assert.equal(routeText([]), "No route");
  assert.equal(routeText([{ ...route, join: {} }]), "130 belts · 131 tiles · 1 underground pair · 1 splitter");
  assert.match(routeText([{ ...route, from: {}, join: {} }, { ...route, from: {} }]), /3 splitters$/);
  assert.equal(unmetText({ belt: 450, port: 1200.5 }), "1,200.5 port availability, 450 belt capacity");
  assert.equal(unmetText({}), "");
  const modules = [[4, 270, 900], [3, 270, 630], [2, 270, 360], [1, 90, 90], [0, 0, 0]]
    .map(([module, served, load]) => ({ module, demand: 270, served, load }));
  assert.equal(chainText({ kind: "in", limit: 900, modules }),
    "5 joined modules from the entry · 270/270, 270/270, 270/270, 90/270, 0/270 · busiest belt 900 of 900");
  assert.match(chainText({ kind: "out", limit: 900, modules }), /^5 joined modules towards the exit/);
  assert.equal(searchText({ orders: 5, visited: 12909, limited: false }), "5 link orders tried · 12,909 search steps");
  assert.equal(searchText({ orders: 1, visited: 7, limited: true }), "1 link order tried · 7 search steps · stopped by the search limit");
});

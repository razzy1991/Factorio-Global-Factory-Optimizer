import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { advise, beltTiers, connections, currentRoutes, defaultTier, ports, proposals, routeBelts, routeJob, tierEntity }
  from "../src/belts.mjs";
import { findPath, key, mergePoints, occupancy, splitPoints, steps } from "../src/belt-grid.mjs";

const rect = (x, y, width, height, kind = "generated") => ({ x, y, width, height, kind });
const world = () => ({ terrain: [rect(-10, -10, 70, 50)], resources: [], structures: [] });
function fixture(count = 1, requested = 900) {
  const flow = { item: "plate", rate: requested, medium: "belt" };
  const districts = [
    { id: "a", inputs: [], outputs: [flow] },
    { id: "b", inputs: [{ ...flow }], outputs: [] },
  ];
  const placements = districts.map(({ id }, i) => ({
    id, status: "placed", x: i * 26, y: 0, width: 12, height: 12, orientation: 0,
    layout: { ports: Array.from({ length: count }, (_, n) => ({
      kind: i ? "in" : "out", items: ["plate"], medium: "belt",
      position: [i ? 4 : 8, 5.5 + n], normal: [i ? -1 : 1, 0],
    })) },
  }));
  return { placements, districts: { districts, policy: { belt: 900 },
    links: [{ from: "a", to: "b", item: "plate", rate: requested }] } };
}
const [basic, fast, express, turbo] = beltTiers(900, { "turbo-transport-belt": 3600 });
const run = (plan, map = world(), tier = basic) => routeBelts(plan, map, {}, tier).rows[0];

test("straight access runs, exact tile directions and endpoint normals", () => {
  const plan = fixture(), path = run(plan).routes[0].path;
  assert.deepEqual(path, Array.from({ length: 22 }, (_, i) => ({ x: 8 + i, y: 5, direction: 4 })));
  const port = plan.placements[1].layout.ports[0];
  for (const change of [{ kind: "out" }, { items: ["ore"] }, { items: ["plate", "ore"] },
    { medium: "fluid" }, { normal: [1, 0] }]) {
    plan.placements[1].layout.ports[0] = { ...port, ...change };
    assert.equal(run(plan).connected, 0);
  }
});

test("curves avoid water, footprints and earlier paths deterministically", () => {
  const map = world(), plan = fixture(2, 1800);
  map.terrain.push(rect(17, 3, 3, 5, "water"));
  plan.placements.push({ ...rect(21, 3, 2, 12), status: "placed", id: "other" });
  const row = run(plan, map);
  assert.deepEqual(run(plan, map), row);
  assert.equal(row.routes.length, 2);
  const used = new Set();
  for (const { path } of row.routes) {
    assert.ok(path.some((t) => t.direction !== 4));
    path.forEach((p, i) => {
      assert.ok(!used.has(key(p)));
      used.add(key(p));
      assert.ok(!(p.x >= 17 && p.x < 20 && p.y >= 3 && p.y < 8));
      assert.ok(!(p.x >= 21 && p.x < 23 && p.y >= 3 && p.y < 15));
      const [dx, dy] = steps[p.direction / 4];
      if (path[i + 1]) assert.deepEqual([p.x + dx, p.y + dy], [path[i + 1].x, path[i + 1].y]);
    });
  }
});

test("protected strips, unknown terrain, structures, resource tiles and cliff policy", () => {
  const map = world();
  map.terrain.push(rect(0, 0, 1, 1, "cliff"), rect(1, 0, 1, 1, "tree"), rect(2, 0, 1, 1, "rock"));
  map.structures.push(rect(8, 5, 1, 1, "reserved"), rect(20, 4, 1, 1, "rails"));
  map.resources.push({ x: 3, y: 0 });
  const grid = occupancy(map, []);
  for (const [x, y] of [[0, 0], [3, 0], [14, 4], [60, 5]]) assert.ok(!grid.free({ x, y }));
  for (const x of [1, 2]) assert.ok(grid.free({ x, y: 0 }));
  assert.ok(occupancy(map, [], { allow_cliff_removal: true }).free({ x: 0, y: 0 }));
  assert.equal(run(fixture(), map).connected, 0);
});

test("parallel requirements, tier, endpoint load and remaining demand", () => {
  const plan = fixture(2, 1500);
  const slow = run(plan), quick = run(plan, world(), fast);
  assert.deepEqual([slow.required, slow.connected, slow.routes.length], [2, 1500, 2]);
  assert.deepEqual([quick.required, quick.connected, quick.routes.length], [1, 1500, 2]);      // basic belts at both ends
  plan.placements[1].layout.ports.pop();
  plan.placements[1].layout.ports[0].capacity = 270;
  const partial = run(plan);
  assert.deepEqual([partial.connected, partial.unmet], [270, 1230]);
  assert.deepEqual(partial.shortfalls.map((s) => [s.kind, s.rate]), [["fixed-belt", 1230]]);
});

test("supply and demand are consumed once, including achievable production limits", () => {
  const plan = fixture();
  plan.districts.links.unshift({ ...plan.districts.links[0], rate: 300 });
  plan.districts.links.push({ ...plan.districts.links[0] });
  plan.production = { required: { products: { plate: { operating: "900" } } },
    achievable: { products: { plate: { operating: "901/2" } } } };
  assert.deepEqual(connections(plan).map((r) => [r.requested, r.allocated]), [[300, 300], [600, 150.5]]);
  plan.districts.links.shift();
  const row = run(plan);
  assert.equal(row.connected, 450.5);
  assert.match(row.reason, /supply/);
});

// Site b as a row of repeated modules behind one entry. Loads follow the flow, outermost module first.
function chained(repeats, planned, { last = 1, requested = 900, kind = "in" } = {}) {
  const plan = fixture(1, requested), i = kind === "in" ? 1 : 0, site = plan.placements[i];
  const modules = Array.from({ length: repeats }, (_, n) => kind === "in" ? n : repeats - 1 - n);
  if (kind === "in") modules.reverse();
  site.layout.ports[0].modules = modules;
  site.schematic = { repeats, last_utilization: last,
    ports_required: [{ item: "plate", kind, ports: 1, planned, capacity: 900 }] };
  return plan;
}

test("an unjoined inner module stays unreachable and a partial last module caps its own port", () => {
  const site = fixture().placements[0];
  site.layout.ports = [{ ...site.layout.ports[0], position: [5, 5.5], modules: [0] },
    { ...site.layout.ports[0], modules: [1] }];
  site.schematic = { repeats: 2, last_utilization: .5,
    ports_required: [{ item: "plate", kind: "out", ports: 1, planned: 180, capacity: 900 }] };
  assert.deepEqual(ports(site, 900, basic).map((p) => p.capacity), [90]);
});

test("a chain under, at and over one belt", () => {
  const under = run(chained(3, 200)), at = run(chained(5, 180)), over = run(chained(5, 270, { requested: 1350 }));
  assert.deepEqual([under.connected, under.unmet], [600, 300]);
  assert.deepEqual([at.connected, at.unmet, at.reason], [900, 0, ""]);
  assert.deepEqual([over.connected, over.unmet], [900, 450]);
  assert.deepEqual(over.shortfalls.map((s) => [s.kind, s.rate]), [["belt", 450]]);
  assert.match(over.reason, /900 of 900/);
  const [chain] = over.routes[0].chains;
  assert.deepEqual(chain.modules, [
    { module: 4, demand: 270, served: 270, load: 900 }, { module: 3, demand: 270, served: 270, load: 630 },
    { module: 2, demand: 270, served: 270, load: 360 }, { module: 1, demand: 270, served: 90, load: 90 },
    { module: 0, demand: 270, served: 0, load: 0 }]);
  assert.equal(chain.limit, 900);
});

test("the logistics tier sets the belts inside schematic modules and their bridges", () => {
  // Two basic outputs feed one chain, whose own belts are the only other limit.
  const plan = chained(5, 270, { requested: 1350 });
  plan.placements[0].layout.ports = fixture(2).placements[0].layout.ports;
  for (const [tier, connected, limit] of [[basic, 900, 900], [fast, 1350, 1800], [express, 1350, 2700]]) {
    const row = run(plan, world(), tier);
    assert.deepEqual([row.connected, row.routes[0].chains[0].limit], [connected, limit], tier.name);
  }
  const [entry] = ports(plan.placements[1], 900, fast);
  assert.deepEqual([entry.capacity, entry.limit, entry.demand], [1350, 1800, 1350]);
  plan.placements[1].schematic.ports_required[0].capacity = 450;      // one lane of a shared belt
  assert.deepEqual([basic, fast].map((t) => ports(plan.placements[1], 900, t)[0].limit), [450, 900]);
});

test("a checked bank keeps its basic belt in every tier", () => {
  const plan = chained(5, 270, { requested: 1350 }), [bank] = plan.placements;
  bank.catalog = { index: 0, core: [4, 4], access: 4 };
  for (const tier of [basic, fast, express]) {
    assert.deepEqual(ports(bank, 900, tier).map((p) => [p.capacity, p.tiered]), [[900, false]]);
    assert.equal(run(plan, world(), tier).connected, 900);
  }
  assert.deepEqual(run(plan).shortfalls.map((s) => s.kind), ["belt"]);          // both ends full, the chain is asked first
  const [short] = run(plan, world(), fast).shortfalls;
  assert.deepEqual([short.kind, short.rate], ["fixed-belt", 450]);
  assert.match(short.reason, /basic belt .*a is full at 900/i);
});

test("a partial last module takes less, at whichever end of the chain it sits", () => {
  const input = run(chained(3, 270, { last: .5 }));
  assert.equal(input.connected, 675);
  assert.deepEqual(input.routes[0].chains[0].modules.map((m) => [m.module, m.served]), [[2, 135], [1, 270], [0, 270]]);
  const output = run(chained(3, 270, { last: .5, kind: "out" }));
  assert.equal(output.connected, 675);
  assert.deepEqual(output.routes[0].chains[0].modules.map((m) => [m.module, m.load]), [[2, 135], [1, 405], [0, 675]]);
});

test("an output chain fills its belt from the far end and leaves the rest unmet", () => {
  const [chain] = run(chained(4, 300, { requested: 1200, kind: "out" })).routes[0].chains;
  assert.deepEqual(chain.modules.map((m) => [m.served, m.load]), [[300, 300], [300, 600], [300, 900], [0, 900]]);
});

const wide = () => open(-20, -40, 90, 110);
// Several districts supplying one chain. Rates in items/min, one site each, stacked at the given rows.
function merging(rates, { repeats = 5, planned = 270, rows = [0, 20, -20, 40] } = {}) {
  const plan = chained(repeats, planned, { requested: rates[0] });
  plan.districts.districts[1].inputs[0].rate = rates.reduce((a, b) => a + b);
  rates.slice(1).forEach((rate, i) => {
    const id = "c" + i;
    plan.districts.districts.push({ id, inputs: [], outputs: [{ item: "plate", rate, medium: "belt" }] });
    plan.placements.push({ ...structuredClone(plan.placements[0]), id, y: rows[i + 1] });
    plan.districts.links.push({ from: id, to: "b", item: "plate", rate });
  });
  return plan;
}

test("at one full belt a second source stays unmet, names belt capacity and is not counted twice", () => {
  const { rows, routes, totals } = routeBelts(merging([900, 450]), wide(), {}, basic);
  assert.deepEqual(rows.map((r) => [r.connected, r.unmet]), [[900, 0], [0, 450]]);
  assert.deepEqual(rows[1].shortfalls.map((s) => s.kind), ["belt"]);
  assert.equal(routes.length, 1);
  assert.deepEqual([totals.requested, totals.connected, totals.unmet], [1350, 900, { belt: 450 }]);
});

test("two and three sources merge into one chain through splitters", () => {
  for (const rates of [[900, 450], [600, 450, 300]]) {
    const plan = merging(rates), result = routeBelts(plan, wide(), {}, fast);
    assert.deepEqual(result.rows.map((r) => [r.connected, r.reason]), rates.map((r) => [r, ""]));
    assert.equal(result.connected, 1350);
    assert.equal(result.routes.filter((r) => r.join).length, rates.length - 1);
    const trunk = result.routes.find((r) => !r.join);
    assert.equal(trunk.loads.at(-1), 1350);
    assert.deepEqual(trunk.chains[0].modules.map((m) => m.served), [270, 270, 270, 270, 270]);
    assert.equal(result.routes.filter((r) => r.chains.length).length, 1);      // the chain is reported once
    const { splitters } = checkFlow(plan, result, fast);
    assert.equal(splitters, rates.length - 1);
    assert.deepEqual(routeBelts(plan, wide(), {}, fast).routes, result.routes);
  }
});

test("a merge respects the room left on the belt and in the modules", () => {
  const full = routeBelts(merging([900, 900, 900], { planned: 540 }), wide(), {}, fast);
  assert.deepEqual(full.rows.map((r) => r.connected), [900, 900, 0]);
  assert.deepEqual(full.rows[2].shortfalls.map((s) => [s.kind, s.rate]), [["belt", 900]]);
  const partly = routeBelts(merging([900, 900], { planned: 200 }), wide(), {}, fast);
  assert.deepEqual(partly.rows.map((r) => r.connected), [900, 100]);
  assert.deepEqual(partly.rows[1].shortfalls.map((s) => [s.kind, s.rate]), [["module", 800]]);
});

test("two outputs of one district may share its belt", () => {
  const plan = chained(5, 270, { requested: 1350 });
  plan.placements[0].layout.ports = fixture(2).placements[0].layout.ports;
  const result = routeBelts(plan, wide(), {}, fast);
  assert.deepEqual([result.rows[0].connected, result.rows[0].routes.length], [1350, 2]);
  assert.equal(checkFlow(plan, result, fast).splitters, 1);
});

// Banks on the left, chains on the right. `needs` is what each chain uses, filled from the banks in order as the engine does.
function supplied(banks, needs) {
  const plan = chained(5, 1), [bank, chain] = plan.placements, left = [...banks];
  const flow = (rate) => [{ item: "plate", rate, medium: "belt" }];
  const load = (rate) => ({ ...chain.schematic, ports_required: chain.schematic.ports_required.map((r) => ({ ...r, planned: rate / 5 })) });
  plan.placements = [...banks.map((_, i) => ({ ...structuredClone(bank), id: "s" + i, y: i * 24 - 24 })),
    ...needs.map((n, i) => ({ ...structuredClone(chain), id: "d" + i, x: 46, y: i * 24 - 24, schematic: load(n) }))];
  plan.districts.districts = [...banks.map((n, i) => ({ id: "s" + i, inputs: [], outputs: flow(n) })),
    ...needs.map((n, i) => ({ id: "d" + i, inputs: flow(n), outputs: [] }))];
  plan.districts.links = needs.flatMap((n, to) => banks.flatMap((_, from) => {
    const rate = Math.min(n, left[from]);
    n -= rate;
    left[from] -= rate;
    return rate > 0 ? [{ from: "s" + from, to: "d" + to, item: "plate", rate }] : [];
  }));
  return plan;
}
const field = () => open(-40, -60, 200, 220);

test("one output feeds two destinations through one splitter", () => {
  const plan = supplied([900], [450, 450]), result = routeBelts(plan, field(), {}, fast);
  assert.deepEqual(result.rows.map((r) => [r.connected, r.reason]), [[450, ""], [450, ""]]);
  const { splitters } = checkFlow(plan, result, fast), branch = result.routes.find((r) => r.from);
  assert.equal(splitters, 1);
  assert.equal(result.routes[branch.from.route].loads[0], 900);      // the shared stretch carries both
  assert.equal(result.routes[branch.from.route].loads.at(-1), 450);
  assert.deepEqual(delivery(plan, result, fast), { d0: 450, d1: 450 });
});

test("one output feeds both entries of a module with two lanes", () => {
  const plan = supplied([450], [450]), [, site] = plan.placements;
  site.schematic.ports_required[0].planned = 225;
  site.layout.ports = [0, 5].map((n) => ({ ...site.layout.ports[0], modules: [0], position: [4, 2.5 + n] }));
  site.schematic.repeats = 1;
  const result = routeBelts(plan, field(), {}, fast);
  assert.deepEqual(result.rows.map((r) => [r.connected, r.routes.length]), [[450, 2]]);
  checkFlow(plan, result, fast);
});

test("splitter priorities deliver unequal rates that even splitters would not", () => {
  const plan = supplied([900, 900], [1200, 600]), result = routeBelts(plan, field(), {}, fast);
  assert.equal(result.totals.connected, 1800);
  checkFlow(plan, result, fast);
  assert.deepEqual(delivery(plan, result, fast), { d0: 1200, d1: 600 });
  const even = { ...result, entities: result.entities.map(({ input_priority, output_priority, ...e }) => e) };
  assert.deepEqual(delivery(plan, even, fast), { d0: 1200, d1: 450 });
});

test("unequal district rates keep their own links, also when supply is short", () => {
  const plan = supplied([900, 900, 360], [1350, 675, 135]);      // copper for circuits at 900, 450 and 90/min
  const full = routeBelts(plan, field(), {}, fast);
  assert.deepEqual(full.rows.map((r) => r.connected), plan.districts.links.map((l) => l.rate));
  checkFlow(plan, full, fast);
  assert.deepEqual(delivery(plan, full, fast), { d0: 1350, d1: 675, d2: 135 });
  plan.production = { required: { products: { plate: { operating: "2160" } } }, achievable: { products: { plate: { operating: "1080" } } } };
  const half = routeBelts(plan, field(), {}, fast);
  assert.equal(half.connected, 1080);
  checkFlow(plan, half, fast);
});

test("a branch without room for its splitter is blocked ground, not a tier or port problem", () => {
  const map = field();
  map.terrain.push(rect(12, -20, 34, 1, "water"), rect(12, -18, 34, 1, "water"));      // both sides of the only belt
  const plan = supplied([900], [450, 450]), results = [fast, express].map((tier) => ({ tier, ...routeBelts(plan, map, {}, tier) }));
  for (const { rows } of results) {
    assert.deepEqual(rows.map((r) => r.connected), [450, 0]);
    assert.deepEqual(rows[1].shortfalls.map((s) => [s.kind, s.rate]), [["geometry", 450]]);
    assert.match(rows[1].reason, /splitter/);
  }
  assert.deepEqual(advise(results, "Fast").rows, [null, null]);
});

test("a branch point needs free ground on the exit side and nothing feeding its idle half", () => {
  const flat = [0, 1, 2].map((x) => ({ x, y: 0, direction: 4 }));
  const starts = (map = open(-5, -5, 20, 20), taken = []) => {
    const grid = occupancy(map, []);
    grid.accept([...flat, ...taken], basic);
    return splitPoints(flat, grid).map((s) => [s.at, s.x, s.y, s.dir, s.side.y]);
  };
  assert.deepEqual(starts(), [[1, 2, -1, 1, -1], [1, 2, 1, 1, 1]]);
  assert.deepEqual(starts(open(-5, -5, 20, 20, rect(2, 1, 1, 1, "water"))).map((s) => s[4]), [-1]);
  assert.deepEqual(starts(undefined, [{ x: 0, y: 1, direction: 4 }]).map((s) => s[4]), [-1]);
});

test("routes keep clear of exits that other links need", () => {
  const map = field(), grid = occupancy(map, []), exit = { x: 5, y: 0 };
  grid.hold([exit]);
  assert.ok(!grid.free(exit));
  assert.ok(grid.under(exit));      // a tunnel may still pass
  grid.open([exit]);
  assert.ok(grid.free(exit));
  // The first link would run straight over the exit of the bank below it.
  const plan = supplied([900, 900], [900, 900]);
  plan.placements[1].y = plan.placements[0].y + 12;
  const result = routeBelts(plan, map, {}, fast), port = ports(plan.placements[1], 900, fast)[0];
  assert.equal(result.connected, 1800);
  for (const r of result.rows[0].routes) assert.ok(!r.path.some((t) => key(t) === key(port)));
  // An ore entry is held too, though nothing connects it yet.
  const ore = supplied([900], [900]);
  ore.placements[0].layout.ports.push({ kind: "in", items: ["ore"], medium: "belt", position: [8, 7.5], normal: [1, 0] });
  ore.districts.districts[0].inputs = [{ item: "ore", rate: 900, medium: "belt" }];
  const entry = ports(ore.placements[0], 900, fast).find((p) => p.item === "ore");
  ore.placements[1].y += 30;
  const routed = routeBelts(ore, map, {}, fast);
  assert.equal(routed.connected, 900);
  assert.ok(!routed.routes[0].path.some((t) => key(t) === key(entry)));
});

test("every direction of flow gives a legal splitter", () => {
  // Turn the whole two-source plan a quarter at a time around the origin.
  const turnRect = (r) => ({ ...r, x: -r.y - r.height, y: r.x, width: r.height, height: r.width });
  let plan = merging([900, 450]), map = wide();
  for (let turn = 0; turn < 4; turn++) {
    const result = routeBelts(plan, map, {}, fast), [splitter] = result.entities.filter((e) => e.name.endsWith("splitter"));
    assert.equal(result.connected, 1350, `turn ${turn}`);
    checkFlow(plan, result, fast);
    assert.equal(splitter.name, "fast-splitter");
    assert.equal(splitter.direction % 4, 0);
    // Two tiles wide across the flow, so exactly one center coordinate is whole.
    assert.equal(Number.isInteger(splitter.direction % 8 ? splitter.y : splitter.x), true);
    assert.equal(Number.isInteger(splitter.direction % 8 ? splitter.x : splitter.y), false);
    map = { ...map, terrain: map.terrain.map(turnRect) };
    plan = { ...plan, placements: plan.placements.map((p) => ({ ...p, ...turnRect(p), layout: { ...p.layout,
      ports: p.layout.ports.map((q) => ({ ...q, position: [p.height - q.position[1], q.position[0]],
        normal: [0 - q.normal[1], q.normal[0]] })) } })) };
  }
});

test("a splitter needs free ground beside the belt and nothing in front of its idle side", () => {
  const flat = [{ x: 0, y: 0, direction: 4 }, { x: 1, y: 0, direction: 4 }, { x: 2, y: 0, direction: 4 }];
  const goals = (path, map = open(-5, -5, 20, 20), sites = [], taken = []) => {
    const grid = occupancy(map, sites);
    grid.accept([...path, ...taken], basic);
    return mergePoints(path, grid).map((g) => [g.at, g.x, g.y, g.dir, g.side.x, g.side.y]);
  };
  assert.deepEqual(goals(flat), [[1, 0, -1, 3, 1, -1], [1, 0, 1, 3, 1, 1]]);
  assert.deepEqual(goals(flat, open(-5, -5, 20, 20, rect(1, 1, 1, 1, "water"))).map((g) => g[5]), [-1]);      // the side tile
  assert.deepEqual(goals(flat, open(-5, -5, 20, 20, rect(0, 1, 1, 1, "water"))).map((g) => g[5]), [-1]);      // its feed
  assert.deepEqual(goals(flat, undefined, [rect(1, 1, 9, 2)]).map((g) => g[5]), [-1]);                       // a district
  assert.deepEqual(goals(flat, undefined, [], [{ x: 2, y: 1, direction: 0 }]).map((g) => g[5]), [-1]);       // would take items
  const bend = [flat[0], { x: 1, y: 0, direction: 8 }, { x: 1, y: 1, direction: 8 }, { x: 1, y: 2, direction: 4 }];
  assert.deepEqual(goals(bend), []);                       // fed or left sideways on every tile
  const tunnel = [flat[0], { x: 1, y: 0, direction: 4, type: "input" }, { x: 4, y: 0, direction: 4, type: "output" },
    { x: 5, y: 0, direction: 4 }, { x: 6, y: 0, direction: 4 }];
  assert.deepEqual([...new Set(goals(tunnel).map((g) => g[0]))], [3]);
});

test("a blocked merge is a geometry problem that no tier is said to solve", () => {
  // The only ground beside the belt is water, from bank to modules.
  const map = open(-20, -40, 90, 110, rect(12, 4, 14, 1, "water"), rect(12, 6, 14, 1, "water"));
  const results = [fast, express].map((tier) => ({ tier, ...routeBelts(merging([900, 450]), map, {}, tier) }));
  for (const { rows } of results) {
    assert.deepEqual(rows.map((r) => r.connected), [900, 0]);
    assert.deepEqual(rows[1].shortfalls.map((s) => [s.kind, s.rate]), [["geometry", 450]]);
    assert.match(rows[1].reason, /splitter/);
  }
  assert.deepEqual(advise(results, "Fast").rows, [null, null]);
});

test("a later route cannot use the ground a splitter needs", () => {
  const grid = occupancy(open(-5, -5, 20, 20), []);
  const path = [0, 1, 2].map((x) => ({ x, y: 0, direction: 4 }));
  grid.accept(path);
  grid.splitter(mergePoints(path, grid)[1]);
  for (const p of [{ x: 1, y: 1 }, { x: 2, y: 1 }]) assert.ok(!grid.free(p));
  assert.ok(grid.free({ x: 0, y: 1 }));
  grid.reset();
  assert.ok(grid.free({ x: 1, y: 1 }));
});

test("a merging belt can tunnel under another belt on its way", () => {
  const plan = merging([900, 450]), map = wide();
  map.structures.push({ ...rect(-20, 15, 90, 1, "structures"), name: "transport-belt" });      // an existing belt in between
  const result = routeBelts(plan, map, {}, fast);
  assert.equal(result.connected, 1350);
  assert.equal(result.routes.find((r) => r.join).undergrounds, 1);
  checkFlow(plan, result, fast);
});

test("tier comparison names the tier that removes a belt limit and nothing else", () => {
  const tiers = [basic, fast, express], names = (plan, selected) => {
    const results = [...proposals(routeJob(plan, wide(), {}, tiers, selected))];
    assert.equal(results[0].tier.name, selected);
    assert.deepEqual(results.map((r) => r.tier.name).sort(), ["Basic", "Express", "Fast"]);
    return advise(results, selected);
  };
  const solved = names(merging([900, 450]), "Basic");
  assert.deepEqual(solved.tiers.map((t) => [t.name, t.connected, t.requested]),
    [["Basic", 900, 1350], ["Fast", 1350, 1350], ["Express", 1350, 1350]]);
  assert.deepEqual(solved.rows.map((r) => r && [r.tier, r.resolved]), [null, ["Fast", true]]);
  assert.equal(solved.enough, "Fast");
  // 2,400/min on one chain needs express. The first tier up is not named.
  const twice = names(merging([900, 900, 600], { planned: 480 }), "Basic");
  assert.deepEqual(twice.rows.map((r) => r && [r.tier, r.resolved]), [null, ["Express", true], ["Express", true]]);
  assert.deepEqual([twice.enough, twice.tiers.map((t) => t.connected)], ["Express", [900, 1800, 2400]]);
  // The belt limit goes away but the modules still cannot take it all.
  const modules = names(merging([900, 900], { planned: 200 }), "Basic");
  assert.deepEqual([modules.rows[1].tier, modules.rows[1].resolved], ["Fast", false]);
  assert.match(modules.rows[1].text, /800.*unmet/);
  assert.deepEqual(names(merging([900, 900], { planned: 200 }), "Fast").rows, [null, null]);
  const never = names(merging([900, 900, 900, 900], { planned: 720 }), "Basic");
  assert.equal(never.enough, null);
  assert.deepEqual(never.rows.map((r) => r && r.tier), [null, null, null, null]);
  assert.match(never.rows[1].text, /No available tier/);
});

test("shortfalls add up to what is unmet, with supply kept apart from transport", () => {
  const plan = merging([900, 900], { planned: 200 });
  plan.production = { required: { products: { plate: { operating: "900" } } }, achievable: { products: { plate: { operating: "600" } } } };
  const { rows } = routeBelts(plan, wide(), {}, fast);
  for (const r of rows) assert.ok(Math.abs(r.shortfalls.reduce((n, s) => n + s.rate, 0) - r.unmet) < 1e-6);
  assert.deepEqual(rows.map((r) => r.shortfalls.map((s) => [s.kind, s.rate])), [[["supply", 300]], [["supply", 300], ["module", 200]]]);
});

test("changing the tier leaves districts, sizes, identities and the plan untouched", () => {
  const plan = merging([900, 450]), before = structuredClone(plan);
  for (const _ of proposals(routeJob(plan, wide(), {}, [basic, fast, express], "Fast")));
  assert.deepEqual(plan, before);
});

test("preview entities carry the tier that was calculated, except inside checked banks", () => {
  const plan = merging([900, 450]), map = wide();
  map.structures.push({ ...rect(-20, 15, 90, 1, "structures"), name: "transport-belt" });
  for (const [tier, prefix] of [[basic, ""], [fast, "fast-"], [express, "express-"]]) {
    const names = new Set(routeBelts(merging([450, 300]), map, {}, tier).entities.map((e) => e.name));
    assert.deepEqual([...names].sort(), ["splitter", "transport-belt", "underground-belt"].map((n) => prefix + n));
    const name = (site) => tierEntity(site, { name: "transport-belt", bridge: true }, tier).name;
    assert.equal(name(plan.placements[1]), prefix + "transport-belt");
    assert.equal(name({ catalog: { index: 0 }, layout: {} }), "transport-belt");
    assert.equal(tierEntity(plan.placements[1], { name: "inserter" }, tier).name, "inserter");
  }
  assert.equal(tierEntity(plan.placements[1], { name: "transport-belt" }, null).name, "transport-belt");
});

test("the reference plan connects every requested item on fast belts and explains the rest on basic ones", () => {
  // The GUI's sample map with stand-in bank drawings. Written by fixtures/standin.py.
  const { plan, map } = JSON.parse(readFileSync(new URL("belt-reference.json", import.meta.url)));
  const sites = structuredClone(plan.placements);
  const results = [...proposals(routeJob(plan, map, {}, [basic, fast, express], "Fast"))];
  const { tiers, rows, enough } = advise(results, "Basic");
  assert.deepEqual(tiers.map((t) => [t.name, t.connected, t.requested, t.unmet]),
    [["Basic", 1800, 2250, { belt: 450 }], ["Fast", 2250, 2250, {}], ["Express", 2250, 2250, {}]]);
  assert.equal(enough, "Fast");
  assert.deepEqual(rows.filter(Boolean).map((r) => [r.tier, r.resolved]), [["Fast", true]]);
  assert.deepEqual(plan.placements, sites);
  const full = routeBelts(plan, map, {}, fast), flow = checkFlow(plan, full, fast);
  assert.deepEqual([full.connected, flow.splitters], [2250, 1]);
  const copper = full.rows.filter((r) => r.item === "copper-plate" && r.connected);
  assert.deepEqual(copper.map((r) => r.connected).sort(), [450, 900]);
});

test("seeded random networks branch and merge legally and deliver every district its rate", () => {
  const maps = Number(process.env.STRESS ?? 250);
  let seed = 11, branches = 0, checked = 0;
  const random = (n) => (seed = seed * 48271 % 2147483647) % n;
  for (let i = 0; i < maps; i++) {
    const map = field(), needs = Array.from({ length: 1 + random(4) }, () => 90 * (1 + random(20)));
    for (let n = 0; n < 30; n++) map.terrain.push(rect(random(90) - 25, random(130) - 40, 1 + random(4), 1 + random(4), "water"));
    if (i % 3 === 0) map.structures.push({ ...rect(13 + random(30), -60, 1, 220, "structures"), name: "transport-belt" });
    let rest = needs.reduce((a, b) => a + b);
    const banks = [];
    for (; rest > 0; rest -= banks.at(-1)) banks.push(Math.min(rest, i % 2 ? 900 : 90 * (2 + random(9))));
    const plan = supplied(banks, needs), tier = [fast, express, turbo][random(3)];
    const result = routeBelts(plan, map, {}, tier), grid = occupancy(map, []);
    checkFlow(plan, result, tier, (p) => grid.free(p));
    branches += result.routes.filter((r) => r.from).length;
    for (const r of result.rows)
      assert.ok(Math.abs(r.connected + r.shortfalls.reduce((n, s) => n + s.rate, 0) - r.requested) < 1e-6);
    if (result.totals.connected < result.totals.requested - 1e-6) continue;
    checked++;
    const got = delivery(plan, result, tier);
    needs.forEach((n, d) => assert.equal(got["d" + d], n, `map ${i}: ${banks} to ${needs}, got ${JSON.stringify(got)}`));
  }
  assert.ok(branches > maps / 4 && checked > maps / 4, `${branches} branches, ${checked} complete`);
});

// STRESS=20000 node --test tests/belts.test.mjs runs more maps.
test("seeded random merges are always legal and never over capacity", () => {
  const maps = Number(process.env.STRESS ?? 250);
  let seed = 7, merged = 0;
  const random = (n) => (seed = seed * 48271 % 2147483647) % n;
  for (let i = 0; i < maps; i++) {
    const map = wide();
    for (let n = 0; n < 25; n++) map.terrain.push(rect(random(80) - 15, random(95) - 35, 1 + random(4), 1 + random(4), "water"));
    if (i % 3 === 0) map.structures.push({ ...rect(13 + random(12), -40, 1, 110, "structures"), name: "transport-belt" });
    const plan = merging([900, 300 + random(600), 300 + random(600)], { planned: 200 + random(400) });
    const tier = [basic, fast, express, turbo][random(4)], result = routeBelts(plan, map, {}, tier);
    const grid = occupancy(map, []), { splitters } = checkFlow(plan, result, tier, (p) => grid.free(p));
    merged += splitters;
    for (const r of result.rows)
      assert.ok(Math.abs(r.connected + r.shortfalls.reduce((n, s) => n + s.rate, 0) - r.requested) < 1e-6);
  }
  assert.ok(merged > maps / 5, `${merged} merges`);
});

test("a port nobody can reach says what stands in the way", () => {
  const plan = chained(2, 270), port = plan.placements[1].layout.ports[0];
  port.position = [6, 5.5];      // two tiles further in, behind a growth bay
  assert.match(run(plan).reason, /growth bay/);
  plan.placements[1].layout.separate = [{ kind: "in", items: ["plate"], reason: "The gap between modules is blocked." }];
  assert.match(run(plan).reason, /not joined · The gap between modules is blocked/);
  port.position = [4, 5.5];
  port.modules = [1];
  const row = run(plan);
  assert.equal(row.connected, 270);
  assert.match(row.reason, /not joined · The gap/);
  plan.placements[1].layout = { ports: [] };
  assert.match(run(plan).reason, /No compatible surface port/);
});

test("the backend's repeated circuit modules expose one reachable entry per lane in both orientations", () => {
  const file = new URL("../../gfoe/fixtures/engine/complete.response.json", import.meta.url);
  const site = JSON.parse(readFileSync(file)).placements.find((p) => p.schematic);
  for (const orientation of [0, 90]) {
    const [width, height] = orientation ? [20, 91] : [91, 20];
    const open = ports({ ...site, orientation, width, height }, 900, basic);
    assert.deepEqual(open.map((p) => [p.item, p.capacity, p.modules.length, p.dir]), [
      ["copper-plate", 900, 5, orientation ? 2 : 1], ["iron-plate", 900, 5, orientation ? 2 : 1],
      ["electronic-circuit", 900, 5, orientation ? 0 : 3]]);
  }
});

test("competing routes cannot cross a committed path and searches are bounded", () => {
  const map = { ...world(), terrain: [rect(0, 0, 9, 9)] }, grid = occupancy(map, []);
  const end = (x, y, dir) => ({ x, y, dir, strip: [] });
  const cross = (left) => findPath(end(4, 0, 2), end(4, 8, 0), grid, { left });     // no tier, so surface only
  assert.match(cross(1).reason, /limit/);
  const first = findPath(end(0, 4, 1), end(8, 4, 3), grid, { left: 100 });
  grid.accept(first.path);
  assert.match(cross(1000).reason, /No path/);
  assert.match(findPath(end(4, 0, 2), end(4, 4, 0), grid, { left: 1 }).reason, /approach blocked/);
});

test("accepted moves, rotations, demand edits and tier changes invalidate proposals", () => {
  const plan = fixture(), proposal = { plan, tier: 900 };
  assert.equal(currentRoutes(proposal, plan, false, 900), proposal);
  for (const change of [{ x: 3 }, { orientation: 90 }, { layout: { ports: [] } }]) {
    const next = structuredClone(plan);
    Object.assign(next.placements[0], change);
    assert.equal(currentRoutes(proposal, next, false, 900), null);
  }
  assert.equal(currentRoutes(proposal, plan, true, 900), null);
  assert.equal(currentRoutes(proposal, plan, false, 1800), null);
  plan.placements[0].orientation = 90;
  assert.equal(run(plan).routes[0].path[0].direction, 8);
});

// Links between small sites. [x, y, dx, dy] is the first tile outside the port and its outward direction.
function network(...links) {
  const placements = [], districts = [];
  const end = (id, kind, item, rate, [x, y, dx, dy]) => {
    placements.push({ id, status: "placed", width: 9, height: 9, orientation: 0,
      x: x + (dx > 0 ? -9 : dx < 0 ? 1 : -4), y: y + (dy > 0 ? -9 : dy < 0 ? 1 : -4),
      layout: { ports: [{ kind, items: [item], medium: "belt", normal: [dx, dy],
        position: [dx ? (dx > 0 ? 5 : 4) : 4.5, dy ? (dy > 0 ? 5 : 4) : 4.5] }] } });
    const flow = [{ item, rate, medium: "belt" }];
    districts.push({ id, inputs: kind === "in" ? flow : [], outputs: kind === "out" ? flow : [] });
  };
  links.forEach(({ from, to, rate = 900 }, i) => {
    end("from" + i, "out", "item" + i, rate, from);
    end("to" + i, "in", "item" + i, rate, to);
  });
  return { placements, districts: { districts, policy: { belt: 900 },
    links: links.map(({ rate = 900 }, i) => ({ from: "from" + i, to: "to" + i, item: "item" + i, rate })) } };
}
const open = (x, y, width, height, ...blocks) =>
  ({ terrain: [rect(x, y, width, height), ...blocks], resources: [], structures: [] });

test("a link keeps its only exit clear of a route that is laid first", () => {
  // The first link would run straight across the second one's exit.
  const plan = network({ from: [0, 0, 1, 0], to: [30, 0, -1, 0] }, { from: [15, 0, 0, 1], to: [15, 20, 0, -1] });
  const { rows } = routeBelts(plan, open(-20, -20, 70, 60), {}, basic, { orders: 1 });
  assert.deepEqual(rows.map((r) => [r.connected, r.reason]), [[900, ""], [900, ""]]);
  assert.ok(!rows[0].routes[0].path.some((t) => key(t) === "15,0"));
});

test("a link that was cut off succeeds after a retry in another order", () => {
  // The first link runs across the only way on from the second one's exit. Surface belts only.
  const plan = network({ from: [0, 0, 1, 0], to: [30, 0, -1, 0] }, { from: [15, -1, 0, 1], to: [15, 20, 0, -1] });
  const map = open(-20, -20, 70, 60, rect(14, -1, 1, 1, "water"), rect(16, -1, 1, 1, "water")), surface = { ...basic, reach: 0 };
  const once = routeBelts(plan, map, {}, surface, { orders: 1 });
  assert.deepEqual(once.rows.map((r) => r.connected), [900, 0]);
  assert.match(once.rows[1].reason, /No path/);
  const { rows, search } = routeBelts(plan, map, {}, surface);
  assert.deepEqual(rows.map((r) => [r.item, r.connected, r.reason]), [["item0", 900, ""], ["item1", 900, ""]]);
  assert.ok(search.orders > 1);
  assert.deepEqual(routeBelts(plan, map, {}, surface).rows, rows);
});

test("at equal throughput the order with fewest entities wins", () => {
  // One gap in a lake. The second link needs it more than the first.
  const map = open(-20, -10, 70, 40, rect(15, -10, 1, 15, "water"), rect(15, 6, 1, 8, "water"),
    rect(0, 7, 14, 1, "water"), rect(17, 7, 14, 1, "water"));
  const plan = network({ from: [0, 9, 1, 0], to: [30, 9, -1, 0] }, { from: [0, 5, 1, 0], to: [30, 5, -1, 0] });
  for (const [i, p] of plan.placements.entries()) {      // thin sites, so both port rows stay clear
    Object.assign(p, { height: 4, y: i < 2 ? 8 : 2 });
    p.layout.ports[0].position[1] = i < 2 ? 1.5 : 3.5;
  }
  const surface = { ...basic, reach: 0 };      // tunnels would solve this in any order
  const once = routeBelts(plan, map, {}, surface, { orders: 1 }), best = routeBelts(plan, map, {}, surface);
  assert.deepEqual([once, best].map((r) => r.rows.map((x) => x.connected)), [[900, 900], [900, 900]]);
  assert.ok(best.count < once.count, `${best.count} < ${once.count}`);
  assert.equal(best.rows[1].routes[0].path.length, 39);
});

test("a path that would cross itself does not end the search", () => {
  // Straight up the corridor meets the goal the wrong way round. Only the way around the lake enters it.
  const search = (...more) => findPath({ x: 5, y: 10, dir: 0, strip: [] }, { x: 5, y: 4, dir: 0, strip: [] },
    occupancy(open(0, 0, 12, 12, rect(6, 3, 1, 9, "water"), rect(2, 3, 3, 6, "water"), ...more), []), { left: 5000 });
  const { path } = search();
  assert.equal(new Set(path.map(key)).size, path.length);
  assert.deepEqual([path[0].y, path.at(-2).y, path.at(-1).y, path.at(-1).direction], [10, 3, 4, 8]);
  assert.match(search(rect(0, 3, 2, 6, "water")).reason, /No path/);
});

test("a budget spent before every order was tried is reported, even when the best result looks final", () => {
  const plan = network({ from: [0, 0, 1, 0], to: [30, 0, -1, 0] }, { from: [15, 0, 0, 1], to: [15, 20, 0, -1] });
  const map = open(-20, -20, 70, 60), first = routeBelts(plan, map, {}, basic, { orders: 1 });
  const { rows, search } = routeBelts(plan, map, {}, basic, { total: first.search.visited });
  assert.ok(rows.every((r) => !r.limited));
  assert.deepEqual([search.orders, search.limited, first.search.limited], [1, true, false]);
});

test("the worker's trimmed job routes exactly like the full plan", () => {
  const plan = chained(5, 270, { requested: 1350 }), map = { ...world(), bounds: {}, dataset_id: "x" };
  for (const p of plan.placements) p.layout.entities = [{ name: "transport-belt" }];
  const job = structuredClone(routeJob(plan, map, {}, [basic, fast], "Basic"));
  assert.ok(!JSON.stringify(job.plan).includes("transport-belt"));
  const strip = ({ ms, tier, ...rest }) => rest, [first] = proposals(job);
  assert.deepEqual(strip(first), strip(routeBelts(plan, map, {}, basic)));
});

test("the whole search is bounded and says when the limit, not the map, stopped it", () => {
  const walled = open(-20, -20, 400, 300, rect(20, -8, 1, 17, "water"));
  const links = Array.from({ length: 6 }, (_, i) => ({ from: [0, 40 * i, 1, 0], to: [300, 40 * i, -1, 0] }));
  const { rows, search } = routeBelts(network(...links), walled, {}, basic, { total: 500, each: 200 });
  assert.ok(search.visited <= 500);
  assert.ok(search.limited);
  assert.ok(rows.some((r) => r.limited && /Search limit/.test(r.reason)));
  // Enclosed by water: the search runs dry, so this is geometry.
  const moat = open(-20, -20, 80, 60, rect(20, -6, 3, 13, "water"), rect(20, -6, 25, 1, "water"), rect(20, 6, 25, 1, "water"));
  moat.terrain.push(rect(44, -6, 1, 13, "water"));
  const row = routeBelts(network({ from: [0, 0, 1, 0], to: [28, 0, -1, 0] }), moat, {}, basic).rows[0];
  assert.deepEqual([row.connected, row.limited], [0, false]);
  assert.match(row.reason, /No path/);
});

// Independent check of a finished path against the rules, tile by tile.
function checkPath(path, tier, blocked = () => false) {
  assert.equal(new Set(path.map(key)).size, path.length);
  let spans = [];
  path.forEach((t, i) => {
    const [dx, dy] = steps[t.direction / 4], next = path[i + 1];
    assert.ok(!blocked(t), "surface tile " + key(t));
    if (t.type === "input") {
      const between = Math.abs(next.x - t.x) + Math.abs(next.y - t.y) - 1;
      assert.equal(next.type, "output");
      assert.equal(next.direction, t.direction);
      assert.ok(between >= 1 && between <= tier.reach, `${between} tiles between ends`);
      assert.deepEqual([next.x, next.y], [t.x + dx * (between + 1), t.y + dy * (between + 1)]);
      if (i) assert.equal(path[i - 1].direction, t.direction);      // fed from behind, never from the side
      spans.push(between);
    } else {
      if (t.type) assert.equal(path[i - 1].type, "input");
      if (next) assert.deepEqual([next.x, next.y], [t.x + dx, t.y + dy]);
    }
  });
  return spans;
}

/**
 * Independent check of a whole result. Builds the world from the reported entities alone, then
 * follows each source by Factorio's rules: belts take items from behind or the sides, tunnels and
 * splitters only from behind, and a splitter offers items to anything in front of either half.
 */
function checkFlow(plan, result, tier, legal = () => true) {
  const world = new Map(), loads = new Map(), delivered = new Map();
  for (const e of result.entities) {
    const across = e.direction % 8 ? [0, 1] : [1, 0], wide = e.name === tier.splitter;
    for (const side of wide ? [-.5, .5] : [0]) {
      const p = { x: Math.floor(e.x + side * across[0]), y: Math.floor(e.y + side * across[1]) };
      assert.ok(!world.has(key(p)), "overlap at " + key(p));
      if (wide) assert.ok(legal(p) && !plan.placements.some((s) => p.x >= s.x && p.y >= s.y && p.x < s.x + s.width && p.y < s.y + s.height));
      world.set(key(p), { e, p, wide });
    }
    assert.ok([tier.belt, tier.underground, tier.splitter].includes(e.name), e.name);
  }
  assert.equal(result.count, result.entities.length);
  const step = (p, direction, n = 1) => ({ x: p.x + n * steps[direction / 4][0], y: p.y + n * steps[direction / 4][1] });
  const takes = (from, direction, to) => {
    if (!to || to.e.direction === (direction + 8) % 16) return false;
    if (to.wide || to.e.type === "input") return to.e.direction === direction;
    return to.e.type !== "output";
  };
  for (const row of result.rows) for (const route of row.routes) {
    // A branch starts at its source's port. `turns` are the splitters where it leaves the belt it shares.
    const turns = new Set();
    let first = route;
    for (; first.from; first = result.routes[first.from.route]) turns.add(key(first.from.side));
    let at = world.get(key(first.path[0])), hops = 0;
    while (at) {
      assert.ok(++hops < 5000, "loop");
      const carry = ({ p }) => loads.set(key(p), (loads.get(key(p)) ?? 0) + route.planned);
      if (!at.wide) carry(at);
      const { direction, type } = at.e;
      let next;
      if (type === "input") {
        for (let n = 1; n <= tier.reach + 1 && !next; n++) {
          const there = world.get(key(step(at.p, direction, n)));
          if (there?.e.name === tier.underground && there.e.direction === direction) next = there;
        }
        assert.equal(next?.e.type, "output");
      } else if (at.wide) {
        const halves = [...world.values()].filter((q) => q.e === at.e), front = (q) => world.get(key(step(q.p, direction)));
        const busy = halves.filter((q) => takes(q.p, direction, front(q)));
        const fed = halves.filter((q) => {      // inputs are belts that run straight in
          const back = world.get(key(step(q.p, direction, -1)));
          return back && back.e.direction === direction && back.e.type !== "input";
        });
        for (const q of halves) if (!fed.includes(q)) {      // nothing may enter an idle half
          const back = world.get(key(step(q.p, direction, -1)));
          assert.ok(!back || !takes(back.p, back.e.direction, q) || key(step(back.p, back.e.direction)) !== key(q.p));
        }
        assert.ok(busy.length === 1 && fed.length === 2 || busy.length === 2 && fed.length === 1, "splitter joins or branches");
        carry(busy.length === 1 ? busy[0] : fed[0]);      // the half everything passes through
        const out = busy.length === 1 ? busy[0] : busy.find((q) => (q !== fed[0]) === busy.some((h) => turns.has(key(h.p))));
        next = front(out);
      } else {
        const there = world.get(key(step(at.p, direction)));
        if (there) assert.ok(takes(at.p, direction, there), "blocked at " + key(at.p));
        next = there;
      }
      if (!next) delivered.set(key(at.p), (delivered.get(key(at.p)) ?? 0) + route.planned);
      at = next;
    }
  }
  for (const [tile, load] of loads) assert.ok(load <= tier.rate + 1e-6, `${load} on ${tile}`);
  // Every end is the belt in front of a real entry, and gets no more than that entry takes.
  const entries = new Map(plan.placements.flatMap((s) => ports(s, plan.districts.policy.belt, tier))
    .filter((p) => p.kind === "in").map((p) => [key(p.strip[0]), p]));
  for (const [tile, load] of delivered) assert.ok(load <= entries.get(tile).capacity + 1e-6, `${load} into ${tile}`);
  assert.ok(Math.abs([...delivered.values()].reduce((a, b) => a + b, 0) - result.connected) < 1e-6);
  for (const route of result.routes) route.path.forEach((t, i) =>
    assert.ok(Math.abs(route.loads[i] - loads.get(key(t))) < 1e-6, `modeled load at ${key(t)}`));
  return { splitters: result.entities.filter((e) => e.name === tier.splitter).length };
}
/**
 * Items/min each district settles at, by Factorio's splitter rules: an even share, what the other side
 * leaves over, or all of it for the priority side. Banks push all they make and modules take all they can.
 */
function delivery(plan, result, tier) {
  const made = new Map(plan.districts.districts.map((d) => [d.id, d.outputs[0]?.rate]));
  const owner = new Map(result.rows.flatMap((row) => row.routes.map((r) => [r, row])));
  const splitters = result.entities.filter((e) => e.name === tier.splitter);
  const entry = (r) => plan.placements.flatMap((s) => ports(s, plan.districts.policy.belt, tier))
    .find((p) => p.kind === "in" && key(p.strip[0]) === key(r.path.at(-1)));
  const arcs = [], nodes = [], ends = new Map(), begins = new Map();
  for (const r of result.routes) {
    const events = result.routes.flatMap((q) => ["from", "join"].flatMap((kind) =>
      q[kind] && result.routes[q[kind].route] === r ? [{ kind, at: q[kind].at, side: q[kind].side, q }] : [])).sort((a, b) => a.at - b.at);
    let arc = { offer: 0, accept: tier.rate };
    arcs.push(arc);
    begins.set(r, arc);
    for (const e of events) {
      const next = { offer: 0, accept: tier.rate }, { x, y, direction } = r.path[e.at], [lx, ly] = steps[(direction / 4 + 3) % 4];
      const left = e.side.x === x + lx && e.side.y === y + ly;
      const body = splitters.find((s) => Math.abs(s.x - (x + e.side.x + 1) / 2) < .1 && Math.abs(s.y - (y + e.side.y + 1) / 2) < .1);
      const priority = body[e.kind === "from" ? "output_priority" : "input_priority"];
      nodes.push({ ...e, trunk: [arc, next], first: priority && ((priority === "left") === left ? "side" : "trunk") });
      arcs.push(arc = next);
    }
    ends.set(r, arc);
  }
  const share = (total, mine, other, first) => first === mine ? total : first ? Math.max(0, total - other) : Math.max(total / 2, total - other);
  const took = (a) => Math.min(a.offer, a.accept);
  for (let n = 0; n < 3000; n++) {
    const now = new Map(arcs.map((a) => [a, {}]));
    for (const r of result.routes) {
      if (!r.from) now.get(begins.get(r)).offer = made.get(owner.get(r).from);
      if (!r.join) now.get(ends.get(r)).accept = entry(r).capacity;
    }
    for (const { kind, q, trunk: [before, after], first } of nodes) {
      const side = kind === "from" ? begins.get(q) : ends.get(q);
      if (kind === "from") {
        now.get(before).accept = Math.min(tier.rate, after.accept + side.accept);
        now.get(after).offer = share(before.offer, "trunk", took(side), first);
        now.get(side).offer = share(before.offer, "side", took(after), first);
      } else {
        now.get(after).offer = Math.min(tier.rate, before.offer + side.offer);
        now.get(before).accept = share(after.accept, "trunk", took(side), first);
        now.get(side).accept = share(after.accept, "side", took(before), first);
      }
    }
    let moved = 0;
    for (const [a, to] of now) for (const k of ["offer", "accept"]) {
      const step = (to[k] - a[k]) / 2;
      moved = Math.max(moved, Math.abs(step));
      a[k] += step;
    }
    if (moved < 1e-9) break;
  }
  const got = {};
  for (const r of result.routes) if (!r.join) {
    const { id } = entry(r).site;
    got[id] = Math.round(((got[id] ?? 0) + took(ends.get(r))) * 1e3) / 1e3;
  }
  return got;
}
const at = (x, y, dir) => ({ x, y, dir, strip: [] });
const lane = (length, ...structures) => ({ terrain: [rect(0, 0, length, 1)], resources: [], structures });
const existing = (name, x, y = 0, width = 1, height = 1) => ({ ...rect(x, y, width, height, "structures"), name });
/** Along a single row of land, so an obstacle can only be passed underneath. */
const along = (map, tier, length = map.terrain[0].width, grid = occupancy(map, [])) =>
  findPath(at(0, 0, 1), at(length - 1, 0, 3), grid, { left: 5000 }, tier);

test("belt tiers carry their span, and turbo needs game data that lists it", () => {
  assert.deepEqual(beltTiers(900).map((t) => [t.name, t.rate, t.reach]),
    [["Basic", 900, 4], ["Fast", 1800, 6], ["Express", 2700, 8]]);
  assert.deepEqual([turbo.name, turbo.rate, turbo.reach, turbo.belt, turbo.underground, turbo.splitter],
    ["Turbo", 3600, 10, "turbo-transport-belt", "turbo-underground-belt", "turbo-splitter"]);
  assert.equal(defaultTier(beltTiers(900)), "Fast");
  assert.equal(defaultTier([basic]), "Basic");
  assert.deepEqual(beltTiers(600, { "transport-belt": 600, "fast-transport-belt": 1500 }).map((t) => t.rate), [600, 1500, 1800]);
});

test("two links cross at a right angle with one underground pair", () => {
  // Sites touch the map edge, so there is no way around the first belt.
  const plan = network({ from: [0, 0, 1, 0], to: [30, 0, -1, 0] }, { from: [15, -10, 0, 1], to: [15, 10, 0, -1] });
  const { rows, routes } = routeBelts(plan, open(-9, -19, 49, 39), {}, basic);
  assert.deepEqual(rows.map((r) => r.connected), [900, 900]);
  const spans = routes.map((r) => checkPath(r.path, basic));
  assert.equal(spans.flat().length, 1);
  assert.equal(routes[0].undergrounds + routes[1].undergrounds, 1);
  const all = routes.flatMap((r) => r.path);
  assert.equal(new Set(all.map(key)).size, all.length);
  assert.deepEqual(routes.map((r) => r.length).sort(), [29, 39]);
});

test("the longest span works in every tier and one more tile does not", () => {
  for (const tier of [basic, fast, express, turbo]) {
    // An existing belt row protects one tile on each side.
    const under = (tiles) => along(lane(tiles + 8, existing("transport-belt", 5, 0, tiles - 2)), tier);
    assert.deepEqual(checkPath(under(tier.reach).path, tier), [tier.reach], tier.name);
    assert.match(under(tier.reach + 1).reason, /No path/, tier.name);
  }
});

test("a pair cannot share its line with another pair of the same tier", () => {
  const pair = (tier, a, b, direction) => [{ ...a, direction, type: "input" }, { ...b, direction, type: "output" }];
  const attempt = (taken, tier) => {
    const grid = occupancy(lane(13), []);
    grid.accept(taken, express);
    return along(lane(13), tier, 13, grid);
  };
  const same = pair(express, { x: 3, y: 0 }, { x: 8, y: 0 }, 4), back = pair(express, { x: 8, y: 0 }, { x: 3, y: 0 }, 12);
  assert.match(attempt(same, express).reason, /No path/);
  assert.match(attempt(back, express).reason, /No path/);
  assert.ok(checkPath(attempt(same, turbo).path, turbo).length);                  // another tier passes through
  const across = pair(express, { x: 3, y: -4 }, { x: 3, y: 0 }, 8);
  assert.deepEqual(checkPath(attempt(across, express).path, express), [1]);       // perpendicular pairs cross
  const grid = occupancy(lane(13), []);
  grid.accept(same, express);
  grid.reset();
  assert.deepEqual(checkPath(along(lane(13), express, 13, grid).path, express), []);
});

test("existing underground belts are never spanned or cut off from their partner", () => {
  for (const name of ["underground-belt", "fast-underground-belt"])
    assert.match(along(lane(12, existing(name, 5)), basic).reason, /No path/);
  assert.match(along(lane(12, { ...existing("fast-underground-belt", 5), kind: "entity_ghosts" }), basic).reason, /No path/);
  // The only crossing lies between two existing ends that may be one express pair.
  const between = (name, tier) => {
    const map = { terrain: [rect(3, 0, 5, 1)], resources: [],
      structures: [existing(name, 1), existing(name, 9), existing("transport-belt", 5)] };
    return findPath(at(3, 0, 1), at(7, 0, 3), occupancy(map, []), { left: 100 }, tier);
  };
  assert.match(between("express-underground-belt", express).reason, /No path/);
  assert.deepEqual(checkPath(between("express-underground-belt", fast).path, fast), [3]);
  assert.deepEqual(checkPath(between("fast-underground-belt", fast).path, fast), [3]);      // too far apart to be a pair
});

test("undergrounds relax no protection except passing under belts", () => {
  const tiles = (kind, name) => ({ ...rect(12, 0, 1, 1, kind), name });
  const wall = (change) => {
    const map = lane(24), grid = (change(map), occupancy(map, []));
    assert.equal(grid.under({ x: 12, y: 0 }), /transport-belt/.test(change.toString()), change.toString());
    return along(map, turbo, 24, grid);
  };
  assert.ok(wall((m) => m.structures.push(existing("fast-transport-belt", 12))).path);
  assert.ok(wall((m) => m.structures.push({ ...existing("transport-belt", 12), kind: "entity_ghosts" })).path);
  for (const change of [
    (m) => m.terrain.push(rect(12, 0, 1, 1, "water")), (m) => m.terrain.push(rect(12, 0, 1, 1, "cliff")),
    (m) => m.resources.push({ x: 12, y: 0 }), (m) => m.structures.push(tiles("reserved", "zones")),
    (m) => m.structures.push(tiles("structures", "pipe")), (m) => m.structures.push(tiles("structures", "splitter")),
    (m) => m.structures.push(tiles("rails", "straight-rail")), (m) => m.structures.push(tiles("enemy_spawners", "biter-spawner")),
  ]) assert.match(wall(change).reason, /No path/, change.toString());
  const reserved = occupancy(lane(24), [], { reserved: [rect(12, 0, 1, 1)] });
  assert.match(along(lane(24), turbo, 24, reserved).reason, /No path/);
  const site = occupancy(lane(24), [rect(12, 0, 1, 1)]);
  assert.match(along(lane(24), turbo, 24, site).reason, /No path/);
  assert.match(along({ ...lane(24), terrain: [rect(0, 0, 12, 1), rect(13, 0, 11, 1)] }, turbo, 24).reason, /No path/);
});

test("surface belts are preferred when a crossing gains nothing", () => {
  const { routes } = routeBelts(network({ from: [0, 0, 1, 0], to: [30, 12, -1, 0] }), open(-20, -20, 70, 60), {}, basic);
  assert.deepEqual([routes[0].undergrounds, routes[0].length], [0, 51]);
  // An existing belt lies on the first row, but turning before it is just as short.
  const map = open(-20, -20, 70, 60);
  map.structures.push(existing("transport-belt", 15, 0));
  const [around] = routeBelts(network({ from: [0, 0, 1, 0], to: [30, 12, -1, 0] }), map, {}, basic).routes;
  assert.deepEqual([around.undergrounds, around.length], [0, 51]);
});

test("a tunnel can start at the port and end at the goal", () => {
  const map = lane(6, existing("transport-belt", 2, 0, 2));
  const { path } = along(map, basic);
  assert.deepEqual(path, [{ x: 0, y: 0, direction: 4, type: "input" }, { x: 5, y: 0, direction: 4, type: "output" }]);
  // An exit cannot turn into a goal that must be entered from the side.
  assert.match(findPath(at(0, 0, 1), at(5, 0, 0), occupancy(map, []), { left: 100 }, basic).reason, /No path/);
});

import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beltTiers, connections, currentRoutes, ports, routeBelts, routeJob } from "../src/belts.mjs";
import { findPath, key, occupancy, steps } from "../src/belt-grid.mjs";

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
  assert.deepEqual([slow.required, slow.connected, slow.nominal], [2, 1500, 1800]);
  assert.deepEqual([quick.required, quick.routes.length, quick.nominal], [1, 2, 3600]);
  plan.placements[1].layout.ports.pop();
  plan.placements[1].layout.ports[0].capacity = 270;
  const partial = run(plan);
  assert.deepEqual([partial.connected, partial.unmet], [270, 1230]);
  assert.match(partial.reason, /splitter/);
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
  assert.deepEqual(ports(site, 900).map((p) => p.capacity), [90]);
});

test("a chain under, at and over one belt", () => {
  const under = run(chained(3, 200)), at = run(chained(5, 180)), over = run(chained(5, 270, { requested: 1350 }));
  assert.deepEqual([under.connected, under.unmet], [600, 300]);
  assert.deepEqual([at.connected, at.unmet, at.reason], [900, 0, ""]);
  assert.deepEqual([over.connected, over.unmet], [900, 450]);
  assert.match(over.reason, /merge/);
  const [chain] = over.routes[0].chains;
  assert.deepEqual(chain.modules, [
    { module: 4, demand: 270, served: 270, load: 900 }, { module: 3, demand: 270, served: 270, load: 630 },
    { module: 2, demand: 270, served: 270, load: 360 }, { module: 1, demand: 270, served: 90, load: 90 },
    { module: 0, demand: 270, served: 0, load: 0 }]);
  assert.equal(chain.limit, 900);
});

test("a faster route does not raise the belts inside the modules", () => {
  const row = run(chained(5, 270, { requested: 1350 }), world(), fast);
  assert.deepEqual([row.connected, row.routes[0].tier], [900, 1800]);
  assert.ok(row.routes[0].chains[0].modules.every((m) => m.load <= 900));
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

test("a second source for a fed chain is unmet, names the merge and is not counted twice", () => {
  const plan = chained(5, 270, { requested: 900 });
  plan.districts.districts[1].inputs[0].rate = 1350;
  plan.districts.districts.push({ id: "c", inputs: [], outputs: [{ item: "plate", rate: 450, medium: "belt" }] });
  plan.placements.push({ ...structuredClone(plan.placements[0]), id: "c", y: 20 });
  plan.districts.links.push({ from: "c", to: "b", item: "plate", rate: 450 });
  const { rows } = routeBelts(plan, world(), {}, basic);
  assert.deepEqual(rows.map((r) => [r.connected, r.unmet]), [[900, 0], [0, 450]]);
  assert.match(rows[1].reason, /merge/);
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
    const open = ports({ ...site, orientation, width, height }, 900);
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

test("a link whose approach was taken succeeds after a retry in another order", () => {
  // The first link runs straight across the second one's only exit.
  const plan = network({ from: [0, 0, 1, 0], to: [30, 0, -1, 0] }, { from: [15, 0, 0, 1], to: [15, 20, 0, -1] });
  const map = open(-20, -20, 70, 60);
  const once = routeBelts(plan, map, {}, basic, { orders: 1 });
  assert.deepEqual(once.rows.map((r) => r.connected), [900, 0]);
  assert.match(once.rows[1].reason, /approach blocked/);
  const { rows, search } = routeBelts(plan, map, {}, basic);
  assert.deepEqual(rows.map((r) => [r.item, r.connected, r.reason]), [["item0", 900, ""], ["item1", 900, ""]]);
  assert.ok(search.orders > 1);
  assert.deepEqual(routeBelts(plan, map, {}, basic).rows, rows);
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
  const job = structuredClone(routeJob(plan, map, {}, basic));
  assert.ok(!JSON.stringify(job).includes("transport-belt"));
  const strip = ({ ms, ...rest }) => rest;
  assert.deepEqual(strip(routeBelts(job.plan, job.map, job.options, job.tier)), strip(routeBelts(plan, map, {}, basic)));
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
const at = (x, y, dir) => ({ x, y, dir, strip: [] });
const lane = (length, ...structures) => ({ terrain: [rect(0, 0, length, 1)], resources: [], structures });
const existing = (name, x, y = 0, width = 1, height = 1) => ({ ...rect(x, y, width, height, "structures"), name });
/** Along a single row of land, so an obstacle can only be passed underneath. */
const along = (map, tier, length = map.terrain[0].width, grid = occupancy(map, [])) =>
  findPath(at(0, 0, 1), at(length - 1, 0, 3), grid, { left: 5000 }, tier);

test("belt tiers carry their span, and turbo needs game data that lists it", () => {
  assert.deepEqual(beltTiers(900).map((t) => [t.name, t.rate, t.reach]),
    [["Basic", 900, 4], ["Fast", 1800, 6], ["Express", 2700, 8]]);
  assert.deepEqual([turbo.name, turbo.rate, turbo.reach, turbo.underground], ["Turbo", 3600, 10, "turbo-underground-belt"]);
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

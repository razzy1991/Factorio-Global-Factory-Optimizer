import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { connections, currentRoutes, ports, routeBelts } from "../src/belts.mjs";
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
const run = (plan, map = world(), tier = 900) => routeBelts(plan, map, {}, tier).rows[0];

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
  const basic = run(plan), fast = run(plan, world(), 1800);
  assert.deepEqual([basic.required, basic.connected, basic.nominal], [2, 1500, 1800]);
  assert.deepEqual([fast.required, fast.routes.length, fast.nominal], [1, 2, 3600]);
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
  const row = run(chained(5, 270, { requested: 1350 }), world(), 1800);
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
  const { rows } = routeBelts(plan, world(), {}, 900);
  assert.deepEqual(rows.map((r) => [r.connected, r.unmet]), [[900, 0], [0, 450]]);
  assert.match(rows[1].reason, /merge/);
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
  const cross = (left) => findPath(end(4, 0, 2), end(4, 8, 0), grid, { left });
  assert.match(cross(1).reason, /limit/);
  const first = findPath(end(0, 4, 1), end(8, 4, 3), grid, { left: 100 });
  grid.accept(first.path);
  assert.match(cross(1000).reason, /No surface/);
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

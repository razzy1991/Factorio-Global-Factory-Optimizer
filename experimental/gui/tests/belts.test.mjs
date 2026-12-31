import test from "node:test";
import assert from "node:assert/strict";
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

test("only outer repeat is accessible and its partial use caps the load", () => {
  const site = fixture().placements[0];
  site.layout.ports.unshift({ ...site.layout.ports[0], position: [5, 5.5] });
  site.schematic = { repeats: 2, last_utilization: .5,
    ports_required: [{ item: "plate", kind: "out", ports: 1, planned: 180, capacity: 900 }] };
  assert.deepEqual(ports(site, 900).map((p) => p.capacity), [90]);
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

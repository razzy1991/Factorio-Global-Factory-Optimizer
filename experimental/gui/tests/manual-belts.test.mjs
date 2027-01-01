import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { advise, beltTiers, routeBelts, routeEntities, routeJob } from "../src/belts.mjs";
import { key } from "../src/belt-grid.mjs";
import { obstruction, turn } from "../src/placement.mjs";
import { analyze, associate, beltAreas, beltAt, createGround, cutOff, extendPath, manualTiers, nextBeltId, pathProblem, reversePath,
  routingInput, shortenPath, sitePorts, yieldRoutes } from "../src/manual-belts.mjs";

const rect = (x, y, width, height, kind = "generated") => ({ x, y, width, height, kind });
const world = () => ({ terrain: [rect(-20, -20, 120, 80)], resources: [], structures: [] });
const tiers = manualTiers(900), [basic, fast] = tiers;

/** Two districts 12 tiles wide. `a` sends east from 8, 5 and `b` takes in at 29, 5, both behind four access tiles. */
function fixture({ rate = 900, demand = rate, item = "plate", wants = item } = {}) {
  const site = (id, x, kind, name) => ({ id, status: "placed", x, y: 0, width: 12, height: 12, orientation: 0, layout: { ports: [{
    kind, items: [name], medium: "belt", position: [kind === "in" ? 4 : 8, 5.5], normal: [kind === "in" ? -1 : 1, 0] }] } });
  return { placements: [site("a", 0, "out", item), site("b", 26, "in", wants)], districts: { policy: { belt: 900 },
    districts: [{ id: "a", inputs: [], outputs: [{ item, rate }] }, { id: "b", inputs: [{ item: wants, rate: demand }], outputs: [] }],
    links: [{ from: "a", to: "b", item, rate: Math.min(rate, demand) }] } };
}
const line = (x0, x1, y = 5) => Array.from({ length: Math.abs(x1 - x0) + 1 }, (_, i) =>
  ({ x: x0 + i * Math.sign(x1 - x0), y, direction: x1 > x0 ? 4 : 12 }));
const belt = (id, path, tier = "Basic", more) => ({ id, owner: "player", tier, path, from: null, to: null, ...more });
/** Everything the page would pass for this plan, these blueprints and belts. */
function scene(plan, belts, { map = world(), blueprints = [], tier = fast, proposal } = {}) {
  const sites = plan?.placements.filter((p) => p.status === "placed") ?? [];
  const ports = sitePorts({ plan, blueprints, basic: 900, tier });
  const ground = createGround({ map, sites, blueprints, options: {}, ports });
  return { ground, ports, sites, result: analyze(belts, { ground, ports, tiers, proposal }) };
}
const status = (plan, belts, more) => scene(plan, belts, more).result.get(belts[0].id);

test("legs run on whole tiles, turn once and keep the direction of flow", () => {
  const start = [{ x: 0, y: 0, direction: 4 }];
  const { path } = extendPath(start, { x: 3, y: 2 }, { tier: basic });
  assert.deepEqual(path, [[0, 0, 4], [1, 0, 4], [2, 0, 4], [3, 0, 8], [3, 1, 8], [3, 2, 8]].map(([x, y, direction]) => ({ x, y, direction })));
  const flipped = extendPath(start, { x: 3, y: 2 }, { tier: basic, flip: true }).path;
  assert.deepEqual(flipped.map((t) => [t.x, t.y, t.direction]), [[0, 0, 8], [0, 1, 8], [0, 2, 4], [1, 2, 4], [2, 2, 4], [3, 2, 4]]);
  assert.deepEqual(extendPath(path, { x: 3, y: 2 }, { tier: basic }).path, path);
  assert.match(extendPath(path, { x: 3, y: 0 }, { tier: basic }).why, /itself/);
  assert.deepEqual(start, [{ x: 0, y: 0, direction: 4 }]);
});

test("a tunnel is one straight pair within the tier's reach, and the belt after it runs straight on", () => {
  const start = extendPath([{ x: 0, y: 0, direction: 4 }], { x: 2, y: 0 }, { tier: basic }).path;
  const under = (x, y = 0, tier = basic, path = start) => extendPath(path, { x, y }, { tier, underground: true });
  assert.deepEqual(under(7).path.slice(-2), [{ x: 2, y: 0, direction: 4, type: "input" }, { x: 7, y: 0, direction: 4, type: "output" }]);
  assert.match(under(8).why, /4 tiles/);
  assert.equal(under(9, 0, fast).why, undefined);
  assert.match(under(10, 0, fast).why, /6 tiles/);
  assert.match(under(2, 4).why, /behind/);                         // turning into an entrance
  const crossed = under(7).path;
  assert.match(extendPath(crossed, { x: 12, y: 0 }, { tier: basic, underground: true }).why, /at least one/);
  assert.deepEqual(extendPath(crossed, { x: 8, y: 5 }, { tier: basic }).path.slice(5, 7).map((t) => [t.x, t.y]), [[8, 1], [8, 2]]);
  assert.match(extendPath(crossed, { x: 7, y: 3 }, { tier: basic }).why, /straight/);
});

test("malformed paths and illegal underground configurations are named", () => {
  const good = [{ x: 0, y: 0, direction: 4 }, { x: 1, y: 0, direction: 4, type: "input" }, { x: 4, y: 0, direction: 4, type: "output" }, { x: 5, y: 0, direction: 8 }];
  assert.equal(pathProblem(good, basic), null);
  const broken = (i, change) => pathProblem(good.map((t, n) => (n === i ? { ...t, ...change } : t)), basic);
  assert.match(broken(2, { type: "input" }), /pair/);
  assert.match(broken(1, { type: undefined }), /pair|next/);
  assert.match(broken(2, { direction: 12 }), /pair/);
  assert.match(broken(2, { x: 7 }), /4 tiles/);
  assert.match(broken(0, { direction: 0 }), /next/);
  assert.match(pathProblem(good.slice(0, 2), basic), /pair/);
  assert.match(pathProblem(good.slice(2), basic), /pair/);
});

test("reversing and shortening keep a legal belt", () => {
  const path = [{ x: 0, y: 0, direction: 4 }, { x: 1, y: 0, direction: 4, type: "input" }, { x: 4, y: 0, direction: 4, type: "output" }, { x: 5, y: 0, direction: 8 }, { x: 5, y: 1, direction: 8 }];
  const back = reversePath(path);
  assert.equal(pathProblem(back, basic), null);
  assert.deepEqual(back.map((t) => [t.x, t.y, t.direction, t.type]),
    [[5, 1, 0, undefined], [5, 0, 12, undefined], [4, 0, 12, "input"], [1, 0, 12, "output"], [0, 0, 12, undefined]]);
  assert.deepEqual(reversePath(back), path);
  assert.deepEqual(shortenPath(path).map((t) => [t.x, t.y, t.direction]), [[0, 0, 4], [1, 0, 4], [4, 0, 4], [5, 0, 4]]);
  assert.equal(shortenPath(shortenPath(path)).length, 3);
  assert.equal(shortenPath(line(0, 4)), null);
});

test("ground rules name water, districts, blueprints and other belts, and open the lanes in front of ports", () => {
  const map = world();
  map.terrain.push(rect(15, 8, 2, 2, "water"));
  const plan = fixture(), other = belt("belt-2", line(13, 20, 20));
  const blueprints = [{ id: "blueprint-1", name: "Mall", x: 40, y: 20, width: 3, height: 3, orientation: 0 }];
  const { ground } = scene(plan, [], { map, blueprints });
  const why = (path, tier = basic, id) => ground.problem(path, tier, [other], id);
  assert.equal(why(line(8, 29)), null);                            // both lanes, and nothing between
  assert.match(why(line(8, 29, 6)), /\ba\b/);                      // one tile beside the lane
  assert.match(why(line(13, 20, 8)), /water/i);
  assert.match(why(line(38, 41, 21)), /Mall/);
  assert.match(why(line(18, 24, 20)), /belt-2/);
  assert.equal(why(line(18, 24, 20), basic, "belt-2"), null);      // editing the belt itself
  assert.match(why(line(97, 102, 30)), /scanned/i);
});

test("a legal tunnel passes under a belt, and interleaved pairs of one tier are refused", () => {
  const { ground } = scene(null, []);
  const down = belt("belt-1", Array.from({ length: 9 }, (_, i) => ({ x: 5, y: i - 4, direction: 8 })));
  const pair = (from, to, y = 0) => [{ x: from, y, direction: 4, type: "input" }, { x: to, y, direction: 4, type: "output" }];
  assert.match(ground.problem(line(0, 9, 0), basic, [down]), /belt-1/);
  assert.equal(ground.problem([...line(0, 2, 0), ...pair(3, 7), ...line(8, 9, 0)], basic, [down]), null);
  const across = belt("belt-2", pair(3, 7));
  assert.match(ground.problem(pair(5, 9), basic, [across]), /belt-2/);
  assert.equal(ground.problem(pair(5, 9), fast, [across]), null);      // other tiers never pair up
  assert.equal(ground.problem(pair(8, 12), basic, [across]), null);
});

test("two compatible district ports make a connection, without claiming delivery", () => {
  const plan = fixture(), b = belt("belt-1", line(8, 29), "Fast"), row = status(plan, [b]);
  assert.deepEqual([row.status, row.material, row.item, row.from.site, row.to.site], ["Connected", "verified", "plate", "a", "b"]);
  assert.deepEqual([row.needed, row.capacity], [900, 1800]);
  assert.match(row.notes.join(" "), /unverified/);
  assert.doesNotMatch(row.notes.join(" "), /delivers|delivered/);
});

test("near a port is not connected", () => {
  const plan = fixture();
  assert.equal(status(plan, [belt("belt-1", line(9, 29))]).status, "Disconnected");
  assert.equal(status(plan, [belt("belt-1", line(8, 28))]).status, "Disconnected");
  const loose = status(plan, [belt("belt-1", line(14, 20, 20))]);
  assert.deepEqual([loose.status, loose.material, loose.from, loose.to], ["Disconnected", "unknown", null, null]);
  assert.match(loose.issues.join(), /Incomplete/);
});

test("wrong-way belts are told apart from incompatible material", () => {
  const plan = fixture(), back = status(plan, [belt("belt-1", line(29, 8))]);
  assert.equal(back.status, "Wrong way");
  assert.match(back.issues.join(), /entry of b/);
  assert.match(back.issues.join(), /against the output of a/);
  const mixed = status(fixture({ wants: "ore" }), [belt("belt-1", line(8, 29))]);
  assert.deepEqual([mixed.status, mixed.material], ["Incompatible", "mismatch"]);
  assert.match(mixed.issues.join(), /plate.*ore/);
});

test("a tier bottleneck differs from a limit no faster belt removes", () => {
  const slow = fixture({ rate: 1350 });
  for (const p of slow.placements) p.layout.ports[0].capacity = 1800;
  // Catalog banks keep basic belts inside. Only matched schematics follow the logistics tier.
  slow.placements.forEach((p, i) => p.schematic = { repeats: 1, last_utilization: 1,
    ports_required: [{ kind: i ? "in" : "out", item: "plate", capacity: 900, planned: 1350 }] });
  const narrow = status(slow, [belt("belt-1", line(8, 29))]);
  assert.equal(narrow.status, "Tier bottleneck");
  assert.match(narrow.issues.join(), /900.*1,350.*Fast/);
  assert.equal(status(slow, [belt("belt-1", line(8, 29), "Fast")]).status, "Connected");
  const fixed = status(fixture({ rate: 1350 }), [belt("belt-1", line(8, 29), "Fast")]);
  assert.equal(fixed.status, "Insufficient capacity");
  assert.match(fixed.issues.join(), /900.*1,350/);
});

test("belts that join share one end, add up and may not mix items", () => {
  const plan = fixture({ rate: 450, demand: 900 }), twin = structuredClone(plan.placements[0]);
  Object.assign(twin, { id: "c", y: 20 });
  plan.placements.push(twin);
  plan.districts.districts.push({ id: "c", inputs: [], outputs: [{ item: "plate", rate: 900 }] });
  const side = [...line(8, 19, 25), ...Array.from({ length: 20 }, (_, i) => ({ x: 20, y: 25 - i, direction: 0 }))];
  const belts = [belt("belt-1", line(8, 29)), belt("belt-2", side)];
  const { result } = scene(plan, belts);
  assert.equal(result.get("belt-2").joins, "belt-1");
  assert.equal(result.get("belt-2").status, "Connected");
  assert.equal(result.get("belt-1").needed, 900);                  // 1,350 offered, 900 wanted
  twin.layout.ports[0].items = ["ore"];
  plan.districts.districts[2].outputs[0].item = "ore";
  const mixed = scene(plan, belts).result;
  assert.equal(mixed.get("belt-1").status, "Incompatible");
  assert.match(mixed.get("belt-1").issues.join(), /mixes/i);
});

test("a ring of belts never counts as connected", () => {
  const ring = [belt("belt-1", [...line(30, 33, 30), { x: 34, y: 30, direction: 8 }]),
    belt("belt-2", [{ x: 34, y: 31, direction: 12 }, ...line(33, 30, 31).slice(0, -1), { x: 30, y: 31, direction: 0 }])];
  assert.ok([...scene(null, ring).result.values()].every((r) => r.status === "Disconnected"));
});

// A placed blueprint and what the engine reports for it, as in experimental/gfoe/API.md: world ports, outward normals.
const mall = { id: "blueprint-1", name: "Mall", blueprint: "ab".repeat(32), ref: "cd".repeat(32), x: 30, y: 18, width: 6, height: 4, orientation: 0, estimated: false };
const verified = { instance: "blueprint-1", kind: "in", medium: "belt", items: ["plate"], position: [30, 19.5], normal: [-1, 0], capacity_per_min: null, status: "verified" };
const reported = (ports, more) => ({ ...fixture(), blueprints: [{ ...mall, blockers: [], ports, ...more }] });
const toMall = [...line(8, 24), ...Array.from({ length: 14 }, (_, i) => ({ x: 25, y: 5 + i, direction: 8 })), ...line(25, 29, 19)];

test("only a verified blueprint port can be connected", () => {
  const b = belt("belt-1", toMall, "Fast"), at = (ports, more) => status(reported(ports, more), [b], { blueprints: [mall] });
  const good = at([verified]);
  assert.deepEqual([good.status, good.to.site, good.to.name, good.material], ["Connected", "blueprint-1", "Mall", "verified"]);
  assert.match(good.notes.join(" "), /Mall.*unknown/);             // no rate was verified, so none is invented
  for (const ports of [undefined, [], [{ ...verified, status: "candidate" }], [{ ...verified, medium: "fluid" }], [{ ...verified, items: null }],
    [{ ...verified, normal: [1, 1] }], [{ ...verified, position: [33, 19.5] }], [{ ...verified, position: [26, 19.5] }], [{ ...verified, items: [] }]])
    assert.equal(at(ports).status, "Disconnected", JSON.stringify(ports));
  assert.equal(at([verified], { blockers: ["Needs plastic"] }).status, "Disconnected");
  assert.equal(at([verified], { ref: "ef".repeat(32) }).status, "Disconnected");     // another original
  assert.equal(status(fixture(), [b], { blueprints: [mall] }).status, "Disconnected");
  const limited = at([{ ...verified, capacity_per_min: "900" }], { inputs: { plate: "1350" } });
  assert.deepEqual([limited.status, limited.needed], ["Connected", 900]);      // the district makes no more
  const several = at([{ ...verified, items: ["plate", "ore"] }]);
  assert.deepEqual([several.status, several.material], ["Unverified", "unverified"]);
});

test("verified ports turn with their blueprint", () => {
  const plan = { blueprints: reported([verified]).blueprints }, at = (p) => sitePorts({ plan, blueprints: [p], basic: 900, tier: fast })
    .map(({ contact, dir }) => [contact.x - p.x, contact.y - p.y, dir]);
  let p = mall;
  for (const expected of [[-1, 1, 3], [2, -1, 0], [6, 2, 1], [1, 6, 2], [-1, 1, 3]]) {
    assert.deepEqual(at(p), [expected]);
    p = turn(p);
  }
  // A plan made while it lay turned gives the same port once it is turned back.
  const turned = turn(mall), port = { ...verified, position: [turned.x + 2.5, turned.y], normal: [0, -1] };
  plan.blueprints = [{ ...turned, blockers: [], ports: [port] }];
  assert.deepEqual(at(mall), [[-1, 1, 3]]);
});

test("a moved blueprint or district leaves the belt alone and reports what it lost", () => {
  const plan = reported([verified]), here = mall;
  const before = scene(plan, [], { blueprints: [here] });
  const [b] = associate([belt("belt-1", toMall, "Fast")], before.ports), copy = structuredClone(b);
  assert.deepEqual([b.from, b.to], [{ site: "a", kind: "out", item: "plate" }, { site: "blueprint-1", kind: "in", item: "plate" }]);
  const moved = { ...here, x: 36 }, after = scene(plan, [b], { blueprints: [moved] });
  assert.equal(after.result.get("belt-1").status, "Disconnected");
  assert.match(after.result.get("belt-1").issues.join(), /no longer.*Mall/i);
  assert.deepEqual(associate([b], after.ports), [copy]);            // the lost end stays on record
  const gone = structuredClone(plan);
  gone.placements[0].y = 30;
  assert.match(status(gone, [b], { blueprints: [here] }).issues.join(), /no longer.*\ba\b/i);
  assert.match(status(plan, [b]).issues.join(), /blueprint-1/);     // deleted
});

test("belts that lose an end to a change are named once, and only then", () => {
  const plan = fixture(), moved = structuredClone(plan), joined = belt("belt-1", line(8, 29)), open = belt("belt-2", line(14, 20, 9));
  moved.placements[1].y += 3;
  const before = scene(plan, []).ports, after = scene(moved, []).ports;
  assert.deepEqual(cutOff([joined, open], before, after), ["belt-1"]);
  assert.deepEqual(cutOff([joined, open], before, before), []);
  assert.deepEqual(cutOff([joined, open], after, before), []);      // gaining an end is not a loss
});

test("ground that changed under a belt is flagged, never repaired", () => {
  const plan = fixture(), b = belt("belt-1", line(8, 29));
  plan.placements.push({ id: "c", status: "placed", x: 14, y: 2, width: 5, height: 8, orientation: 0 });
  const row = status(plan, [b]);
  assert.equal(row.status, "Illegal");
  assert.match(row.issues.join(), /Overlaps c/);
  const long = belt("belt-1", [{ x: 40, y: 30, direction: 4, type: "input" }, { x: 47, y: 30, direction: 4, type: "output" }]);
  assert.match(status(null, [long]).issues.join(), /4 tiles/);
});

// Routing

const route = (plan, belts, { tier = fast, map = world(), limits } = {}) => {
  const { ground, ports, result } = scene(plan, belts, { map, tier });
  return routeBelts(plan, map, { manual: routingInput(belts, { ground, ports, result, tiers }) }, tier, limits);
};
const reference = JSON.parse(readFileSync(new URL("belt-reference.json", import.meta.url)));
const tilesOf = (path) => new Set(path.map(key));

test("without manual belts the router answers exactly as before", () => {
  const plain = ({ ms, ...r }) => r, { plan, map } = reference;
  assert.deepEqual(plain(route(plan, [], { map })), plain(routeBelts(plan, map, {}, fast)));
});

test("automatic routes never touch or change manual geometry", () => {
  const { plan, map } = reference, free = routeBelts(plan, map, {}, fast);
  // Lay a wall of belt over the middle of the first proposed route, then route again.
  const old = free.routes[0].path, { ground } = scene(plan, [], { map });
  const at = old.slice(8, -8).find((t) => !ground.problem(line(t.x - 4, t.x + 4, t.y), basic, []));
  const wall = belt("belt-1", line(at.x - 4, at.x + 4, at.y)), copy = structuredClone(wall);
  const again = route(plan, [wall], { map });
  assert.deepEqual(wall, copy);
  const mine = tilesOf(wall.path);
  assert.ok(again.routes.length);
  for (const { path } of again.routes) assert.ok(path.every((t) => !mine.has(key(t))));
  assert.ok(!again.routes.flatMap((r) => r.path).some((t) => t.x === at.x + 5 && t.y === at.y), "the open end must stay clear");
});

test("a finished manual connection covers its link and is not routed twice", () => {
  const plan = fixture(), done = route(plan, [belt("belt-1", line(8, 29))]);
  assert.deepEqual([done.routes.length, done.totals.connected, done.rows[0].manual, done.rows[0].unmet], [0, 900, 900, 0]);
  const wrong = route(fixture(), [belt("belt-1", line(29, 8))]);
  assert.deepEqual([wrong.totals.connected, wrong.rows[0].manual], [0, 0]);
  assert.match(wrong.rows[0].reason, /belt-1/);
});

test("automatic routes continue compatible open ends and leave others alone", () => {
  const plan = fixture(), out = belt("belt-1", line(8, 16)), half = route(plan, [out]);
  assert.equal(half.rows[0].connected, 900);
  assert.deepEqual(half.routes[0].path[0], { x: 17, y: 5, direction: 4 });
  assert.deepEqual(half.routes[0].via, ["belt-1"]);
  const both = route(plan, [out, belt("belt-2", line(22, 29))]);
  assert.deepEqual([both.routes[0].path[0].x, both.routes[0].path.at(-1).x, both.routes[0].via], [17, 21, ["belt-1", "belt-2"]]);
  const row = scene(plan, [out], { proposal: half }).result.get("belt-1");
  assert.deepEqual([row.status, row.to.site], ["Connected", "b"]);
  // The belt's own tier limits what may continue from it.
  const wide = fixture({ rate: 1800 });
  wide.placements.forEach((p, i) => p.schematic = { repeats: 1, last_utilization: 1,
    ports_required: [{ kind: i ? "in" : "out", item: "plate", capacity: 900, planned: 1800 }] });
  const slow = route(wide, [out]);
  assert.equal(slow.rows[0].connected, 900);
  assert.deepEqual(slow.rows[0].shortfalls.map((s) => [s.kind, s.rate]), [["manual", 900]]);
  assert.match(slow.rows[0].reason, /belt-1/);
});

test("a route the player's belt blocks is reported with its name", () => {
  const plan = fixture(), map = world();
  map.terrain = [rect(-20, -20, 120, 80), rect(13, -20, 12, 25, "water"), rect(13, 6, 12, 54, "water")];     // one open row
  assert.equal(routeBelts(plan, map, {}, fast).rows[0].connected, 900);
  const plug = belt("belt-1", line(14, 23)), blocked = route(plan, [plug], { map });
  assert.equal(blocked.rows[0].connected, 0);
  assert.match(blocked.rows[0].reason, /belt-1/);
  assert.match(blocked.rows[0].reason, /not changed/);
  assert.ok(!advise([{ ...blocked, tier: fast }], "Fast").rows[0]);
});

test("manual belts survive the copy into the routing worker", () => {
  const plan = fixture(), belts = [belt("belt-1", line(8, 16))], { ground, ports, result } = scene(plan, belts);
  const job = structuredClone(routeJob(plan, world(), { manual: routingInput(belts, { ground, ports, result, tiers }) }, beltTiers(900), "Fast"));
  assert.equal(routeBelts(job.plan, job.map, job.options, fast).rows[0].connected, 900);
});

test("drawing over a proposal drops only what it crosses, and tunnels may stay", () => {
  const { plan, map } = reference, tier = fast, proposal = { ...routeBelts(plan, map, {}, tier), plan, tier: tier.name };
  const far = yieldRoutes(proposal, [], [belt("belt-1", line(150, 155, 100))], tiers, tier);
  assert.equal(far.routes.length, proposal.routes.length);
  assert.equal(far.invalidated, 0);                                // totals are out of date all the same
  const tile = proposal.routes[0].path.find((t) => !t.type && !t.splitter), over = belt("belt-1", [{ x: tile.x, y: tile.y, direction: 0 }, { x: tile.x, y: tile.y - 1, direction: 0 }]);
  const cut = yieldRoutes(proposal, [], [over], tiers, tier);
  assert.ok(cut.routes.length < proposal.routes.length);
  assert.deepEqual(cut.entities, routeEntities(cut.routes, tier));
  const tunnel = { path: [...line(0, 2, 0), { x: 3, y: 0, direction: 4, type: "input" }, { x: 7, y: 0, direction: 4, type: "output" }], planned: 1 };
  const one = { ...proposal, routes: [tunnel], rows: [{ item: "plate", from: "a", to: "b", routes: [tunnel] }] };
  const down = belt("belt-1", [{ x: 5, y: -1, direction: 8 }, { x: 5, y: 0, direction: 8 }]);
  assert.equal(yieldRoutes(one, [], [down], tiers, tier).routes.length, 1);
  const pair = belt("belt-1", [{ x: 5, y: 0, direction: 4, type: "input" }, { x: 9, y: 0, direction: 4, type: "output" }], "Fast");
  assert.equal(yieldRoutes(one, [], [pair], tiers, tier).routes.length, 0);      // same tier, same line
});

test("a route attached to a manual belt goes when that belt changes", () => {
  const plan = fixture(), b = belt("belt-1", line(8, 16)), proposal = { ...route(plan, [b]), plan, tier: "Fast" };
  assert.equal(yieldRoutes(proposal, [b], [b, belt("belt-2", line(40, 44, 30))], tiers, fast).routes.length, 1);
  assert.equal(yieldRoutes(proposal, [b], [], tiers, fast).routes.length, 0);
  assert.equal(yieldRoutes(proposal, [b], [{ ...b, tier: "Express" }], tiers, fast).routes.length, 0);
});

// Planner and page helpers

test("the planner gets each straight run as reserved ground, except in districts that stay", () => {
  const plan = fixture(), b = belt("belt-1", [...line(8, 24), ...line(25, 29, 5)]);
  assert.deepEqual(beltAreas([b], plan.placements), [{ x: 12, y: 5, width: 14, height: 1 }]);
  assert.deepEqual(beltAreas([b], []), [{ x: 8, y: 5, width: 22, height: 1 }]);
  const bend = belt("belt-2", [{ x: 0, y: 30, direction: 4 }, { x: 1, y: 30, direction: 4, type: "input" }, { x: 5, y: 30, direction: 4, type: "output" }, { x: 6, y: 30, direction: 8 }, { x: 6, y: 31, direction: 8 }]);
  assert.deepEqual(beltAreas([bend], []).sort((a, c) => a.x - c.x), [{ x: 0, y: 30, width: 2, height: 1 }, { x: 5, y: 30, width: 2, height: 1 }, { x: 6, y: 31, width: 1, height: 1 }]);
  // A district moved onto its own belt may cover the lane in front of its port, and nothing else.
  const [a] = plan.placements, moved = { ...a, x: 2 };
  assert.deepEqual(beltAreas([b], [plan.placements[1]], [moved]), [{ x: 8, y: 5, width: 2, height: 1 }, { x: 14, y: 5, width: 12, height: 1 }].sort((p, q) => q.width - p.width));
});

test("a blueprint cannot be put on a belt", () => {
  const b = belt("belt-1", line(40, 50, 30));
  assert.match(obstruction(world(), { x: 42, y: 29, width: 4, height: 4 }, { belts: [b] }), /belt-1/);
  assert.equal(obstruction(world(), { x: 42, y: 31, width: 4, height: 4 }, { belts: [b] }), null);
});

test("belts are found by tile and never share an ID", () => {
  const list = [belt("belt-1", line(0, 3, 0)), belt("belt-7", line(0, 3, 2))];
  assert.equal(beltAt(list, 2.9, 2.1)?.id, "belt-7");
  assert.equal(beltAt(list, 4, 0), null);
  assert.deepEqual([nextBeltId([]), nextBeltId(list)], ["belt-1", "belt-8"]);
});

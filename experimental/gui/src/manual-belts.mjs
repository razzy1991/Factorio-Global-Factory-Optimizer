// Belts the player draws by hand. Only the player changes them. Everything else here reads them.
// A belt is { id, owner, tier, path, from, to }. Its path uses the router's tiles, { x, y, direction, type? },
// and `from` and `to` remember the ports it last touched, so a broken connection can be named.
import { key, occupancy, span, steps, touches } from "./belt-grid.mjs";
import { beltTiers, operatingOutput, portLane, ports as districtPorts } from "./belts.mjs";
import { obstruction } from "./placement.mjs";
import { toNumber } from "./rational.mjs";
import { dropRoutes } from "./route-invalidation.mjs";

const EPS = 1e-6;
const num = (n) => Number(n.toFixed(3)).toLocaleString("en-US");
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const sum = (rows, value) => rows.reduce((n, row) => n + value(row), 0);
const unique = (list) => [...new Set(list)];
const back = (direction) => (direction + 8) % 16;
const ahead = ({ x, y, direction }, n = 1) => ({ x: x + n * steps[direction / 4][0], y: y + n * steps[direction / 4][1] });
const at = (a, b) => a.x === b.x && a.y === b.y;
const inside = (r, { x, y }) => x >= r.x && y >= r.y && x < r.x + r.width && y < r.y + r.height;

/** Basic, fast and express. */
export const manualTiers = (basic, listed) => beltTiers(basic, listed).slice(0, 3);
export const beltAt = (belts, x, y) => belts.find((b) => b.path.some((t) => t.x === Math.floor(x) && t.y === Math.floor(y))) ?? null;
export const nextBeltId = (belts) => `belt-${1 + Math.max(0, ...belts.map((b) => Number(b.id.split("-")[1])))}`;

// Drawing

/**
 * Carries a path on to `target`, or says why it cannot. On the surface that is one or two straight
 * legs, the longer first unless `flip`. Underground it is one entrance and exit along the longer axis.
 */
export function extendPath(path, target, { tier, underground = false, flip = false }) {
  const last = path.at(-1), before = path.at(-2), dx = target.x - last.x, dy = target.y - last.y;
  if (!dx && !dy) return { path };
  const across = dx > 0 ? 4 : 12, down = dy > 0 ? 8 : 0, wide = Math.abs(dx) >= Math.abs(dy);
  let tiles;
  if (underground) {
    const direction = wide ? across : down, length = Math.max(Math.abs(dx), Math.abs(dy));
    if (last.type) return { why: "Draw at least one tile between two tunnels" };
    if (before && before.direction !== direction) return { why: "An underground entrance is fed from behind. Draw one tile straight on first" };
    if (length - 1 > tier.reach) return { why: `${tier.name} undergrounds span at most ${tier.reach} tiles` };
    const entrance = { x: last.x, y: last.y, direction, type: "input" };
    tiles = [...path.slice(0, -1), entrance, { ...ahead(entrance, length), direction, type: "output" }];
  } else {
    let horizontal = wide !== flip;
    if (last.type) {
      horizontal = last.direction % 8 === 4;
      if ((horizontal ? dx && across : dy ? down : -1) !== last.direction) return { why: "A belt runs straight on from an underground exit" };
    }
    const legs = [[across, Math.abs(dx)], [down, Math.abs(dy)]];
    tiles = path.slice();
    for (const [direction, length] of horizontal ? legs : legs.reverse()) {
      for (let i = 0; i < length; i++) {
        const from = tiles.pop();
        tiles.push(from.type ? from : { x: from.x, y: from.y, direction });
        tiles.push({ ...ahead({ ...from, direction }), direction });
      }
    }
  }
  return unique(tiles.map(key)).length < tiles.length ? { why: "The belt would cross itself" } : { path: tiles };
}

/** The same belt with its flow turned around. */
export const reversePath = (path) => path.map(({ x, y, direction, type }, i) => ({ x, y, direction: back(i ? path[i - 1].direction : direction),
  ...type && { type: type === "input" ? "output" : "input" } })).reverse();

/** Without its last straight leg or tunnel, or null when less than two tiles remain. */
export function shortenPath(path) {
  const tiles = path.slice(), step = path.at(-2).direction;
  if (path.at(-1).type) tiles.splice(-2);
  else do tiles.pop(); while (tiles.length > 1 && !tiles.at(-1).type && tiles.at(-2).direction === step);
  if (tiles.length < 2) return null;
  const last = tiles.at(-1);
  if (!last.type) tiles[tiles.length - 1] = { ...last, direction: tiles.at(-2).direction };
  return tiles;
}

/** What is wrong with the belt itself, wherever it lies. */
export function pathProblem(path, tier) {
  for (const [i, tile] of path.entries()) {
    const prev = path[i - 1], next = path[i + 1];
    if (tile.type === "input") {
      const length = next ? Math.abs(next.x - tile.x) + Math.abs(next.y - tile.y) : 0;
      if (next?.type !== "output" || next.direction !== tile.direction || !at(ahead(tile, length), next))
        return "An underground entrance and exit must form one straight pair";
      if (length - 1 > tier.reach) return `${tier.name} undergrounds span at most ${tier.reach} tiles`;
      if (prev && prev.direction !== tile.direction) return "An underground entrance is fed from behind";
    } else {
      if (tile.type === "output" && prev?.type !== "input") return "An underground exit has no entrance to pair with";
      if (next && !at(ahead(tile), next)) return "A tile does not lead to the next one";
    }
  }
  return unique(path.map(key)).length < path.length ? "The belt crosses itself" : null;
}

const pairs = (path) => path.flatMap((t, i) => (t.type === "input" && path[i + 1] ? [span(t, path[i + 1])] : []));

/**
 * Where belts may lie on this map and plan. Same ground as the router, plus the four access tiles in
 * front of each district port. Build it once per plan and pass the other belts to each question.
 */
export function createGround({ map, sites, blueprints = [], options = {}, ports }) {
  const grid = occupancy(map, [...sites, ...blueprints], options);
  const lanes = new Map(ports.flatMap((p) => p.lane.map((t) => [key(t), p.owner])));
  return {
    /** Why this belt cannot lie here, or null. `id` is the belt being edited, whose old tiles do not count. */
    problem(path, tier, belts = [], id) {
      const wrong = pathProblem(path, tier), others = belts.filter((b) => b.id !== id);
      if (wrong) return wrong;
      const taken = new Map(others.flatMap((b) => b.path.map((t) => [key(t), b.id])));
      for (const t of path) {
        if (taken.has(key(t))) return `Overlaps ${taken.get(key(t))}`;
        if (!grid.free(t, lanes.get(key(t))))
          return obstruction(map, { x: t.x, y: t.y, width: 1, height: 1 }, { sites, blueprints, options }) ?? "This ground is taken";
      }
      const own = pairs(path);
      for (const [i, pair] of own.entries()) {
        if (own.some((other, n) => n !== i && touches(pair, other))) return "Two of its own tunnels would pair up wrongly";
        const other = others.find((b) => b.tier === tier.name && pairs(b.path).some((p) => touches(pair, p)));
        if (other) return `The tunnel would pair up with an underground belt of ${other.id}`;
      }
      return path.some((t, i) => t.type === "input" && !grid.pairFree(t, path[i + 1], tier))
        ? "The tunnel would cut an existing underground belt" : null;
    },
  };
}

// Ports

const numbers = (v) => Array.isArray(v) && v.length === 2 && v.every(Number.isFinite);
const usable = (p) => p?.status === "verified" && p.medium === "belt" && ["in", "out"].includes(p.kind) && Array.isArray(p.items) &&
  p.items.length > 0 && numbers(p.position) && numbers(p.normal);

/**
 * The verified ports the engine reports for one placed blueprint, `plan.blueprints[].ports`. They are world
 * positions from when the plan was made, so they move and turn along with the placement since then.
 * Candidates, blocked instances, other originals and ports off the blueprint's edge never count.
 */
function blueprintPorts(b, report) {
  if (!report || report.blueprint !== b.blueprint || report.ref !== b.ref || report.blockers?.length) return [];
  const turns = (b.orientation - report.orientation + 360) % 360 / 90, list = report.ports?.filter(usable) ?? [];
  return list.flatMap((port) => {
    let [x, y] = [port.position[0] - report.x, port.position[1] - report.y], [dx, dy] = port.normal;
    for (let i = 0, tall = report.height, wide = report.width; i < turns; i++, [tall, wide] = [wide, tall]) [x, y, dx, dy] = [tall - y, x, 0 - dy, dx];
    const dir = steps.findIndex(([a, c]) => a === dx && c === dy), contact = { x: b.x + x + dx / 2 - .5, y: b.y + y + dy / 2 - .5 };
    if (dir < 0 || !Number.isInteger(contact.x) || !Number.isInteger(contact.y) || inside(b, contact) ||
        !inside(b, { x: contact.x - dx, y: contact.y - dy })) return [];
    const [item] = port.items, total = port.items.length > 1 ? undefined : port.kind === "in" ? report.inputs?.[item] : item === report.product ? report.installed : undefined;
    const sharing = list.filter((p) => p.kind === port.kind && p.items.includes(item)).length;
    return [{ site: b.id, name: b.name, owner: b, kind: port.kind, items: port.items, dir, contact, lane: [], blueprint: true,
      limit: port.capacity_per_min ? toNumber(port.capacity_per_min) : Infinity, rate: total === undefined ? undefined : toNumber(total) / sharing }];
  });
}

/**
 * Every belt port a hand-drawn belt may connect to. `contact` is the tile it must cover and `dir` points
 * away from the module. `rate` is the planned share of that port and is missing when nobody stated one.
 */
export function sitePorts({ plan, blueprints = [], basic, tier }) {
  const list = [];
  for (const site of plan?.districts ? plan.placements : []) {
    if (site.status !== "placed" || !site.layout?.ports) continue;
    const known = districtPorts(site, basic, tier), district = plan.districts.districts.find((d) => d.id === site.id);
    for (const port of site.layout.ports) {
      const lane = port.medium === "belt" && port.items?.length && portLane(site, port);
      if (!lane || lane.strip.length !== 4) continue;
      const [contact] = lane.strip, [item] = port.items, single = port.items.length === 1;
      const flow = single && district?.[port.kind === "in" ? "inputs" : "outputs"].find((f) => f.item === item);
      const info = known.find((p) => p.kind === port.kind && at(p.strip[0], contact));
      const total = flow && (port.kind === "out" ? operatingOutput(plan.production, item, flow.rate) : flow.rate);
      const rate = flow && (Number.isFinite(info?.demand) ? Math.min(total, info.demand)
        : total / known.filter((p) => p.kind === port.kind && p.item === item).length);
      list.push({ site: site.id, name: site.id, owner: site, kind: port.kind, items: port.items, dir: lane.dir, contact, lane: lane.strip,
        limit: info?.limit ?? Infinity, rate: Number.isFinite(rate) ? rate : undefined });
    }
  }
  return [...list, ...blueprints.flatMap((b) => blueprintPorts(b, plan?.blueprints?.find((r) => r.id === b.id)))];
}

const place = (p) => `${p.kind === "in" ? "entry" : "output"} of ${p.name}`;

/** What a belt physically touches. Only tiles and directions decide, never distance. */
function touching({ path }, ports) {
  const sources = [], wrong = [];
  let sink = null;
  for (const [i, t] of path.entries()) {
    for (const port of ports.filter((p) => at(p.contact, t))) {
      const inward = t.direction === back(port.dir * 4), last = i === path.length - 1;
      if (port.kind === "out") {
        if (inward) wrong.push({ end: last ? "end" : "start", text: `Runs against the ${place(port)}` });
        // The sides of underground ends take half a belt at most, so they do not count.
        else if (!t.type || t.direction === port.dir * 4) sources.push(port);
      } else if (last && inward) sink = port;
      else if (!i) wrong.push({ end: "start", text: `Starts at the ${place(port)}, so items flow away from it` });
    }
  }
  return { sources, sink, wrong };
}

const record = ({ site, kind, items }) => ({ site, kind, item: items.length === 1 ? items[0] : null });

/** The belts that had a port at some end under the old ports and have none there under the new ones. */
export const cutOff = (belts, before, after) => belts.filter((b) => {
  const was = touching(b, before), now = touching(b, after);
  return (was.sources.length && !now.sources.length) || (was.sink && !now.sink);
}).map((b) => b.id);

/** Remembers the ports each belt touches now. An end that touches none keeps what it last had. */
export const associate = (belts, ports) => belts.map((b) => {
  const { sources, sink } = touching(b, ports), next = { ...b, from: sources[0] ? record(sources[0]) : b.from, to: sink ? record(sink) : b.to };
  return same(next, b) ? b : next;
});

// Diagnostics

/** Worst first. Nothing here means that items were seen moving. */
export const STATUSES = ["Illegal", "Wrong way", "Incompatible", "Disconnected", "Tier bottleneck", "Insufficient capacity", "Unverified", "Connected"];

/**
 * One row per belt. Connection is decided by geometry, `material` by the items both ends declare, and
 * rates are the plan's own. `proposal` adds routes that continue a belt, when it is current.
 */
export function analyze(belts, { ground, ports, tiers, proposal }) {
  const tiles = new Map(belts.flatMap((b) => b.path.map((t) => [key(t), { id: b.id, ...t }])));
  const routes = proposal?.rows.flatMap((row) => row.routes.filter((r) => r.via).map((route) => ({ row, route }))) ?? [];
  const portOf = (site, kind, item) => ports.find((p) => p.site === site && p.kind === kind && p.items.includes(item));
  const nodes = new Map(belts.map((b) => {
    const node = { belt: b, tier: tiers.find((t) => t.name === b.tier), feeders: [], notes: [], ...touching(b, ports) };
    const front = ahead(b.path.at(-1)), met = tiles.get(key(front)), first = b.path[0], end = b.path.at(-1);
    if (!node.sink && met) {
      if (met.id === b.id) node.blocked = "Runs into itself";
      else if (met.direction === back(end.direction)) node.wrong.push({ end: "end", text: `Runs head-on into ${met.id}` });
      else if (met.type && (met.type === "output" || met.direction !== end.direction)) node.blocked = `Ends at an underground end of ${met.id} that it cannot feed`;
      else node.joins = met.id;
    }
    for (const { row, route } of routes.filter((r) => r.route.via.includes(b.id))) {
      if (!node.sink && at(route.path[0], front)) {
        node.sink = portOf(row.to, "in", row.item);
        node.notes.push(`Continued by the proposed route to ${row.to}`);
      } else if (!node.sources.length && at(ahead(route.path.at(-1)), first)) {
        node.sources.push(...[portOf(row.from, "out", row.item)].filter(Boolean));
        node.notes.push(`Fed by the proposed route from ${row.from}`);
      }
    }
    return [b.id, node];
  }));
  for (const node of nodes.values()) if (node.joins) nodes.get(node.joins).feeders.push(node);

  /** Follows the belts a belt leads into. A ring has no way out. */
  function outlet(node) {
    const seen = new Set();
    for (let n = node; n && !seen.has(n); n = nodes.get(n.joins)) {
      if (n.sink) return n.sink;
      seen.add(n);
    }
    return null;
  }
  function supplies(node, seen = new Set()) {
    if (seen.has(node)) return [];
    seen.add(node);
    return [...node.sources, ...node.feeders.flatMap((f) => supplies(f, seen))];
  }
  const nameOf = (id) => ports.find((p) => p.site === id)?.name ?? id;
  const lost = (last, now) => last && `${now} the ${place({ ...last, name: nameOf(last.site) })}`;

  return new Map(belts.map((b) => {
    const node = nodes.get(b.id), { tier, wrong, notes } = node, sources = unique(supplies(node)), sink = outlet(node), found = [];
    const add = (status, issue) => found.push({ status, issue });
    const illegal = ground.problem(b.path, tier, belts, b.id);
    if (illegal) add("Illegal", illegal);
    for (const { text } of wrong) add("Wrong way", text);
    const items = unique(sources.flatMap((p) => (p.items.length === 1 ? p.items : [])));
    if (items.length > 1) add("Incompatible", `Mixes ${items.join(" and ")} on one belt`);
    else if (sink && sources.length && !sources.some((p) => p.items.some((item) => sink.items.includes(item))))
      add("Incompatible", `Carries ${items[0] ?? "other items"}, but the ${place(sink)} takes ${sink.items.join(" or ")}`);
    if (!sources.length && !wrong.some((w) => w.end === "start")) {
      add("Disconnected", lost(b.from, "No longer starts at") || (node.feeders.length ? "Nothing feeds the belts that join it" : "Incomplete · nothing feeds its start"));
    }
    if (!sink && !wrong.some((w) => w.end === "end")) {
      add("Disconnected", node.blocked ?? (node.joins ? `Joins ${node.joins}, which leads nowhere yet`
        : lost(b.to, "No longer reaches") || "Incomplete · its end is open"));
    }

    const mismatch = found.some((f) => f.status === "Incompatible"), complete = !found.length;
    const certain = complete && sink.items.length === 1 && sources.every((p) => p.items.length === 1);
    const row = { id: b.id, belt: b, from: sources[0] ?? null, to: sink, item: items.length === 1 ? items[0] : null, joins: node.joins,
      material: mismatch ? "mismatch" : certain ? "verified" : complete ? "unverified" : "unknown", capacity: tier.rate };
    if (complete) {
      const offered = sum(sources, (p) => p.rate ?? Infinity), needed = Math.min(offered, sink.rate ?? Infinity);
      const given = sum(sources, (p) => p.limit), limit = Math.min(given, sink.limit);
      for (const p of [...sources, sink]) if (p.rate === undefined) notes.push(`The rate at ${p.name} is unknown`);
      if (Number.isFinite(needed)) {
        const wanted = Math.min(needed, limit), better = tiers.find((t) => t.rate >= wanted - EPS);
        Object.assign(row, { needed, carried: Math.min(wanted, tier.rate) });
        if (wanted > tier.rate + EPS) {
          add("Tier bottleneck", `Carries ${num(tier.rate)} of ${num(wanted)}/min. ` +
            (better ? `A ${better.name} belt carries ${num(better.rate)}` : "No belt tier here carries all of it"));
        } else if (needed > limit + EPS) {
          add("Insufficient capacity", `The belt inside ${sink.limit <= given ? sink.name : unique(sources.map((p) => p.name)).join(" and ")} ` +
            `carries ${num(limit)} of ${num(needed)}/min. A faster belt here does not help`);
        }
        notes.push(`Planned load ${num(needed)} of ${num(tier.rate)}/min · delivery unverified`);
      } else notes.push("Planned load unknown · delivery unverified");
      if (!certain) add("Unverified", "Physically connected, but an end takes several items, so the material is not verified");
    }
    const issues = found.map((f) => f.issue);
    return [b.id, { ...row, status: STATUSES.find((s) => found.some((f) => f.status === s)) ?? "Connected", issues, notes, sources, ownSink: node.sink,
      alone: !node.joins && !node.feeders.length && !node.blocked && !wrong.length }];
  }));
}

// Coexistence with the router and the planner

/**
 * What the router needs to know, as plain data. `credits` are links a finished belt already serves,
 * `offers` are open ends it may continue, `ends` the tiles in front of open ends, where any belt would
 * receive the player's items. `result` must not include an earlier proposal.
 */
export function routingInput(belts, { result, tiers }) {
  if (!belts.length) return undefined;
  const rate = (b) => tiers.find((t) => t.name === b.tier).rate, byId = new Map(belts.map((b) => [b.id, b]));
  const credits = [], offers = [], ends = [];
  for (const row of result.values()) {
    const { belt: b, ownSink, sources, joins } = row, usable = ["Tier bottleneck", "Insufficient capacity", "Connected"].includes(row.status);
    if (!ownSink && !joins) ends.push(ahead(b.path.at(-1)));
    if (usable && ownSink && !ownSink.blueprint) {
      let left = row.carried;
      for (const port of sources.filter((p) => !p.blueprint)) {
        // The slowest belt between this port and the entry.
        let way = Infinity;
        for (let on = [...result.values()].find((r) => touching(r.belt, [port]).sources.length); on; on = result.get(on.joins)) way = Math.min(way, rate(byId.get(on.id)));
        const part = Math.min(left, port.rate ?? 0, port.limit, way);
        if (part > EPS) credits.push({ item: port.items[0], from: port.site, to: ownSink.site, rate: part });
        left -= part;
      }
    }
    if (row.status !== "Disconnected" || !row.alone) continue;
    const port = ownSink ?? (sources.length === 1 ? sources[0] : null);
    if (!port || port.blueprint || port.items.length !== 1 || (ownSink && sources.length)) continue;
    const first = b.path[0], last = b.path.at(-1), { x, y } = ownSink ? ahead(first, -1) : ahead(last);
    offers.push({ belt: b.id, kind: port.kind, site: port.site, contact: port.contact, x, y,
      dir: (ownSink ? back(first.direction) : last.direction) / 4, rate: rate(b) });
  }
  return { credits, offers, ends, belts: belts.map((b) => ({ id: b.id, path: b.path, underground: tiers.find((t) => t.name === b.tier).underground })) };
}

/** Drops proposed routes that the belts now cross, or that continued a belt which has changed. */
export function yieldRoutes(proposal, before, after, tiers, tier) {
  const kept = new Map(after.map((b) => [b.id, b])), invalid = new Set(), tiles = new Set(), ends = new Map();
  const changed = new Set(before.filter((b) => !same([b.tier, b.path], [kept.get(b.id)?.tier, kept.get(b.id)?.path])).map((b) => b.id));
  for (const b of after) {
    for (const t of b.path) tiles.add(key(t));
    ends.set(key(ahead(b.path.at(-1))), b.id);
  }
  const mine = after.filter((b) => tiers.find((t) => t.name === b.tier).underground === tier.underground).flatMap((b) => pairs(b.path));
  for (const route of proposal.routes) {
    const splitters = [route.from, route.join].filter(Boolean).flatMap((tap) => {
      const { direction } = proposal.routes[tap.route].path[tap.at], turn = tap === route.from ? -1 : 1;
      return [tap.side, ahead({ ...tap.side, direction }, turn)];
    });
    if (route.via?.some((id) => changed.has(id)) || [...route.path, ...splitters].some((t) => tiles.has(key(t))) ||
        route.path.some((t) => ends.has(key(t)) && !route.via?.includes(ends.get(key(t)))) ||
        pairs(route.path).some((p) => mine.some((q) => touches(p, q)))) invalid.add(route);
  }
  return dropRoutes(proposal, [], tier, invalid);
}

/**
 * Straight runs of belt as rectangles the planner keeps free, longest first. Tiles inside a district that
 * stays (`held`) are left out, and so are the access lanes of a district about to move onto its belt.
 */
export function beltAreas(belts, held, moved = []) {
  const lanes = new Set(moved.flatMap((s) => (s.layout?.ports ?? []).flatMap((p) => portLane(s, p)?.strip ?? [])).map(key)), runs = [];
  for (const { path } of belts) {
    let run = null;
    for (const t of path) {
      if (held.some((r) => inside(r, t)) || lanes.has(key(t))) { run = null; continue; }
      const row = run && t.y === run.y && run.height === 1 && (t.x === run.x + run.width || t.x === run.x - 1);
      const column = run && t.x === run.x && run.width === 1 && (t.y === run.y + run.height || t.y === run.y - 1);
      if (row) Object.assign(run, { x: Math.min(run.x, t.x), width: run.width + 1 });
      else if (column) Object.assign(run, { y: Math.min(run.y, t.y), height: run.height + 1 });
      else runs.push(run = { x: t.x, y: t.y, width: 1, height: 1 });
    }
  }
  return runs.sort((a, b) => b.width * b.height - a.width * a.height);
}

/** Entities with their centers, as the preview draws proposed routes. */
export const beltEntities = (path, tier) => path.map(({ x, y, direction, type }, i) => ({ name: type ? tier.underground : tier.belt, x: x + .5, y: y + .5, direction,
  ...type && { type }, ...type === "input" && path[i + 1] && { to: { x: path[i + 1].x + .5, y: path[i + 1].y + .5 } } }));

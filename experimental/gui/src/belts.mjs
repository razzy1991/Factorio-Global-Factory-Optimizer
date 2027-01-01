import { toNumber } from "./rational.mjs";
import { distance, findPath, mergePoints, occupancy, splitPoints, steps } from "./belt-grid.mjs";

const EPS = 1e-7;
// Tiles between underground ends. The game export has belt speeds but not this distance.
const TIERS = [["Basic", "", 4], ["Fast", "fast-", 6], ["Express", "express-", 8], ["Turbo", "turbo-", 10]];

/** Route tiers with their items/min. `listed` holds belt rates from the loaded game data. */
export function beltTiers(basic, listed = {}) {
  return TIERS.map(([name, prefix, reach], i) => ({ name, reach,
    belt: prefix + "transport-belt", underground: prefix + "underground-belt", splitter: prefix + "splitter",
    rate: i ? listed[prefix + "transport-belt"] ?? (name === "Turbo" ? 0 : basic * (i + 1)) : basic })).filter((t) => t.rate);
}
/** Logistics belts start at the fast tier. `policy.belt`, the planner's own unit, stays basic. */
export const defaultTier = (tiers) => (tiers.find((t) => t.name === "Fast") ?? tiers[0]).name;

/**
 * A layout entity as built at the logistics tier. Lanes and bridges of matched schematic modules
 * follow it. Checked banks and estimated rows keep the belts they came with.
 */
export const tierEntity = (site, entity, tier) => tier && site.schematic && entity.name === "transport-belt"
  ? { ...entity, name: tier.belt } : entity;

const sum = (rows, value) => rows.reduce((n, row) => n + value(row), 0);
const flowKey = (id, item) => JSON.stringify([id, item]);

// Shared by the route allocations and district diagnostics.
export function operatingOutput(production, item, requested) {
  const actual = production?.achievable?.products[item];
  const fraction = actual ? toNumber(actual.operating) / toNumber(production.required.products[item].operating) : 1;
  return requested * Math.min(1, fraction || 0);
}

// Use the engine's allocations, including reservations for external targets.
// A reduced production plan supplies only its achievable operating fraction.
export function connections(plan) {
  const { districts, links } = plan.districts;
  const supply = new Map(), demand = new Map(), rows = [];
  const placed = new Set(plan.placements.filter((p) => p.status === "placed").map((p) => p.id));
  for (const d of districts) {
    for (const f of d.inputs) demand.set(flowKey(d.id, f.item), f.rate);
    for (const f of d.outputs) {
      supply.set(flowKey(d.id, f.item), placed.has(d.id) ? operatingOutput(plan.production, f.item, f.rate) : 0);
    }
  }
  for (const { item, from, to, rate } of links) {
    const src = flowKey(from, item), dst = flowKey(to, item);
    const requested = Math.min(rate, demand.get(dst) ?? rate);
    const allocated = Math.min(requested, supply.get(src) ?? 0);
    supply.set(src, (supply.get(src) ?? 0) - allocated);
    if (demand.has(dst)) demand.set(dst, demand.get(dst) - requested);
    if (requested > EPS) rows.push({ item, from, to, requested, allocated });
  }
  for (const [key, requested] of demand) {
    const [to, item] = JSON.parse(key);
    if (requested > EPS) rows.push({ item, from: "unallocated", to, requested, allocated: 0 });
  }
  return rows;
}

/**
 * From a port outwards: `strip` holds the tiles still inside the site, `x`, `y` the first one outside,
 * and `dir` points away from the module. Null for a port off the tile grid.
 */
export function portLane(site, { position: [u, v], normal: [dx, dy] }) {
  if (site.orientation) {
    [u, v] = [site.width - v, u];
    [dx, dy] = [-dy, dx];
  }
  const dir = steps.findIndex(([a, b]) => a === dx && b === dy);
  let x = site.x + u + dx / 2 - .5, y = site.y + v + dy / 2 - .5;
  if (dir < 0 || !Number.isInteger(x) || !Number.isInteger(y)) return null;
  const strip = [];
  while (x >= site.x && x < site.x + site.width && y >= site.y && y < site.y + site.height && strip.length <= 4) {
    strip.push({ x, y });
    x += dx;
    y += dy;
  }
  return { x, y, dir, strip };
}

// Only straight approaches through the four-tile access margin. A chain of
// joined modules has one port. A module left apart cannot borrow another's
// belt or punch through a growth bay.
// `limit` is what the belt inside the district carries, `demand` what its modules use or make.
// Belts inside schematic modules follow the logistics tier. All others stay at `belt`, the basic rate.
export function ports(site, belt, tier) {
  const { layout, schematic } = site;
  const result = [];
  for (const port of layout?.ports ?? []) {
    if (port.medium !== "belt" || port.items?.length !== 1) continue;
    const { kind, items: [item] } = port;
    const load = schematic?.ports_required?.find((r) => r.kind === kind && r.item === item);
    const tiered = Boolean(load), share = load ? load.capacity / belt : 1;
    const limit = Math.min(tier.rate, port.capacity ?? Infinity, (tiered ? tier.rate : belt) * share);
    // Flow order, from the entry inward or from the far module to the exit.
    const modules = load && (port.modules ?? [0]).map((module) => ({ module,
      demand: load.planned * (module && module === schematic.repeats - 1 ? schematic.last_utilization : 1) }));
    const demand = modules ? sum(modules, (m) => m.demand) : Infinity, capacity = Math.min(limit, demand);
    if (!(capacity > 0)) continue;
    const lane = portLane(site, port);
    if (lane?.strip.length === 4) result.push({ site, item, kind, ...lane, capacity, limit, demand, tiered, modules, load: 0, feeds: [] });
  }
  return result;
}

/** What each joined module takes or adds in flow order. `load` is the belt beside that module. */
function chainLoads({ site, item, kind, limit, modules }, rate) {
  let left = rate, carried = 0;
  return { site: site.id, item, kind, limit, modules: modules.map(({ module, demand }) => {
    const served = Math.min(demand, left), entering = left;
    left -= served;
    carried += served;
    return { module, demand, served, load: kind === "in" ? entering : carried };
  }) };
}

const carries = (kind, item) => (p) => p.kind === kind && p.items?.length === 1 && p.items[0] === item;
const separate = (site, kind, item) => site.layout?.separate?.find(carries(kind, item));

/** Why a district has no usable port for this flow, or why its other modules cannot share one. */
function apart(site, kind, item) {
  const same = carries(kind, item), lane = separate(site, kind, item);
  if (lane) return `Modules not joined · ${lane.reason}`;
  return site.layout?.ports?.some(same) ? "The port faces a growth bay or another module · no straight approach"
    : "No compatible surface port · mixed lanes and distribution unsupported";
}

const room = (p) => Math.max(0, p.capacity - p.load);
const num = (n) => Number(n.toFixed(3)).toLocaleString("en-US");

/** Split what a full end leaves unmet into its belt and what lies behind it. */
function atCapacity(rest, end, list, kind, item) {
  const parts = [], id = end.site.id;
  for (const p of list.filter((p) => p.narrow && p.demand > p.limit)) {
    const part = Math.min(rest, p.demand - p.limit);
    if (part > EPS) parts.push({ kind: "manual", rate: part, reason: `Manual belt · ${p.manual} is full at ${num(p.limit)}/min · it was not changed` });
    rest -= part;
  }
  for (const tiered of [true, false]) {
    const full = list.filter((p) => !p.narrow && p.tiered === tiered && p.demand > p.limit);
    const part = Math.min(rest, sum(full, (p) => p.demand - p.limit));
    if (!(part > EPS)) continue;
    const carried = num(sum(full, (p) => p.limit));
    parts.push(tiered ? { kind: "belt", rate: part, reason: `Belt capacity · the belt ${kind === "in" ? "into" : "out of"} ` +
        `${id} is full at ${carried} of ${carried}/min, its modules ${kind === "in" ? "use" : "make"} ${num(sum(full, (p) => p.demand))}` }
      : { kind: "fixed-belt", rate: part, reason: `Unchanged belt · the basic belt inside ${id} is full at ${carried}/min in every tier` });
    rest -= part;
  }
  if (!(rest > EPS)) return parts;
  return [...parts, separate(end.site, kind, item) ? { kind: "port", rate: rest, reason: apart(end.site, kind, item) }
    : { kind: "module", rate: rest, reason: `Module capacity · the modules in ${id} ${kind === "in" ? "use" : "make"} no more than ` +
        `${num(sum(list, (p) => p.demand))}/min here` }];
}

/**
 * Why a link is short. Supply first, then what stopped the rest. Only `belt` shortfalls sit on belts
 * that follow the logistics tier, so only those may be answered with a faster one.
 */
function shortfalls(row, connected, source, sink, failure) {
  const unmet = row.requested - connected;
  if (!(unmet > EPS)) return [];
  if (!source || !sink) return [{ kind: "endpoint", rate: unmet, reason: "External or unplaced endpoint · no district port" }];
  const supply = row.requested - row.allocated, parts = [];
  if (supply > EPS) parts.push({ kind: "supply", rate: supply, reason: "Insufficient allocated supply" });
  let rest = row.allocated - connected;
  if (!(rest > EPS)) return parts;
  const ends = [[sink, "in"], [source, "out"]].map(([end, kind]) => {
    const list = end.ports.filter((p) => p.kind === kind && p.item === row.item);
    return { end, kind, list, room: sum(list, room) };
  });
  const closed = ends.find((e) => !e.list.length);
  if (closed) return [...parts, { kind: "port", rate: rest, reason: apart(closed.end.site, closed.kind, row.item) }];
  // Room at both ends means the way between them failed. Otherwise the fuller end is the limit.
  const between = Math.min(rest, ends[0].room, ends[1].room);
  if (between > EPS) parts.push({ rate: between, ...failure });
  rest -= between;
  const [first, second] = ends, full = first.room <= second.room ? first : second;
  return rest > EPS ? [...parts, ...atCapacity(rest, full.end, full.list, full.kind, row.item)] : parts;
}

/** Whether hand-drawn belts alone stopped a search, and which. They stay where the player put them. */
function inTheWay(from, to, grid, probe, tier) {
  const { path } = probe?.left > 0 ? grid.lift(() => findPath(from, to, grid, probe, tier)) : {};
  if (!path) return null;
  const ids = [...new Set(path.map(grid.drawnAt).filter(Boolean))];
  return `Blocked by manual ${ids.join(" and ") || "belts"} · not changed`;
}

/** `credit` is what hand-drawn belts already connect on this link. */
function connect(row, source, sink, grid, budget, tier, credit, probe) {
  const result = { ...row, required: Math.ceil(row.requested / tier.rate), routes: [], connected: credit ?? 0, limited: false, blocked: false,
    ...credit !== undefined && { manual: credit } };
  let failure;
  const left = () => row.allocated - result.connected;
  const list = (end, kind) => end?.ports.filter((p) => p.kind === kind && p.item === row.item) ?? [];
  const outputs = list(source, "out"), inputs = list(sink, "in");
  /** Connect two ports. `starts` branch off belts already leaving `a`, `goals` join belts already leading to `b`. */
  function attempt(a, b, starts, goals) {
    if (Math.min(left(), room(a), room(b)) <= EPS) return;
    // Each belt at a port needs its strip clear. A splitter needs none there.
    const own = [...starts ? [] : [a], ...goals ? [] : [b]], held = grid.open(own);
    const clear = own.every((p) => p.strip.every((t) => grid.free(t, p.site)));
    const drawn = clear ? undefined : own.flatMap((p) => p.strip.map(grid.drawnAt)).find(Boolean);
    const found = !clear ? { reason: drawn ? `Manual ${drawn} already uses this port · not changed` : "Port approach blocked · crossing or alternate port needed" }
      : [starts, goals].some((list) => list && !list.length) ?
        { reason: "No room for a splitter · the shared belt has no straight stretch with free ground beside it" }
      : findPath(starts ?? a, goals ?? b, grid, budget, tier);
    if (!found.path) {
      if (clear && !found.limited) found.reason = inTheWay(starts ?? a, goals ?? b, grid, probe, tier) ?? found.reason;
      grid.hold(held);
      const kind = found.limited ? "search" : "geometry";      // an unfinished search outranks a proven dead end
      if (failure?.kind !== "search") failure = { kind, reason: starts?.length || goals?.length ?
        `${found.reason} ${goals ? "to" : "from"} a splitter on the shared belt` : found.reason };
      result.limited ||= Boolean(found.limited);
      result.blocked = true;
      return;
    }
    const { path, goal, start } = found, planned = Math.min(left(), room(a), room(b));
    grid.accept(path, tier);
    // Entities are path.length. The run also covers the tiles between underground ends.
    const via = own.map((p) => p.manual).filter(Boolean);
    const route = { path, planned, tier: tier.rate, source: a, sink: b, taps: [], ...via.length && { via },
      length: path.reduce((n, t, i) => n + (i ? distance(path[i - 1], t) : 1), 0),
      undergrounds: path.filter((t) => t.type === "input").length };
    for (const [end, point] of [["from", starts && start], ["join", goals && goal]]) if (point) {
      grid.splitter(point);
      point.route.path[point.at] = { ...point.route.path[point.at], type: "splitter" };
      point.route.taps.push({ end, at: point.at });
      route[end] = point;
    }
    a.load += planned;
    b.load += planned;
    a.feeds.push(route);
    b.feeds.push(route);
    result.routes.push(route);
    result.connected += planned;
  }
  if (source && sink) {
    const pairs = outputs.flatMap((a) => inputs.map((b) => ({ a, b, length: distance(a, b) })));
    pairs.sort((a, b) => a.length - b.length);
    // A belt branches only before anything joins it and is joined only after its last branch, so
    // everything at a splitter has one source or one destination and nothing can stray.
    const taps = (route, end) => route.taps.filter((t) => t.end === end).map((t) => t.at);
    const starts = (a) => a.feeds.flatMap((route) =>
      splitPoints(route.path, grid, Math.min(...taps(route, "join"))).map((point) => ({ ...point, route })));
    const goals = (b) => b.feeds.flatMap((route) =>
      mergePoints(route.path, grid, Math.max(...taps(route, "from")) + 1).map((point) => ({ ...point, route })));
    for (const { a, b } of pairs) if (!a.feeds.length && !b.feeds.length) attempt(a, b);
    // Entries already fed take more through a splitter on any belt that leads to them.
    for (const { a, b } of pairs) if (b.feeds.length && !a.feeds.length && left() > EPS && room(b) > EPS) attempt(a, b, undefined, goals(b));
    // Outputs already in use give more through a splitter on any belt that leaves them.
    for (const { a, b } of pairs) if (a.feeds.length && Math.min(left(), room(a), room(b)) > EPS)
      attempt(a, b, starts(a), b.feeds.length ? goals(b) : undefined);
  }
  result.unmet = Math.max(0, row.requested - result.connected);
  result.shortfalls = shortfalls(row, result.connected, source, sink, failure);
  result.reason = result.shortfalls.map((s) => s.reason).join(" · also ");
  return result;
}

/**
 * Splitters share evenly, which starves a district when rates differ. The engine's links form no
 * loops, so flows can be fixed one by one: a source with one route left sends the rest there, and a
 * filled entry with one route left takes the rest from it. At each port the route fixed last takes
 * what the others leave, so every splitter gives priority to the side without it.
 */
function lastRoutes(routes) {
  const open = new Set(routes), last = new Map();
  const only = (r, end) => ![...open].some((q) => q !== r && q[end] === r[end]);
  while (open.size) {
    const list = [...open], next = list.find((r) => only(r, "source") || (only(r, "sink") && room(r.sink) <= EPS))
      ?? list.find((r) => only(r, "sink")) ?? list[0];
    open.delete(next);
    last.set(next.source, next).set(next.sink, next);
  }
  return last;
}

/** The half of a splitter that goes first, named as Factorio does, looking along the belt. */
function priority(route, end, last) {
  const { route: trunk, at, side } = route[end], { x, y, direction } = trunk.path[at], [dx, dy] = steps[(direction / 4 + 3) % 4];
  let r = last.get(end === "from" ? route.source : route.sink);
  while (r && r !== route) r = r[end]?.route;
  const left = side.x === x + dx && side.y === y + dy;
  return left === !r ? "left" : "right";
}

/** Loads per tile, then plain route records without the search's own objects. */
function settle(rows) {
  const routes = rows.flatMap((row) => row.routes), last = lastRoutes(routes);
  for (const route of routes) route.loads = route.path.map(() => 0);
  for (const route of routes) {
    for (let on = route, from = 0; on; from = on.join?.at, on = on.join?.route)
      for (let i = from; i < on.path.length; i++) on.loads[i] += route.planned;
    for (let up = route.from; up; up = up.route.from) for (let i = 0; i <= up.at; i++) up.route.loads[i] += route.planned;
  }
  const at = (route, end) => ({ route: routes.indexOf(route[end].route), at: route[end].at, side: route[end].side,
    // Sources that feed one entry each need no priority where they meet.
    ...(end === "from" || route.sink.feeds.some((r) => r.source.feeds.length > 1)) && { priority: priority(route, end, last) } });
  const plain = new Map(routes.map((r) => {
    const { source, sink, from, join, taps, ...route } = r;
    return [route.path, { ...route,
      // A shared port is reported once, with everything that passes it.
      chains: [...from ? [] : [source], ...join ? [] : [sink]].filter((p) => p.modules?.length > 1).map((p) => chainLoads(p, p.load)),
      ...from && { from: at(r, "from") }, ...join && { join: at(r, "join") } }];
  }));
  return rows.map((row) => ({ ...row, routes: row.routes.map((r) => plain.get(r.path)) }));
}

/** Every proposed entity with its center, as the preview draws it. */
export function routeEntities(routes, tier) {
  const splitters = new Map(routes.flatMap(({ from, join }) => [[from, "output_priority"], [join, "input_priority"]])
    .filter(([tap]) => tap).map(([tap, field]) => [routes[tap.route].path[tap.at], { ...tap, field }]));
  return routes.flatMap(({ path }) => path.map((t, i) => {
    const { x, y, direction, type } = t, tap = splitters.get(t);
    if (tap) return { name: tier.splitter, x: (x + tap.side.x + 1) / 2, y: (y + tap.side.y + 1) / 2, direction,
      ...tap.priority && { [tap.field]: tap.priority } };
    return { name: type ? tier.underground : tier.belt, x: x + .5, y: y + .5, direction,
      ...type && { type }, ...type === "input" && { to: { x: path[i + 1].x + .5, y: path[i + 1].y + .5 } } };
  }));
}

/** Requested and connected items/min between placed districts, with the unmet part by cause. */
function totals(rows) {
  const inside = rows.filter((r) => !r.shortfalls.some((s) => s.kind === "endpoint")), unmet = {};
  for (const { kind, rate } of inside.flatMap((r) => r.shortfalls)) unmet[kind] = (unmet[kind] ?? 0) + rate;
  return { requested: sum(inside, (r) => r.requested), connected: sum(inside, (r) => r.connected), unmet };
}

const LIMITS = { total: 240000, each: 60000, orders: 6 };

/**
 * Accepted paths block later ones, so try a few fixed link orders and keep the best whole result:
 * most connected throughput, then fewest entities, then the earlier order. Fixed orders are the
 * engine's, its reverse and the largest links first. After each, links that found no path move to
 * the front for a retry. Links that met a full belt or module stay put, since no order helps them.
 * One search budget covers every order.
 */
export function routeBelts(plan, map, options, tier, limits = {}) {
  const start = performance.now(), { total, each, orders } = { ...LIMITS, ...limits };
  const sites = plan.placements.filter((p) => p.status === "placed");
  const grid = occupancy(map, sites, options), budget = { left: total, each };
  // An open hand-drawn belt moves its port to its far end. Its own tier limits what passes.
  const { credits, offers, belts: drawn } = options.manual ?? {}, probe = drawn && { left: each, each: each / 4 };
  const continued = (p) => {
    const offer = offers?.find((o) => o.site === p.site.id && o.kind === p.kind && !distance(o.contact, p.strip[0]));
    if (!offer) return p;
    const { x, y, dir, rate, belt: manual } = offer, narrow = rate < p.limit;
    return { ...p, x, y, dir, strip: [], manual, narrow, limit: Math.min(p.limit, rate), capacity: Math.min(p.capacity, rate) };
  };
  const endpoints = new Map(sites.map((site) => [site.id, { site, ports: ports(site, plan.districts.policy.belt, tier).map(continued) }]));
  const links = connections(plan), tried = new Set();
  // Ore entries and target outputs too, so routes leave room for the belts they will need.
  const linked = new Set(links.flatMap(({ item, from, to }) => [flowKey(from, item), flowKey(to, item)]));
  let best;
  function attempt(order) {
    const id = order.join();
    if (tried.has(id) || tried.size >= orders || (best && budget.left <= 0)) return;
    tried.add(id);
    grid.reset();
    for (const end of endpoints.values()) for (const p of end.ports) {
      Object.assign(p, { load: 0, feeds: [] });
      if (linked.has(flowKey(p.site.id, p.item))) grid.hold([p]);
    }
    const rows = [], open = credits?.map((c) => ({ ...c }));
    for (const i of order) {
      const link = links[i];
      let credit = open && 0;
      for (const c of open ?? []) if (c.item === link.item && c.from === link.from && c.to === link.to) {
        const part = Math.min(c.rate, link.allocated - credit);
        c.rate -= part;
        credit += part;
      }
      rows[i] = connect(link, endpoints.get(link.from), endpoints.get(link.to), grid, budget, tier, credit, probe);
    }
    const routes = rows.flatMap((row) => row.routes);
    const result = { rows, routes, connected: sum(rows, (r) => r.connected), count: sum(routes, (r) => r.path.length) };
    if (!best || result.connected > best.connected + EPS ||
        (result.connected > best.connected - EPS && result.count < best.count)) best = { ...result, rows: settle(rows) };
    const front = order.filter((i) => rows[i].blocked);
    attempt([...front, ...order.filter((i) => !front.includes(i))]);
  }
  const engine = links.map((_, i) => i);
  attempt(engine);
  attempt(engine.toReversed());
  attempt(engine.toSorted((a, b) => links[b].allocated - links[a].allocated));
  const routes = best.rows.flatMap((row) => row.routes);
  return { ...best, routes, entities: routeEntities(routes, tier), totals: totals(best.rows), ms: performance.now() - start,
    search: { orders: tried.size, visited: total - budget.left,
      limited: budget.left <= 0 || best.rows.some((r) => r.limited) } };
}

/**
 * The selected tier first, then every other tier for comparison. Each is a complete routing of its
 * own, since a longer tunnel or a wider belt can change the paths.
 */
export function* proposals({ plan, map, options, tiers, selected }) {
  for (const tier of tiers.toSorted((a, b) => (b.name === selected) - (a.name === selected)))
    yield { tier, ...routeBelts(plan, map, options, tier) };
}

/**
 * Compare finished tiers. A link short of belt capacity gets the lowest tier at which none of the
 * links it shares an end with is short of belt capacity, judged by that tier's own routing. Other
 * causes get no advice.
 */
export function advise(results, selected) {
  const sorted = results.toSorted((a, b) => a.tier.rate - b.tier.rate), from = sorted.findIndex((r) => r.tier.name === selected);
  const short = (row) => row.shortfalls.some((s) => s.kind === "belt"), { rows } = sorted[from];
  const label = ({ name, rate }) => `${name} (${num(rate)}/min)`;
  return {
    tiers: sorted.map(({ tier, totals, search }) => ({ name: tier.name, rate: tier.rate, ...totals, limited: search.limited })),
    enough: sorted.find((r) => !r.rows.some(short))?.tier.name ?? null,
    rows: rows.map((row) => {
      if (!short(row)) return null;
      const group = rows.flatMap((r, i) => r.item === row.item && (r.to === row.to || r.from === row.from) ? [i] : []);
      const better = sorted.slice(from + 1).find((r) => !group.some((i) => short(r.rows[i])));
      if (!better) return { tier: null, resolved: false, text: "No available tier removes this belt limit" };
      const rest = sum(group, (i) => better.rows[i].unmet);
      return { tier: better.tier.name, resolved: rest <= EPS, text: rest <= EPS ? `${label(better.tier)} connects all of it`
        : `${label(better.tier)} removes the belt limit, but ${num(rest)}/min here would stay unmet for other reasons` };
    }),
  };
}

/** What routing reads, without the entity lists, for a cheap copy into the worker. */
export function routeJob({ placements, districts, production }, { terrain, resources, structures }, options, tiers, selected) {
  return { map: { terrain, resources, structures }, options, tiers, selected, plan: { districts, production,
    placements: placements.map(({ layout, ...p }) => ({ ...p, layout: layout && { ports: layout.ports, separate: layout.separate } })) } };
}

// Accepted plans are immutable snapshots, including moves, rotations and history replay.
export function currentRoutes(proposal, plan, stale, tier) {
  return proposal?.plan === plan && !stale && proposal?.tier === tier ? proposal : null;
}

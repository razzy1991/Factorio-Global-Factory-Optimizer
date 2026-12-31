import { distance, findPath, occupancy, steps } from "./belt-grid.mjs";

const EPS = 1e-7;
// Tiles between underground ends. The game export has belt speeds but not this distance.
const TIERS = [["Basic", "", 4], ["Fast", "fast-", 6], ["Express", "express-", 8], ["Turbo", "turbo-", 10]];

/** Route tiers with their items/min. `listed` holds belt rates from the loaded game data. */
export function beltTiers(basic, listed = {}) {
  return TIERS.map(([name, prefix, reach], i) => ({ name, reach, underground: prefix + "underground-belt",
    rate: i ? listed[prefix + "transport-belt"] ?? (name === "Turbo" ? 0 : basic * (i + 1)) : basic })).filter((t) => t.rate);
}
const NEEDS_MERGE = "Port limit · the entry is already fed, more needs a splitter or merge (v0.2b)";
const flowKey = (id, item) => JSON.stringify([id, item]);
const rate = (value) => {
  const [n, d = 1] = String(value).split("/");
  return Number(n) / Number(d);
};

// Use the engine's allocations, including reservations for external targets.
// A reduced production plan supplies only its achievable operating fraction.
export function connections(plan) {
  const { districts, links } = plan.districts;
  const supply = new Map(), demand = new Map(), rows = [];
  const placed = new Set(plan.placements.filter((p) => p.status === "placed").map((p) => p.id));
  for (const d of districts) {
    for (const f of d.inputs) demand.set(flowKey(d.id, f.item), f.rate);
    for (const f of d.outputs) {
      const actual = plan.production?.achievable?.products[f.item];
      const fraction = actual ? rate(actual.operating) / rate(plan.production.required.products[f.item].operating) : 1;
      supply.set(flowKey(d.id, f.item), placed.has(d.id) ? f.rate * Math.min(1, fraction || 0) : 0);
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

// Only straight approaches through the four-tile access margin. A chain of
// joined modules has one port. A module left apart cannot borrow another's
// belt or punch through a growth bay.
export function ports(site, belt) {
  const { layout, schematic } = site;
  const result = [];
  for (const port of layout?.ports ?? []) {
    if (port.medium !== "belt" || port.items?.length !== 1) continue;
    const { kind, items: [item] } = port;
    const load = schematic?.ports_required?.find((r) => r.kind === kind && r.item === item);
    const limit = Math.min(belt, port.capacity ?? belt, load?.capacity ?? belt);
    // Flow order, from the entry inward or from the far module to the exit.
    const modules = load && (port.modules ?? [0]).map((module) => ({ module,
      demand: load.planned * (module && module === schematic.repeats - 1 ? schematic.last_utilization : 1) }));
    const capacity = Math.min(limit, modules ? modules.reduce((n, m) => n + m.demand, 0) : belt);
    if (!(capacity > 0)) continue;
    let [u, v] = port.position, [dx, dy] = port.normal;
    if (site.orientation) {
      [u, v] = [site.width - v, u];
      [dx, dy] = [-dy, dx];
    }
    const dir = steps.findIndex(([a, b]) => a === dx && b === dy);
    let x = site.x + u + dx / 2 - .5, y = site.y + v + dy / 2 - .5;
    if (dir < 0 || !Number.isInteger(x) || !Number.isInteger(y)) continue;
    const strip = [];
    while (x >= site.x && x < site.x + site.width && y >= site.y && y < site.y + site.height && strip.length <= 4) {
      strip.push({ x, y });
      x += dx;
      y += dy;
    }
    if (strip.length === 4) result.push({ site, item, kind, x, y, dir, strip, capacity, limit, modules });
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

/** Why a district has no usable port for this flow, or why its other modules cannot share one. */
function apart(site, kind, item) {
  const same = (p) => p.kind === kind && p.items?.length === 1 && p.items[0] === item;
  const lane = site.layout?.separate?.find(same);
  if (lane) return `Modules not joined · ${lane.reason}`;
  return site.layout?.ports?.some(same) ? "The port faces a growth bay or another module · no straight approach"
    : "No compatible surface port · mixed lanes and distribution unsupported";
}

function connect(row, source, sink, grid, budget, tier) {
  const result = { ...row, required: Math.ceil(row.requested / tier.rate), routes: [], nominal: 0, connected: 0,
    limited: false, blocked: false };
  function finish(reason) {
    result.unmet = Math.max(0, row.requested - result.connected);
    result.reason = result.unmet > EPS ? reason : "";
    return result;
  }
  if (!source || !sink) return finish("External or unplaced endpoint · no district port");
  if (!row.allocated) return finish("Insufficient allocated supply");
  const sources = source.ports, sinks = sink.ports;
  const available = (p) => !p.used && p.item === row.item && p.strip.every((t) => grid.free(t, p.site));
  const outputs = sources.filter((p) => p.kind === "out" && available(p));
  const inputs = sinks.filter((p) => p.kind === "in" && available(p));
  if (!outputs.length || !inputs.length) {
    const [end, list, kind] = outputs.length ? [sink, sinks, "in"] : [source, sources, "out"];
    const fed = list.some((p) => p.used && p.kind === kind && p.item === row.item);
    return finish(fed ? NEEDS_MERGE : apart(end.site, kind, row.item));
  }
  const pairs = outputs.flatMap((a) => inputs.map((b) => ({ a, b, length: distance(a, b) })));
  pairs.sort((a, b) => a.length - b.length);
  let failure;
  for (const { a, b } of pairs) {
    if (!available(a) || !available(b)) continue;
    const { path, reason, limited } = findPath(a, b, grid, budget, tier);
    if (!path) {
      if (!result.limited) failure = reason;      // an unfinished search outranks a proven dead end
      result.limited ||= Boolean(limited);
      result.blocked = true;
      continue;
    }
    const planned = Math.min(row.allocated - result.connected, tier.rate, a.capacity, b.capacity);
    grid.accept(path, tier);
    a.used = b.used = true;
    const chains = [a, b].filter((p) => p.modules?.length > 1).map((p) => chainLoads(p, planned));
    // Entities are path.length. The run also covers the tiles between underground ends.
    const length = path.reduce((n, t, i) => n + (i ? distance(path[i - 1], t) : 1), 0);
    result.routes.push({ path, planned, tier: tier.rate, chains, length,
      undergrounds: path.filter((t) => t.type === "input").length });
    result.nominal += tier.rate;
    result.connected += planned;
    if (result.connected >= row.allocated - EPS) return finish("Insufficient allocated supply");
  }
  const lane = [[sink, "in"], [source, "out"]].find(([end, kind]) =>
    end.site.layout?.separate?.some((r) => r.kind === kind && r.items.includes(row.item)));
  return finish(failure ?? (lane ? apart(lane[0].site, lane[1], row.item) : NEEDS_MERGE));
}

const LIMITS = { total: 240000, each: 60000, orders: 6 };
const sum = (rows, value) => rows.reduce((n, row) => n + value(row), 0);

/**
 * Accepted paths block later ones, so try a few fixed link orders and keep the best whole result:
 * most connected throughput, then fewest entities, then the earlier order. Fixed orders are the
 * engine's, its reverse and the largest links first. After each, links that found no path move to
 * the front for a retry. Links waiting for a merge stay put, since no order helps them.
 * One search budget covers every order.
 */
export function routeBelts(plan, map, options, tier, limits = {}) {
  const start = performance.now(), { total, each, orders } = { ...LIMITS, ...limits };
  const sites = plan.placements.filter((p) => p.status === "placed");
  const grid = occupancy(map, sites, options), budget = { left: total, each };
  const endpoints = new Map(sites.map((site) => [site.id, { site, ports: ports(site, plan.districts.policy.belt) }]));
  const links = connections(plan), tried = new Set();
  let best;
  function attempt(order) {
    const id = order.join();
    if (tried.has(id) || tried.size >= orders || (best && budget.left <= 0)) return;
    tried.add(id);
    grid.reset();
    for (const end of endpoints.values()) for (const p of end.ports) p.used = false;
    const rows = [];
    for (const i of order)
      rows[i] = connect(links[i], endpoints.get(links[i].from), endpoints.get(links[i].to), grid, budget, tier);
    const routes = rows.flatMap((row) => row.routes);
    const result = { rows, routes, connected: sum(rows, (r) => r.connected), count: sum(routes, (r) => r.path.length) };
    if (!best || result.connected > best.connected + EPS ||
        (result.connected > best.connected - EPS && result.count < best.count)) best = result;
    const front = order.filter((i) => rows[i].blocked);
    attempt([...front, ...order.filter((i) => !front.includes(i))]);
  }
  const engine = links.map((_, i) => i);
  attempt(engine);
  attempt(engine.toReversed());
  attempt(engine.toSorted((a, b) => links[b].allocated - links[a].allocated));
  return { ...best, ms: performance.now() - start,
    search: { orders: tried.size, visited: total - budget.left,
      limited: budget.left <= 0 || best.rows.some((r) => r.limited) } };
}

/** What routing reads, without the entity lists, for a cheap copy into the worker. */
export function routeJob({ placements, districts, production }, { terrain, resources, structures }, options, tier) {
  return { map: { terrain, resources, structures }, options, tier, plan: { districts, production,
    placements: placements.map(({ layout, ...p }) => ({ ...p, layout: layout && { ports: layout.ports, separate: layout.separate } })) } };
}

// Accepted plans are immutable snapshots, including moves, rotations and history replay.
export function currentRoutes(proposal, plan, stale, tier) {
  return proposal?.plan === plan && !stale && proposal?.tier === tier ? proposal : null;
}

import { distance, findPath, occupancy, steps } from "./belt-grid.mjs";

const EPS = 1e-7;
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

// Only straight approaches through the four-tile access margin. An inner
// repeat cannot borrow another module's belt or punch through a growth bay.
export function ports(site, belt) {
  const { layout, schematic } = site;
  const result = [], counts = new Map();
  for (const port of layout?.ports ?? []) {
    if (port.medium !== "belt" || port.items?.length !== 1) continue;
    const { kind, items: [item] } = port;
    const load = schematic?.ports_required?.find((r) => r.kind === kind && r.item === item);
    const id = flowKey(kind, item), index = counts.get(id) ?? 0;
    counts.set(id, index + 1);
    const last = load && schematic.repeats > 1 && index >= (schematic.repeats - 1) * load.ports;
    const planned = load ? load.planned * (last ? schematic.last_utilization : 1) : belt;
    const capacity = Math.min(belt, port.capacity ?? belt, load?.capacity ?? belt, planned);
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
    if (strip.length === 4) result.push({ site, item, kind, x, y, dir, strip, capacity });
  }
  return result;
}

function connect(row, sources, sinks, grid, budget, tier) {
  const result = { ...row, required: Math.ceil(row.requested / tier), routes: [], nominal: 0, connected: 0 };
  function finish(reason) {
    result.unmet = Math.max(0, row.requested - result.connected);
    result.reason = result.unmet > EPS ? reason : "";
    return result;
  }
  if (!sources || !sinks) return finish("External or unplaced endpoint · no district port");
  if (!row.allocated) return finish("Insufficient allocated supply");
  const available = (p) => !p.used && p.item === row.item && p.strip.every((t) => grid.free(t, p.site));
  const outputs = sources.filter((p) => p.kind === "out" && available(p));
  const inputs = sinks.filter((p) => p.kind === "in" && available(p));
  if (!outputs.length || !inputs.length)
    return finish("No free compatible surface port · shared lanes and distribution unsupported");
  const pairs = outputs.flatMap((a) => inputs.map((b) => ({ a, b, length: distance(a, b) })));
  pairs.sort((a, b) => a.length - b.length);
  let failure;
  for (const { a, b } of pairs) {
    if (!available(a) || !available(b)) continue;
    if (budget.left <= 0) return finish("Search limit reached");
    const { path, reason } = findPath(a, b, grid, budget);
    if (!path) {
      failure = reason;
      continue;
    }
    const planned = Math.min(row.allocated - result.connected, tier, a.capacity, b.capacity);
    grid.accept(path);
    a.used = b.used = true;
    result.routes.push({ path, planned, tier });
    result.nominal += tier;
    result.connected += planned;
    if (result.connected >= row.allocated - EPS) return finish("Insufficient allocated supply");
  }
  return finish(failure ?? "Port limit · additional ports, splitter or merge required");
}

export function routeBelts(plan, map, options, tier) {
  const start = performance.now();
  const sites = plan.placements.filter((p) => p.status === "placed");
  const grid = occupancy(map, sites, options), budget = { left: 120000 };
  const endpoints = new Map(sites.map((s) => [s.id, ports(s, plan.districts.policy.belt)]));
  const rows = connections(plan).map((row) =>
    connect(row, endpoints.get(row.from), endpoints.get(row.to), grid, budget, tier));
  const routes = rows.flatMap((row) => row.routes);
  return { rows, routes, count: routes.reduce((n, r) => n + r.path.length, 0), ms: performance.now() - start };
}

// Accepted plans are immutable snapshots, including moves, rotations and history replay.
export function currentRoutes(proposal, plan, stale, tier) {
  return proposal?.plan === plan && !stale && proposal?.tier === tier ? proposal : null;
}

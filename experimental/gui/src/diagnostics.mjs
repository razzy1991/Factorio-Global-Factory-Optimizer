// Diagnostics describe an accepted engine plan and, separately, its current belt proposal.
import { operatingOutput } from "./belts.mjs";
import { toNumber } from "./rational.mjs";

const EPS = 1e-6;
const known = Number.isFinite;

export function beltLoad(load, capacity) {
  if (!known(load) || !(capacity > 0)) return "Unknown";
  if (load >= capacity - EPS) return "Saturated";
  return load < capacity / 2 ? "Under 50%" : "Partial";
}

function productionRow(production, instance, site, item) {
  const match = site.schematic?.product === item ? site.schematic : null;
  const product = instance.products[item];
  const requested = match?.requested ?? product?.output;
  const installed = match?.installed ?? toNumber(product?.capacity);
  const available = production?.feasible || production?.achievable?.products[item];
  const achievable = match?.achievable ?? (available && known(requested)
    ? operatingOutput(production, item, requested) : undefined);
  let status = "Unknown";
  if (known(requested) && known(achievable)) {
    if (achievable + EPS < requested || installed + EPS < requested) status = "Below target";
    else if (known(installed)) status = installed > requested + EPS ? "Excess" : "Full";
  }
  return { item, requested, installed, achievable, status };
}

// fixed_site reports the obstruction in its message. Never treat an HTTP or replay failure as a collision.
export function rejection(message, ghost, held = []) {
  const match = message.match(/([\w-]+): (overlaps (\S+) or its access space|protected .+? or its clearance|reserved land|water|cliff removal needs consent|resource deposit|unscanned terrain|footprint extends outside map bounds)\./);
  if (!match) return null;
  const [, id, reason, other] = match;
  if (!ghost && !held.includes(id)) return null;
  const status = other ? "Overlap" : /^(protected|reserved)/.test(reason) ? "Protected" : "Terrain";
  return { id, other, status, reason, ghost };
}

export function diagnose(plan, proposal, rejected) {
  const sites = new Map(plan.placements.map(p => [p.id, p]));
  const districts = new Map(plan.districts.districts.map(d => [d.id, d]));
  const nodes = new Map();
  const conflicts = [];
  for (const instance of plan.instances) {
    const { id } = instance, site = sites.get(id);
    const products = districts.get(id).outputs.map(f => productionRow(plan.production, instance, site, f.item));
    const production = ["Below target", "Unknown", "Excess", "Full"].find(s => products.some(p => p.status === s)) ?? "Unknown";
    const placed = site.status === "placed";
    const node = { id, site, products, production, placed, issues: [], placement: placed ? "Clear" : "No site" };
    if (!placed) conflicts.push({ id, status: node.placement, reason: site.reason });
    nodes.set(id, node);
  }
  if (rejected) {
    conflicts.push(rejected);
    for (const id of [rejected.id, rejected.other, rejected.ghost?.id]) {
      if (nodes.has(id)) nodes.get(id).placement = rejected.status;
    }
  }

  // Management keeps unaffected entities for display, but their old totals are stale.
  const routed = Array.isArray(proposal?.rows) && proposal.invalidated === undefined
    && proposal.rows.every(row => known(row.connected) && known(row.unmet));
  const links = [];
  const downstream = new Map(), affected = new Set();
  const internal = new Set();
  for (const row of routed ? proposal.rows : []) {
    const from = nodes.get(row.from), to = nodes.get(row.to);
    // Raw supply, existing capacity and final targets have no proposed route.
    if (!to || (!from && row.from !== "unallocated")) continue;
    internal.add(to);
    if (from) internal.add(from);
    const short = row.unmet > EPS;
    const status = short ? row.connected > EPS ? "Bottleneck" : "Disconnected" : "Connected";
    links.push({ ...row, status });
    if (from) {
      if (!downstream.has(from)) downstream.set(from, []);
      downstream.get(from).push(to);
    }
    if (short) {
      affected.add(to);
      if (!row.connected) {
        to.disconnected = true;
        if (from) from.disconnected = true;
      }
      to.issues.push(`${row.connected ? "Short" : "Missing"} input · ${row.item} from ${row.from}`);
      from?.issues.push(`${row.connected ? "Limited" : "Unconnected"} output · ${row.item} to ${row.to}`);
    }
  }
  // Only a missing input can interrupt other downstream chains. A failed export
  // to one customer does not break a producer's other connected outputs.
  for (const node of nodes.values()) {
    if (!routed) { node.connectivity = "Unknown"; continue; }
    for (const { item } of node.products) {
      if (!plan.districts.links.some(link => link.from === node.id && link.item === item)) {
        node.issues.push("Unconnected output · " + item + " has no assigned destination");
        node.disconnected = true;
      }
    }
    if (!node.placed) {
      affected.add(node);
      node.issues.push(node.site.reason);
    }
    node.connectivity = !node.placed || node.disconnected ? "Disconnected"
      : node.issues.length ? "Incomplete" : internal.has(node) ? "Complete" : "External only";
  }
  for (const node of affected) {
    for (const next of downstream.get(node) ?? []) {
      if (affected.has(next)) continue;
      if (next.connectivity === "Complete") next.connectivity = "Incomplete";
      next.issues.push("Upstream gap · " + node.id);
      affected.add(next);
    }
  }
  const all = [...nodes.values()];
  const groups = {
    meeting: all.filter(n => n.placed && ["Excess", "Full"].includes(n.production)),
    below: all.filter(n => n.placed && n.production === "Below target"),
    disconnected: routed ? all.filter(n => n.connectivity === "Disconnected") : null,
    bottlenecks: routed ? links.filter(r => r.unmet > EPS) : null,
    conflicts,
  };
  const health = Object.fromEntries(Object.entries(groups).map(([key, rows]) => [key, rows?.length ?? null]));
  if (all.some(n => n.placed && n.production === "Unknown")) {
    health.meeting = null;
    health.below = null;
  }
  return { nodes, links, conflicts, rejected, health, groups, routed, tier: routed ? proposal.tier : null };
}

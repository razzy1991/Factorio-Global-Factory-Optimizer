// Turns a checked plan into what the inspector shows, and into the export file.
import { formatRate, toNumber } from "./rational.mjs";
import { itemName } from "./request.mjs";

const CAVEAT = "Nominal rates only. Construction and delivery are not verified in Factorio.";
const REASONS = {
  unplaced: "No site was selected. A limited search does not prove that none exists.",
  blocked: "No eligible land, or the footprint is larger than the map.",
};

export function clearingCounts(footprint, terrain) {
  if (!footprint || !terrain) return null;
  const { x, y, width, height } = footprint;
  const counts = { tree: 0, rock: 0, cliff: 0 };
  for (const r of terrain) {
    if (!Object.hasOwn(counts, r.kind)) continue;
    if (Math.max(x, r.x) < Math.min(x + width, r.x + r.width)
      && Math.max(y, r.y) < Math.min(y + height, r.y + r.height)) counts[r.kind]++;
  }
  return counts;
}

function outcome(plan) {
  const missing = plan.placements.filter((p) => p.status !== "placed").length, all = plan.placements.length;
  const gaps = [missing && `${missing} of ${all} districts have no site.`, !plan.districts.complete && "District materials do not balance."];
  const sites = gaps[0] || "";
  if (plan.status === "infeasible") {
    const percent = formatRate(Math.floor(toNumber(plan.production.uniform_fraction) * 1000) / 10);
    return { title: "Infeasible", detail: `Declared limits allow ${percent}% of the requested rates. ${sites}`.trim() };
  }
  if (plan.status === "partial") return { title: "Partial", detail: `Requested rates are feasible on paper. ${gaps.filter(Boolean).join(" ")}` };
  return { title: "Complete", detail: "Requested rates are feasible on paper, and every new district has a proposed site." };
}

function shortages({ production, districts }) {
  const rows = Object.entries(production.targets).filter(([, t]) => t.deficit !== "0")
    .map(([item, t]) => ({ item, kind: "Target", missing: t.deficit, unit: "/min" }));
  for (const [item, r] of Object.entries(production.required.raw)) {
    if (r.deficit !== "0") rows.push({ item, kind: "Ore limit", missing: r.deficit, unit: "/min" });
  }
  for (const [item, p] of Object.entries(production.required.products)) {
    if (p.machine_deficit) rows.push({ item, kind: "Machine cap", missing: String(p.machine_deficit), unit: " machines" });
  }
  for (const [item, rate] of Object.entries(districts.unmet)) {
    if (!rows.some((r) => r.item === item)) rows.push({ item, kind: "District input", missing: String(rate), unit: "/min" });
  }
  return rows;
}

const mentions = (warning, id) => new RegExp(`(^|[^\\w-])${id.replace(/[^\w-]/g, "\\$&")}(?![\\w-])`).test(warning);

// One module's required belt load per port. These are needs of the plan, not observed delivery.
// `faster` is the logistics tier's speed over the basic belt the plan was checked with.
export function portLoads(schematic, faster = 1) {
  return (schematic.ports_required ?? []).map((p) => ({
    label: `${p.kind === "in" ? "In" : "Out"} · ${itemName(p.item)}${p.ports > 1 ? ` × ${p.ports}` : ""}`,
    planned: p.planned, full: p.full, limit: p.capacity * faster,
    status: p.full === null ? "Not planned" : p.planned > p.capacity * faster ? "Over the limit" : p.full > p.capacity * faster ? "Full use is over" : "Fits",
  }));
}

export function describePlan(plan) {
  const { production, districts } = plan, { required, achievable = null } = production;
  const placed = new Map(plan.placements.map((p) => [p.id, p]));
  return {
    status: plan.status, error: plan.error ?? null, assumptions: production.assumptions,
    outcome: { ...outcome(plan), caveat: CAVEAT },
    targets: Object.entries(production.targets).map(([item, t]) => ({
      item, ...t, share: toNumber(t.requested) ? toNumber(t.achieved) / toNumber(t.requested) : 1,
    })),
    limits: production.limiting_constraints, shortages: shortages(plan),
    machines: Object.entries(required.products).map(([item, p]) => ({
      item, machine: p.machine, requested: p.required_machines, reserve: p.reserved_machines, cap: p.machine_cap,
      reused: p.surplus_used, achievable: achievable?.products[item]?.required_machines ?? null,
    })),
    materials: [
      ...Object.entries(required.raw).map(([item, r]) => ({ item, ore: true, ...r, achievable: achievable?.raw[item]?.required ?? null })),
      ...Object.entries(required.products).map(([item, p]) => ({
        item, ore: false, required: p.required, limit: null, deficit: null, achievable: achievable?.products[item]?.required ?? null,
      })),
    ],
    districts: districts.districts.map((d) => {
      const site = placed.get(d.id), known = site?.status === "placed";
      const notes = plan.warnings.filter((w) => mentions(w, d.id));
      return {
        ...d, estimate: d.size, catalog: site?.catalog, status: site?.status ?? "existing",
        footprint: known ? { x: site.x, y: site.y, width: site.width, height: site.height, orientation: site.orientation ?? 0 } : null,
        why: known ? site.reason ?? null : null,
        reason: known || !site ? null : notes.join(" ") || REASONS[site.status],
      };
    }),
    destinations: plan.destinations ?? [],
    warnings: [...new Set([...plan.warnings, ...districts.warnings])],
  };
}

/** What one placed blueprint adds to the plan, from the engine's report on it. Without a report it was never checked. */
export function blueprintStanding(report) {
  const name = (id) => id.replaceAll("-", " ");
  if (!report) return { tag: "Space only until the next plan", lines: ["Generate or replan to check whether it counts toward production."] };
  if (report.installed === "0") return { tag: "Space only", lines: ["Not counted toward production.", ...report.blockers] };
  const needs = Object.entries(report.operating_inputs).filter(([, n]) => n !== "0").map(([id, n]) => `${formatRate(n)} ${name(id)}/min`);
  return { tag: `Up to ${formatRate(report.installed)} ${name(report.product)}/min`, lines: [
    `This plan uses ${formatRate(report.operating)} of ${formatRate(report.installed)} ${name(report.product)}/min.`,
    ...(needs.length ? [`Needs ${needs.join(", ")}.`] : []),
    ...(report.theoretical !== report.installed ? [`The belts inside it limit this from ${formatRate(report.theoretical)}/min.`] : []),
    "Modeled rate. Power, inserters and delivery are assumed."] };
}

/** The response is kept unchanged. The map itself is private and is left out. */
export function exportPlan({ plan, request, options, summary, when = new Date() }) {
  const demo = plan._demo === true, stamp = when.toISOString().slice(0, 19).replace(/[-:]/g, "").replace("T", "-");
  return {
    filename: `gfoe-${demo ? "DEMO-" : ""}plan-${plan.status}-${stamp}.json`,
    data: {
      ...(demo && { _demo: true }), format: "gfoe-gui-export/0.1", exported_at: when.toISOString(), notice: CAVEAT,
      map_bounds: summary?.bounds ?? null, production_request: request, options, result: plan,
    },
  };
}

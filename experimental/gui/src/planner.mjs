// Save decisions, never a trusted map or a trusted placement verdict.
import { activeDestinations, buildRequest, MACHINES, RECIPES } from "./request.mjs";
import { worldToScreen } from "./viewport.mjs";

export const emptyDecisions = () => ({ locked: [], manual: [], ore: {} });
export const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
export const positionOf = ({ x, y, orientation }) => ({ x, y, orientation });
export const rotate = (p) => ({
  ...p, x: p.x + Math.trunc((p.width - p.height) / 2), y: p.y + Math.trunc((p.height - p.width) / 2),
  width: p.height, height: p.width, orientation: 90 - p.orientation,
});

export function fixedSites(plan, decisions, holdAll = false) {
  const keep = new Set([...decisions.locked, ...decisions.manual]);
  return Object.fromEntries(plan.placements.filter((p) => p.status === "placed" && (holdAll || keep.has(p.id)))
    .map((p) => [p.id, positionOf(p)]));
}

// A numbered district can change recipes when the request changes.
export const identities = (plan) => Object.fromEntries(plan.districts.districts.map((d) => [
  d.id, d.modules.map((m) => [m.machine, ...Object.keys(m.steps).sort()]),
]));

export const siteSizes = (plan) => Object.fromEntries((plan?.placements ?? [])
  .filter((p) => p.status === "placed").map((p) => [p.id, [p.width, p.height]]));

export function checkReplay(plan, previous, fixed, decisions, sizes) {
  const next = identities(plan);
  for (const id of new Set([...Object.keys(fixed), ...Object.keys(decisions.ore), ...decisions.locked, ...decisions.manual])) {
    const p = plan.placements.find((p) => p.id === id);
    if (!p || !same(previous[id], next[id])) throw Error(`Unmatched placement or lock for ${id}. Check the request.`);
    if (sizes && decisions.locked.includes(id) && !same(sizes[id], [p.width, p.height]))
      throw Error(`Locked footprint changed for ${id}. Unlock it before resizing.`);
    if (fixed[id] && (p.status !== "placed" || !same(positionOf(p), fixed[id])))
      throw Error(`Backend did not preserve ${id}.`);
    if (decisions.ore[id] && (p.status === "placed" ? !same(p.assigned_patch?.anchor, decisions.ore[id])
      : !p.patches?.some((patch) => same(patch.anchor, decisions.ore[id]))))
      throw Error(`Unmatched ore source for ${id}.`);
  }
}

export function patchAt(patches, view, point) {
  let nearest = null, distance = 16;
  for (const patch of patches) {
    const p = worldToScreen(view, patch.x, patch.y);
    const delta = Math.hypot(p.x - point.x, p.y - point.y);
    if (delta < distance) { nearest = patch; distance = delta; }
  }
  return nearest;
}

export async function mapId(text) {
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(bytes), (n) => n.toString(16).padStart(2, "0")).join("");
}

export function saveData({ file, planned, plan, decisions }) {
  return {
    format: "gfoe-planner/0.1", source: { name: file.name, sha256: file.digest },
    form: planned.form, production_request: planned.request, options: planned.options,
    districts: identities(plan), sizes: siteSizes(plan), fixed: fixedSites(plan, decisions, true), decisions,
  };
}

export function readSave(data, digest) {
  if (data?.format !== "gfoe-planner/0.1") throw Error("Choose a saved GFOE planner file.");
  if (!digest || data.source?.sha256 !== digest)
    throw Error("Different map. All saved sites and locks are unmatched. Import the original map first.");
  const { form, fixed, decisions, districts } = data;
  const invalid = () => { throw Error("Invalid saved decisions, positions or inputs."); };
  if (Object.hasOwn(form, "__proto__")) invalid();
  if (!form.targets.every((t) => Object.hasOwn(RECIPES, t.item) && typeof t.rate === "string")
      || !Object.entries(MACHINES).every(([k, list]) => list.includes(form.machines[k]))
      || typeof form.allowCliffRemoval !== "boolean" || typeof form.headroom !== "string") invalid();
  const { request } = buildRequest(form);
  const options = { allow_cliff_removal: form.allowCliffRemoval, destinations: activeDestinations(form) };
  if (!request || !same(request, data.production_request) || !same(options, data.options))
    throw Error("Saved production request or preferences changed. Sites and locks need review.");
  for (const value of [fixed, districts, decisions.ore, form.destinations])
    if (!value || typeof value !== "object" || Array.isArray(value)) invalid();
  for (const ids of [decisions.locked, decisions.manual])
    if (!Array.isArray(ids) || ids.some((id) => typeof id !== "string" || !Object.hasOwn(fixed, id))) invalid();
  return { request, options, form, fixed, decisions, districts, sizes: data.sizes };
}

// Save decisions, never a trusted map or a trusted placement verdict.
import { manualTiers, pathProblem } from "./manual-belts.mjs";
import { MAX_PLACED, sincePlan } from "./placement.mjs";
import { activeDestinations, buildRequest, MACHINES, productId, RECIPES } from "./request.mjs";
import { validateManagementState } from "./schema.mjs";
import { worldToScreen } from "./viewport.mjs";

export const SAVE_FORMAT = "gfoe-planner/0.2";
const MANAGED = "gfoe-planner/0.3";
const PLACED = "gfoe-planner/0.4";     // with placed blueprints, managed or not
const DRAWN = "gfoe-planner/0.5";      // with hand-drawn belts, and blueprints or not
const LEGACY = "gfoe-planner/0.1";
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
export const identities = (plan) => Object.fromEntries((plan.districts?.districts ?? []).map((d) => [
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

// Match complete IDs only. A rejection of iron-plate-10 must never free iron-plate-1.
export function rejectedSites(message, decisions) {
  const ids = new Set(message.split(/[^a-z0-9-]+/i));
  return [...new Set([...decisions.locked, ...decisions.manual, ...Object.keys(decisions.ore)])]
    .filter((id) => ids.has(id));
}

export function releaseSite(decisions, id) {
  const ore = { ...decisions.ore };
  delete ore[id];
  return { locked: decisions.locked.filter((v) => v !== id), manual: decisions.manual.filter((v) => v !== id), ore };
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

export function saveData({ file, planned, plan, decisions, blueprints = [], belts = [] }) {
  const counted = sincePlan(blueprints, plan.blueprints).counted.map((b) => b.id);
  return {
    format: belts.length ? DRAWN : blueprints.length ? PLACED : plan.management ? MANAGED : SAVE_FORMAT, source: { name: file.name, sha256: file.digest },
    form: planned.form, production_request: planned.request, options: planned.options,
    districts: identities(plan), sizes: siteSizes(plan), fixed: fixedSites(plan, decisions, true), decisions,
    ...(plan.management && { management: plan.management.state }),
    ...(blueprints.length && { blueprints }),
    ...(counted.length && { counted_blueprints: counted }),     // the others only reserved space in this plan
    ...(belts.length && { manual_belts: belts }),
  };
}

/** Reads the file's text and settles what kind of file it is, before any field is trusted. */
export function parseSave(source) {
  const text = source.replace(/^\ufeff/, "");
  if (!text.trim()) throw Error("The file is empty.");
  let data;
  try { data = JSON.parse(text); } catch (error) { throw Error(`The file is not valid JSON. ${error.message}`); }
  const format = data?.format;
  if (format === DRAWN || format === PLACED || format === MANAGED || format === SAVE_FORMAT || format === LEGACY) return data;
  if (typeof format === "string" && format.startsWith("gfoe-planner/"))
    throw Error(`This plan was saved as ${format}. This version reads ${LEGACY}, ${SAVE_FORMAT}, ${MANAGED}, ${PLACED} and ${DRAWN}.`);
  if (typeof format === "string" && format.startsWith("gfoe-gui-export/"))
    throw Error("This is an exported report, which cannot be reopened. Choose a file made with Save plan.");
  if (data?.generated_chunks !== undefined)
    throw Error("This is a map export, not a saved plan. Use Import map export.");
  throw Error("This is not a saved GFOE plan.");
}

const wrong = (field, message) => { throw Error(`Invalid saved plan: ${field} ${message}. Nothing was changed.`); };
const object = (v, f) => (v !== null && typeof v === "object" && !Array.isArray(v)) || wrong(f, "must be an object");
const array = (v, f) => Array.isArray(v) || wrong(f, "must be a list");
const string = (v, f) => typeof v === "string" || wrong(f, "must be text");
const integer = (v, f) => Number.isSafeInteger(v) || wrong(f, "must be a whole number");
const each = (v, f, check) => { array(v, f); v.forEach((x, i) => check(x, `${f}[${i}]`)); };
const record = (v, f, check) => {
  object(v, f);
  if (Object.hasOwn(v, "__proto__")) wrong(f, "has an unsupported key");
  for (const [k, x] of Object.entries(v)) check(x, `${f}.${k}`, k);
};
const pair = (v, f) => { array(v, f); if (v.length !== 2) wrong(f, "must have two numbers"); v.forEach((n) => integer(n, f)); };

// Key order carries no meaning in JSON, and other tools may change it.
const sorted = (v) => (Array.isArray(v) ? v.map(sorted) : v !== null && typeof v === "object"
  ? Object.keys(v).sort().map((k) => [k, sorted(v[k])]) : v);
const equal = (a, b) => same(sorted(a), sorted(b));

function checkForm(form, catalog, legacy) {
  record(form, "form", () => {});
  each(form.targets, "form.targets", (t, f) => {
    object(t, f);
    if (!productId(t.item) || (legacy && !Object.hasOwn(RECIPES, t.item))) wrong(`${f}.item`, "is not a valid product ID");
    string(t.rate, `${f}.rate`);
  });
  object(form.machines, "form.machines");
  for (const [k, list] of Object.entries(catalog?.machines ?? MACHINES)) if (!list.includes(form.machines[k])) wrong(`form.machines.${k}`, "is not a known machine");
  if (!["net", "gross"].includes(form.basis)) wrong("form.basis", "must be net or gross");
  for (const key of ["installed", "committed", "supply", "caps", "raw"]) record(form[key], `form.${key}`, (value, field, id) => {
    string(value, field);
    if (catalog && !(key === "raw" ? catalog.raw.includes(id) : Object.hasOwn(catalog.products, id)))
      wrong(field, "is unavailable in this catalog");
  });
  string(form.headroom, "form.headroom");
  if (typeof form.allowCliffRemoval !== "boolean") wrong("form.allowCliffRemoval", "must be true or false");
  record(form.destinations, "form.destinations", (p, f) => { object(p, f); integer(p.x, `${f}.x`); integer(p.y, `${f}.y`); });
}

function checkBlueprints(list) {
  const seen = new Set();
  array(list, "blueprints");
  if (list.length > MAX_PLACED) wrong("blueprints", `has more than ${MAX_PLACED} entries`);
  each(list, "blueprints", (b, f) => {
    object(b, f);
    if (!/^blueprint-[1-9]\d{0,8}$/.test(b.id) || seen.has(b.id)) wrong(`${f}.id`, "is not a valid unique ID");
    seen.add(b.id);
    for (const key of ["blueprint", "ref"]) if (!/^[a-f0-9]{64}$/.test(b[key])) wrong(`${f}.${key}`, "is not a library ID");
    string(b.name, `${f}.name`);
    for (const key of ["x", "y", "width", "height"]) integer(b[key], `${f}.${key}`);
    for (const key of ["width", "height"]) if (b[key] < 1) wrong(`${f}.${key}`, "must be positive");
    if (![0, 90, 180, 270].includes(b.orientation)) wrong(`${f}.orientation`, "must be 0, 90, 180 or 270");
    if (typeof b.estimated !== "boolean") wrong(`${f}.estimated`, "must be true or false");
    if (b.annotation !== undefined && !/^[a-f0-9]{64}$/.test(b.annotation)) wrong(`${f}.annotation`, "is not a revision key");
  });
}

/** Checks the shape only. Ground and reach can change, so the diagnostics judge those and keep the belt. */
function checkBelts(list) {
  const seen = new Set(), names = manualTiers(1).map((t) => t.name);
  each(list, "manual_belts", (b, f) => {
    object(b, f);
    if (!/^belt-[1-9]\d{0,8}$/.test(b.id) || seen.has(b.id)) wrong(`${f}.id`, "is not a valid unique ID");
    seen.add(b.id);
    if (b.owner !== "player") wrong(`${f}.owner`, "must be player");
    if (!names.includes(b.tier)) wrong(`${f}.tier`, `must be ${names.join(", ")}`);
    each(b.path, `${f}.path`, (t, k) => {
      object(t, k);
      integer(t.x, `${k}.x`);
      integer(t.y, `${k}.y`);
      if (![0, 4, 8, 12].includes(t.direction)) wrong(`${k}.direction`, "must be 0, 4, 8 or 12");
      if (![undefined, "input", "output"].includes(t.type)) wrong(`${k}.type`, "must be input or output");
    });
    const problem = b.path.length < 2 ? "needs at least two tiles" : pathProblem(b.path, { name: b.tier, reach: Infinity });
    if (problem) wrong(`${f}.path`, `is broken: ${problem}`);
    for (const [end, kind] of [["from", "out"], ["to", "in"]]) {
      if (b[end] === null) continue;
      object(b[end], `${f}.${end}`);
      string(b[end].site, `${f}.${end}.site`);
      if (b[end].kind !== kind) wrong(`${f}.${end}.kind`, `must be ${kind}`);
      if (b[end].item !== null) string(b[end].item, `${f}.${end}.item`);
    }
  });
}

/** Checks a parsed save against the loaded map. The backend still has to accept every site. */
export function readSave(data, digest, catalog) {
  object(data.source, "source");
  string(data.source.sha256, "source.sha256");
  if (!digest || data.source.sha256 !== digest)
    throw Error(`Different map. This plan was saved for ${data.source.name ?? "another export"}, so no sites or locks were applied. Import that exact export first.`);
  const { fixed, decisions, districts, sizes } = data;
  const legacy = data.format === LEGACY;
  const form = legacy ? { ...data.form, basis: "net", supply: {} } : data.form;
  checkForm(form, catalog, legacy);
  const { request } = buildRequest(form);
  const options = { allow_cliff_removal: form.allowCliffRemoval, destinations: activeDestinations(form) };
  const saved = legacy ? { ...data.production_request, target_basis: "net", existing_supply: {} } : data.production_request;
  if (!request || !equal(request, saved) || !equal(options, data.options))
    throw Error("The saved production request or preferences do not match the saved form. Nothing was changed.");
  record(fixed, "fixed", (p, f) => {
    object(p, f);
    integer(p.x, `${f}.x`);
    integer(p.y, `${f}.y`);
    if (![0, 90].includes(p.orientation)) wrong(`${f}.orientation`, "must be 0 or 90");
  });
  record(districts, "districts", array);
  if (sizes !== undefined) record(sizes, "sizes", (v, f) => { pair(v, f); if (Math.min(...v) < 1) wrong(f, "must be positive"); });
  object(decisions, "decisions");
  for (const key of ["locked", "manual"]) each(decisions[key], `decisions.${key}`, (id, f) => {
    if (typeof id !== "string" || !Object.hasOwn(fixed, id)) wrong(f, "has no saved position");
  });
  record(decisions.ore, "decisions.ore", pair);
  if (!legacy) {
    object(sizes, "sizes");
    for (const id of decisions.locked) if (!Object.hasOwn(sizes, id)) wrong("sizes", "missing locked footprint for " + id);
  }
  const drawn = data.format === DRAWN, placed = data.format === PLACED || (drawn && data.blueprints !== undefined);
  const managed = data.format === MANAGED || ((placed || drawn) && data.management !== undefined);
  if (drawn) checkBelts(data.manual_belts);
  if (placed) {
    checkBlueprints(data.blueprints);
    if (data.counted_blueprints !== undefined) each(data.counted_blueprints, "counted_blueprints", (id, f) => {
      if (!data.blueprints.some((b) => b.id === id)) wrong(f, "must name a placed blueprint");
    });
  }
  if (managed) {
    try { validateManagementState(data.management, "management"); }
    catch (error) { throw Error(`Invalid saved plan: ${error.message}. Nothing was changed.`); }
    if (decisions.released !== undefined) each(decisions.released, "decisions.released", (id, f) => {
      if (typeof id !== "string" || !Object.hasOwn(data.management.districts, id)) wrong(f, "must name a managed district");
    });
  } else if (data.management !== undefined || decisions.released !== undefined) {
    wrong("management", `requires ${MANAGED}`);
  }
  if (legacy) {
    const migration = `Older plan on this map. Restore production inputs and destinations? District IDs changed. ` +
      `Cannot restore positions (${Object.keys(fixed).join(", ") || "none"}), locks (${decisions.locked.join(", ") || "none"}) ` +
      `or ore choices (${Object.keys(decisions.ore).join(", ") || "none"}). The original file stays unchanged.`;
    return { request, options, form, migration, fixed: {}, decisions: emptyDecisions(), districts: {}, sizes: {}, blueprints: [], counted: [], belts: [] };
  }
  return { request, options, form, fixed: Object.fromEntries(Object.entries(fixed).map(([id, p]) => [id, positionOf(p)])), decisions, districts, sizes,
    blueprints: placed ? data.blueprints : [], counted: (placed && data.counted_blueprints) || [], belts: drawn ? data.manual_belts : [],
    ...(managed && { management: data.management }) };
}

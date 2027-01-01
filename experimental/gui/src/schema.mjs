// Checks backend responses against experimental/gfoe/API.md. The first wrong field is reported by path.
export const VERSION = "0.1";
export const TERRAIN_KINDS = ["generated", "water", "cliff", "tree", "rock"];
export const STRUCTURE_KINDS = ["structures", "rails", "rail_signals", "rail_supports", "rolling_stock",
  "train_stops", "entity_ghosts", "enemy_spawners", "reserved"];

export class SchemaError extends Error {
  name = "SchemaError";
  constructor(field, message) {
    super(`${field} ${message}`);
    this.field = field;
  }
}

const fail = (field, message) => { throw new SchemaError(field, message); };
const object = (v, f) => (v !== null && typeof v === "object" && !Array.isArray(v)) || fail(f, "must be an object");
const array = (v, f) => Array.isArray(v) || fail(f, "must be a list");
const string = (v, f) => typeof v === "string" || fail(f, "must be text");
const boolean = (v, f) => typeof v === "boolean" || fail(f, "must be true or false");
const number = (v, f) => Number.isFinite(v) || fail(f, "must be a number");
const integer = (v, f) => Number.isSafeInteger(v) || fail(f, "must be a whole number");
const count = (v, f) => (integer(v, f) && v >= 0) || fail(f, "must not be negative");
const size = (v, f) => (integer(v, f) && v > 0) || fail(f, "must be a positive whole number");
const oneOf = (v, options, f) => options.includes(v) || fail(f, `must be one of ${options.join(", ")}`);
const exact = (v, f) => (typeof v === "string" && /^\d+(\/[1-9]\d*)?$/.test(v)) || fail(f, 'must be an exact rate such as "60" or "15/2"');
const each = (v, f, check) => { array(v, f); v.forEach((x, i) => check(x, `${f}[${i}]`)); };
const record = (v, f, check) => { object(v, f); for (const [k, x] of Object.entries(v)) check(x, `${f}.${k}`); };
const fields = (v, f, checks) => { object(v, f); for (const [k, check] of Object.entries(checks)) check(v[k], f ? `${f}.${k}` : k); };
const nullable = (check) => (v, f) => v === null || check(v, f);

export function validateRevisions(data) {
  each(data, "annotations", (row, field) => {
    fields(row, field, { key: string, usable: boolean });
    if (!/^[a-f0-9]{64}$/.test(row.key)) fail(field + ".key", "must be a revision key");
    if (row.usable) {
      fields(row, field, { product: string, rate: exact });
    } else if (row.product !== null || row.rate !== null) {
      fail(field, "must have null product and rate when unavailable");
    }
  });
  return data;
}

export function validateHealth(data) {
  object(data, "response");
  oneOf(data.version, [VERSION], "version");
  oneOf(data.status, ["ok"], "status");
  if (data.app !== undefined) fields(data.app, "app", { milestone: string, branch: nullable(string), commit: nullable(string) });
  if (data.app?.game_data !== undefined) fields(data.app.game_data, "app.game_data", { game_version: string, sha256: string });
  return data;
}

export function validateMap(data) {
  object(data, "response");
  fields(data.bounds, "bounds", { min_x: integer, min_y: integer, max_x: integer, max_y: integer });
  const b = data.bounds;
  if (b.max_x <= b.min_x) fail("bounds.max_x", "must be greater than bounds.min_x");
  if (b.max_y <= b.min_y) fail("bounds.max_y", "must be greater than bounds.min_y");
  const rect = { x: integer, y: integer, width: size, height: size };
  each(data.terrain, "terrain", (t, f) => fields(t, f, { ...rect, kind: (v, k) => oneOf(v, TERRAIN_KINDS, k) }));
  each(data.resources, "resources", (r, f) => fields(r, f, { x: integer, y: integer, name: string, amount: nullable(number) }));
  each(data.structures, "structures", (s, f) => fields(s, f, { ...rect, name: string, kind: (v, k) => oneOf(v, STRUCTURE_KINDS, k) }));
  return data;
}

function requirements(data, f) {
  fields(data, f, {
    raw: (v, k) => record(v, k, (r, p) => fields(r, p, { required: exact, limit: exact, deficit: exact })),
    products: (v, k) => record(v, k, (r, p) => fields(r, p, {
      required: exact, installed: exact, committed: exact, surplus_used: exact, operating: exact, machine: string,
      required_machines: count, reserved_machines: count, machine_cap: nullable(count), machine_deficit: count,
      inputs: (x, q) => record(x, q, exact),
    })),
  });
}

function production(data, f) {
  fields(data, f, {
    feasible: boolean, uniform_fraction: exact,
    targets: (v, k) => record(v, k, (t, p) => fields(t, p, { requested: exact, achieved: exact, deficit: exact })),
    limiting_constraints: (v, k) => each(v, k, (c, p) => fields(c, p, {
      item: string, kind: (x, q) => oneOf(x, ["raw_limit", "machine_cap"], q),
    })),
    assumptions: (v, k) => each(v, k, string), required: requirements,
  });
  if (!data.feasible) requirements(data.achievable, `${f}.achievable`);
}

const flow = (v, f) => fields(v, f, { item: string, rate: number, medium: (x, k) => oneOf(x, ["belt", "fluid"], k), belts: count });

const portLoad = (v, f) => fields(v, f, {
  kind: (x, k) => oneOf(x, ["in", "out"], k), item: string, ports: size, planned: nullable(number), full: nullable(number),
  belts: nullable(number), capacity: number, enough: nullable(boolean),
});

function district(data, f) {
  if (data.schematic) fields(data.schematic, f + ".schematic", {
    product: string, repeats: size, reserved: count, reason: string, requested: number, installed: number,
    surplus: number, ingredient_limited: number, achievable: number, utilization: number, last_utilization: number,
    ports_required: (v, k) => v === undefined || each(v, k, portLoad),     // added in RC3
  });
  fields(data, f, {
    id: string, kind: string, protected: boolean,
    modules: (v, k) => each(v, k, (m, p) => fields(m, p, {
      machine: string, machines: count,
      steps: (x, q) => record(x, q, (s, r) => fields(s, r, { machines: count })),
    })),
    inputs: (v, k) => each(v, k, flow), outputs: (v, k) => each(v, k, flow),
  });
  if (data.protected && data.size === null) return;     // an existing site has no proposed size
  array(data.size, `${f}.size`);
  size(data.size[0], `${f}.size[0]`);
  size(data.size[1], `${f}.size[1]`);
}

const engine = (v, f) => oneOf(v, ["gfoe-engine/0.1"], f);
const basis = (v, f) => oneOf(v, ["net", "gross"], f);
const strings = (v, f) => each(v, f, string);

export function validateCatalog(data) {
  fields(data, "", {
    engine, raw: strings, machines: (v, f) => fields(v, f, { crafting: strings, smelting: strings }),
    defaults: (v, f) => fields(v, f, { target_basis: basis, machines: object, headroom: exact }),
    products: (v, f) => record(v, f, (r, k) => fields(r, k, { category: string, ingredients: object })),
    limits: (v, f) => fields(v, f, { machines: size, districts: size }),
    belts: (v, f) => v === undefined || record(v, f, (n, k) => { if (!(number(n, k), n > 0)) fail(k, "expected a positive rate"); }),
  });
  if (!Object.keys(data.products).length) fail("products", "cannot be empty");
  for (const category of ["crafting", "smelting"])
    oneOf(data.defaults.machines[category], data.machines[category], "defaults.machines." + category);
  return data;
}

export function validateReferences(data) {
  record(data, "references", (row, f) => fields(row, f, {
    status: (v, k) => oneOf(v, ["schematic"], k), width: size, height: size, reserves: array,
    entities: (v, k) => each(v, k, (e, p) => fields(e, p, { name: string, x: number, y: number, direction: integer })),
    steps: (v, k) => record(v, k, (s, p) => fields(s, p, { machines: size, machine: string })),
  }));
  return data;
}

export function validateManagementState(state, field = "management.state") {
  fields(state, field, {
    districts: object, links: array, retired: strings, retained: strings, guards: strings,
    options: (v, f) => fields(v, f, { fixed: object, reserved: array }),
  });
  return state;
}

function validateEngine(data) {
  engine(data.engine, "engine");
  record(data.targets, "targets", (r, f) => fields(r, f, {
    basis, requested: exact, net: nullable(exact), gross: nullable(exact), achieved: exact, deficit: exact,
    status: (v, k) => oneOf(v, ["planned", "short", "incomplete", "unsupported"], k),
  }));
  const rows = (checks) => (v, f) => each(v, f, (r, k) => fields(r, k, checks));
  if (data.management !== undefined) fields(data.management, "management", {
    state: validateManagementState, changed: strings, affected_links: rows({ item: string, from: string, to: string }),
  });
  if (data.blueprints !== undefined) each(data.blueprints, "blueprints", (r, f) => fields(r, f, {
    id: string, blueprint: string, ref: string, x: integer, y: integer, width: size, height: size, orientation: integer,
    installed: exact, operating: exact, inputs: (v, k) => record(v, k, exact), operating_inputs: (v, k) => record(v, k, exact),
    blockers: strings, ports: array, product: (v, k) => r.installed === "0" || string(v, k), theoretical: (v, k) => r.installed === "0" || exact(v, k),
  }));
  fields(data.requirements, "requirements", {
    raw: (v, f) => record(v, f, (r, k) => fields(r, k, { required: exact, limit: nullable(exact), deficit: exact })),
    products: (v, f) => record(v, f, (r, k) => fields(r, k, {
      net_target: exact, internal_consumption: exact, gross_required: exact, existing_supply_used: exact,
      idle_capacity_used: exact, new_production: exact, machine: string, required_machines: count,
      installed_machines: count, installed_capacity: exact, placed_capacity: exact, spare_capacity: exact, districts: strings,
      ...(r.directed !== undefined && { directed: exact, automatic: exact, excess_output: exact }),
    })),
  });
  array(data.placements, "placements");
  const pending = new Map(data.placements.map((p) => [p?.id, p]));
  each(data.instances, "instances", (i, f) => {
    fields(i, f, { id: string, placement: string, products: (v, k) => record(v, k, (r, p) =>
      fields(r, p, { output: number, capacity: exact, machines: count, utilization: number })) });
    if (data.management) boolean(i.explicit, f + ".explicit");
    fields(i.layout, f + ".layout", { id: nullable(string), size: (v, k) => {
      if (!Array.isArray(v) || v.length !== 2) fail(k, "expected width and height");
      each(v, k, size);
    },
      readiness: (v, k) => oneOf(v, ["construction-ready", "blueprint-backed", "schematic"], k) });
    const site = pending.get(i.id);
    if (site?.status !== i.placement) fail(f, "must match a placement");
    if (i.placement === "placed" && i.layout.readiness !==
      (site.layout?.status === "validated" ? "construction-ready" : site.layout?.status))
      fail(f, "readiness disagrees with preview");
    pending.delete(i.id);
  });
  if (pending.size) fail("instances", "missing a proposed district");
  fields(data.gaps, "gaps", {
    shortfalls: rows({ item: string, kind: string, required: exact, available: exact, deficit: exact, unit: string }),
    unsupported: rows({ item: string, reason: string, requested: exact }),
    missing_layouts: rows({ products: strings, districts: strings, reason: string }),
    unplaced: rows({ district: string, status: string, reason: string }),
  });
  rows({ kind: string, item: nullable(string), estimate: exact, unit: string, detail: string })(data.unmodeled, "unmodeled");
  const targets = Object.values(data.targets);
  if (targets.some((t) => t.status === "unsupported" ? t.net !== null || t.gross !== null : t.net === null || t.gross === null))
    fail("targets", "only unsupported products have no net or gross rate");
  if (targets.filter((t) => t.status === "unsupported").length !== data.gaps.unsupported.length ||
      data.gaps.unsupported.some((g) => data.targets[g.item]?.status !== "unsupported"))
    fail("gaps.unsupported", "must match unsupported targets");
  if (data.placements.filter((p) => p.status !== "placed").length !== data.gaps.unplaced.length ||
      data.gaps.unplaced.some((g) => !data.placements.some((p) => p.id === g.district && p.status === g.status)))
    fail("gaps.unplaced", "must match missing placements");
  if (!targets.length || (data.status === "complete" && targets.some((t) => t.status !== "planned")))
    fail("targets", "inconsistent with plan status");
  if (data.production === null && (data.status !== "infeasible" || data.districts !== null || data.placements.length ||
      !data.gaps.unsupported.length || targets.some((t) => t.status !== "unsupported")))
    fail("production", "may be null only for all-unsupported requests");
}

export function validatePlan(data) {
  object(data, "response");
  oneOf(data.version, [VERSION], "version");
  oneOf(data.status, ["complete", "partial", "infeasible"], "status");
  if (data.engine !== undefined) {
    validateEngine(data);
    if (data.production === null) {
      each(data.warnings, "warnings", string);
      return data;
    }
  }
  production(data.production, "production");
  fields(data.districts, "districts", {
    links: (v, k) => v === undefined || each(v, k, (link, path) =>
      fields(link, path, { from: string, to: string, item: string, rate: number })),
    policy: (v, k) => v === undefined || fields(v, k, { belt: size }),
    complete: boolean, districts: (v, k) => each(v, k, district), unmet: (v, k) => record(v, k, number),
    shortages: (v, k) => record(v, k, exact), warnings: (v, k) => each(v, k, string),
    reused: (v, k) => record(v, k, (r, p) => fields(r, p, { output: exact })),
  });
  each(data.warnings, "warnings", string);
  if (data.destinations !== undefined) each(data.destinations, "destinations", (d, f) => fields(d, f, {
    item: string, x: nullable(integer), y: nullable(integer), haul: nullable(number),
    basis: (v, k) => oneOf(v, ["marked", "supply", "none", "existing"], k),
    legs: (v, k) => each(v, k, (l, p) => fields(l, p, { from: string, rate: number, tiles: nullable(number) })),
  }));

  const expected = new Set(data.districts.districts.filter((d) => !d.protected).map((d) => d.id)), seen = new Set();
  each(data.placements, "placements", (p, f) => {
    fields(p, f, { id: string, status: (v, k) => oneOf(v, ["placed", "unplaced", "blocked"], k) });
    if (!expected.has(p.id)) fail(`${f}.id`, `"${p.id}" is not a proposed district`);
    if (seen.has(p.id)) fail(`${f}.id`, `"${p.id}" appears twice`);
    seen.add(p.id);
    let [w, h] = data.districts.districts.find((d) => d.id === p.id).size;
    if (p.footprint_source === "catalog") {
      fields(p.catalog, `${f}.catalog`, { index: count, access: size, core: array });
      if (p.catalog.core.length !== 2) fail(f, "expected catalog width and height");
      [w, h] = p.catalog.core.map((n) => { size(n, f); return n + 2 * p.catalog.access; });
    }
    if (p.layout !== undefined) {
      if (p.status !== "placed") fail(f, "layout requires a placed district");
      fields(p.layout, f, { status: (v, k) => oneOf(v, ["schematic", "blueprint-backed", "validated"], k) });
      if (p.layout.status === "validated" && p.catalog?.index !== 0) fail(f, "expected a plate bank");
      if (p.schematic && (p.catalog || p.layout.status !== "schematic")) fail(f, "expected a schematic");
      if (p.layout.ports) each(p.layout.ports, f, (port, k) => {
        fields(port, k, { position: array, normal: array, kind: (v, key) => oneOf(v, ["in", "out"], key) });
        const [x, y] = port.position, [dx, dy] = port.normal;
        if (![x, y].every(Number.isFinite) || ![dx, dy].every(Number.isInteger) || Math.abs(dx) + Math.abs(dy) !== 1 ||
            x < 1 || y < 1 || x > w - 1 || y > h - 1) fail(k, "invalid port or access");
        if (port.modules === undefined) return;
        each(port.modules, k + ".modules", count);
        if (!port.modules.length || new Set(port.modules).size !== port.modules.length ||
            port.modules.some((m) => m >= (p.schematic?.repeats ?? 1))) fail(k + ".modules", "expected distinct built modules");
      });
      if (p.layout.separate) each(p.layout.separate, `${f}.separate`, (row, k) =>
        fields(row, k, { kind: (v, key) => oneOf(v, ["in", "out"], key), items: strings, reason: string }));
      each(p.layout.entities, f, (e, k) => {
        fields(e, k, { name: string, x: number, y: number, direction: (v, key) => oneOf(v, [0, 4, 8, 12], key) });
        if (e.x < 0 || e.y < 0 || e.x >= w || e.y >= h) fail(k, "outside district");
      });
      each(p.layout.reserves, f, (r, k) => {
        fields(r, k, { x: count, y: count, width: size, height: size });
        if (r.x + r.width > w || r.y + r.height > h) fail(k, "outside district");
      });
    }
    const patch = (v, k) => {
      fields(v, k, { name: string, x: number, y: number, anchor: array, stock: nullable(number) });
      if (v.anchor.length !== 2 || !v.anchor.every(Number.isSafeInteger)) fail(k, "invalid patch anchor");
    };
    if (p.patches !== undefined) each(p.patches, f, patch);
    if (p.assigned_patch !== undefined) patch(p.assigned_patch, f);
    for (const key of ["x", "y", "width", "height"]) {
      if (p.status !== "placed") p[key] === null || fail(`${f}.${key}`, `must be null when a district is ${p.status}`);
      else (key === "x" || key === "y" ? integer : size)(p[key], `${f}.${key}`);
    }
    if (p.orientation !== undefined) {
      if (p.status !== "placed") fail(`${f}.orientation`, "requires a placed district");
      oneOf(p.orientation, [0, 90], `${f}.orientation`);
      if (p.width !== (p.orientation ? h : w) || p.height !== (p.orientation ? w : h))
        fail(`${f}.orientation`, "must agree with the estimated size and footprint");
    }
  });
  for (const id of expected) if (!seen.has(id)) fail("placements", `has no entry for district "${id}"`);

  // A status must agree with its own content, so a plan can never look better than it is.
  const missing = data.placements.find((p) => p.status !== "placed");
  if (data.status !== "infeasible" && !data.production.feasible) fail("status", `is ${data.status}, but production is not feasible`);
  if (data.status === "infeasible" && data.production.feasible) fail("status", "is infeasible, but production is feasible");
  if (data.status === "complete" && missing) fail("status", `is complete, but ${missing.id} is ${missing.status}`);
  if (data.status === "complete" && !data.districts.complete) fail("status", "is complete, but the district materials do not balance");
  if (data.status === "partial" && !missing && data.districts.complete && !(data.engine && data.gaps.unsupported.length))
    fail("status", "is partial, but nothing is missing");
  return data;
}

// Blueprints the player places by hand. The engine decides which ones count toward production.
import { clearance } from "./belt-grid.mjs";

/** The backend accepts this many reserved rectangles, and as many blueprints, in one request. */
export const MAX_PLACED = 64;

const overlaps = (a, b) => a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;
const padded = (r, n) => ({ x: r.x - n, y: r.y - n, width: r.width + 2 * n, height: r.height + 2 * n });
const inside = (r, x, y) => x >= r.x && y >= r.y && x < r.x + r.width && y < r.y + r.height;

/** Whole tiles around a library entry's envelope. Its entities keep their place on the tile grid. */
export function footprint({ box: [left, top, right, bottom], confidence }, layout) {
  const x = Math.floor(left), y = Math.floor(top), dx = left - x, dy = top - y;
  const shift = (rows) => rows.map((e) => ({ ...e, x: e.x + dx, y: e.y + dy }));
  return {
    width: Math.ceil(right) - x, height: Math.ceil(bottom) - y, estimated: confidence !== "verified",
    layout: dx || dy ? { entities: shift(layout.entities), tiles: shift(layout.tiles) } : layout,
  };
}

/** The unturned width × height layout as drawn at 0, 90, 180 or 270 degrees clockwise. */
export function turnLayout(layout, width, height, orientation) {
  let { entities, tiles } = layout, wide = width, tall = height;
  for (let angle = 0; angle < orientation; angle += 90) {
    const from = tall;
    entities = entities.map((e) => ({ ...e, x: from - e.y, y: e.x, width: e.height, height: e.width, direction: (e.direction + 4) % 16 }));
    tiles = tiles.map((t) => ({ ...t, x: from - t.y, y: t.x }));
    [wide, tall] = [tall, wide];
  }
  return { entities, tiles };
}

/** Adds the turned drawing to a placement. Without a matching one it keeps its rectangle and says why in `lost`. */
export function withLayout(p, shape) {
  if (!shape?.layout) return { ...p, lost: shape?.lost ?? "Missing from the Blueprint Library" };
  const [width, height] = p.orientation % 180 ? [p.height, p.width] : [p.width, p.height];
  if (shape.width !== width || shape.height !== height) return { ...p, lost: "The library copy has a different size now" };
  shape.turned ??= {};
  return { ...p, layout: shape.turned[p.orientation] ??= turnLayout(shape.layout, width, height, p.orientation) };
}

/** One quarter turn about the middle: 1 clockwise, -1 counterclockwise. */
export const turn = (p, quarter = 1) => ({
  ...p, x: p.x + Math.trunc((p.width - p.height) / 2), y: p.y + Math.trunc((p.height - p.width) / 2),
  width: p.height, height: p.width, orientation: (p.orientation + quarter * 90 + 360) % 360,
});

/**
 * Why a rectangle cannot go here, or null. Mirrors the planner's `obstruction` and the routing grid,
 * but reads the map's rectangles directly, so it can follow the pointer on a large map.
 */
export function obstruction(map, box, { sites = [], blueprints = [], belts = [], options = {} } = {}) {
  const site = sites.find((s) => s.status === "placed" && overlaps(box, s));
  if (site) return `Overlaps ${site.id} or its access space`;
  const other = blueprints.find((b) => overlaps(box, b));
  if (other) return `Overlaps the blueprint ${other.name}`;
  const belt = belts.find((b) => b.path.some((t) => inside(box, t.x, t.y)));
  if (belt) return `Overlaps your ${belt.id}`;
  if (options.reserved?.some((r) => overlaps(box, r))) return "Overlaps reserved land";
  for (const s of map.structures) {
    if (!overlaps(box, padded(s, clearance(s)))) continue;
    return s.kind === "reserved" ? "Overlaps reserved land" : `Too close to ${s.name.replaceAll("-", " ")} or its clearance`;
  }
  const scanned = new Map();
  for (const t of map.terrain) {
    if (!overlaps(box, t)) continue;
    if (t.kind === "water") return "Overlaps water";
    if (t.kind === "cliff" && !options.allow_cliff_removal) return "Overlaps cliffs, and cliff removal is off";
    if (t.kind === "generated") {
      scanned.set(`${t.x},${t.y}`, (Math.min(box.x + box.width, t.x + t.width) - Math.max(box.x, t.x)) *
        (Math.min(box.y + box.height, t.y + t.height) - Math.max(box.y, t.y)));
    }
  }
  if (map.resources.some((r) => inside(box, r.x, r.y))) return "Overlaps a resource patch";
  const area = [...scanned.values()].reduce((a, b) => a + b, 0);
  return area < box.width * box.height ? "Reaches land that is not scanned" : null;
}

export const blueprintAt = (list, x, y) => list.find((b) => inside(b, x, y)) ?? null;
export const nextId = (list) => `blueprint-${1 + Math.max(0, ...list.map((b) => Number(b.id.split("-")[1])))}`;
export const reservedAreas = (list) => list.map(({ x, y, width, height }) => ({ x, y, width, height }));

/** The rows the engine accepts. It refuses a request with any other field. */
export const blueprintRows = (list) => list.map(({ id, blueprint, ref, name, x, y, width, height, orientation, estimated, annotation }) =>
  ({ id, blueprint, ref, name, x, y, width, height, orientation, estimated, ...(annotation && { annotation }) }));

/** Whether a report is about this blueprint as it is now. Where it stands does not change its rate. */
export const sameRevision = (b, report) => report?.id === b.id && report.blueprint === b.blueprint && report.ref === b.ref &&
  (report.annotation ?? null) === (b.annotation ?? null);

/**
 * The blueprints on the map against the plan's reports. `counted` were in that plan. `pending` were not, so the
 * plan saw only their space. `gone` are reports the plan relies on for blueprints deleted or changed since.
 */
export function sincePlan(blueprints, reports = []) {
  const reported = (b) => reports.some((r) => sameRevision(b, r));
  return { counted: blueprints.filter(reported), pending: blueprints.filter((b) => !reported(b)),
    gone: reports.filter((r) => r.installed !== "0" && !blueprints.some((b) => sameRevision(b, r))) };
}

/** Splits a request. The engine reserves the ground of `blueprints` itself, so only the others go in as areas. */
export function planShare(list, counted) {
  const share = list.filter((b) => counted.includes(b.id));
  return { blueprints: share.length ? blueprintRows(share) : undefined, reserve: list.filter((b) => !counted.includes(b.id)) };
}

const typing = "input:not([type=checkbox]), select, textarea, [contenteditable]";
const actions = { q: "copy", delete: "delete", escape: "cancel", b: "belts", u: "underground" };

/** What a key press asks for on the map, or null. */
export function shortcut({ key, target, shiftKey, ctrlKey, altKey, metaKey, repeat }, libraryOpen = false) {
  if (libraryOpen || ctrlKey || altKey || metaKey || repeat || target?.matches?.(typing)) return null;
  const pressed = key.toLowerCase();
  if (pressed === "r") return shiftKey ? "counterclockwise" : "clockwise";
  return actions[pressed] ?? null;
}

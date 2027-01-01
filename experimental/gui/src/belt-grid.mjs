import { SparseRaster } from "./raster.mjs";

// Tile coordinates are top-left. Directions use clockwise quarter turns from north.
export const steps = [[0, -1], [1, 0], [0, 1], [-1, 0]];
export const key = ({ x, y }) => x + "," + y;
export const distance = (a, b) => Math.abs(a.x - b.x) + Math.abs(a.y - b.y);

export const span = (a, b) => a.y === b.y ? { row: true, line: a.y, lo: Math.min(a.x, b.x), hi: Math.max(a.x, b.x) }
  : { row: false, line: a.x, lo: Math.min(a.y, b.y), hi: Math.max(a.y, b.y) };
export const touches = (a, b) => a.row === b.row && a.line === b.line && a.lo <= b.hi && b.lo <= a.hi;

/** Tiles kept clear around an existing structure, as in preview_map.protected_box. */
export const clearance = ({ kind, name }) => kind === "rails" || (kind === "entity_ghosts" && name.includes("rail")) ? 6
  : kind === "enemy_spawners" ? 8 : kind === "reserved" ? 0 : 1;

export function occupancy(map, sites, options = {}) {
  // Mirror preview_map.masks, including protection beyond structure hitboxes.
  // `mask` holds free surface tiles. `below` differs only under existing plain belts, which a tunnel may pass.
  const mask = new SparseRaster(), below = new SparseRaster(), taken = new Set(), exits = new Set(), ends = [];
  let pairs = [];
  // Hand-drawn belts stay for good, like structures. `open` holds the tiles in front of their open ends.
  const drawn = new Map(options.manual?.belts.flatMap((b) => b.path.map((t) => [key(t), b.id]))), open = new Set();
  const drawnPairs = options.manual?.belts.flatMap(({ path, underground }) =>
    path.flatMap((t, i) => t.type === "input" ? [{ ...span(t, path[i + 1]), name: underground }] : [])) ?? [];
  const holdOpen = () => options.manual?.ends.forEach((t) => open.add(key(t)));
  let lifted = false;
  holdOpen();
  const manual = (p) => !lifted && (drawn.has(key(p)) || open.has(key(p)));
  function paint(r, value, pad = 0, rasters = [mask, below]) {
    for (const raster of rasters) raster.fill(r.x - pad, r.y - pad, r.width + 2 * pad, r.height + 2 * pad, value);
  }
  for (const r of map.terrain) if (r.kind === "generated") paint(r, 1);
  for (const r of map.terrain) {
    if (r.kind === "water" || (r.kind === "cliff" && !options.allow_cliff_removal)) paint(r, 0);
  }
  for (const r of map.resources) paint({ x: r.x, y: r.y, width: 1, height: 1 }, 0);
  for (const r of map.structures) {
    const entity = r.kind === "structures" || r.kind === "entity_ghosts";
    paint(r, 0, clearance(r), entity && r.name.endsWith("transport-belt") ? [mask] : undefined);
    if (entity && r.name.endsWith("underground-belt")) ends.push(r);      // direction and partner are unknown
  }
  for (const r of options.reserved ?? []) paint(r, 0);
  const built = new SparseRaster();
  for (const r of sites) built.fill(r.x, r.y, r.width, r.height, 1);
  const inside = (p, r) => p.x >= r.x && p.y >= r.y && p.x < r.x + r.width && p.y < r.y + r.height;
  const outside = (p, owner) => !built.get(p.x, p.y) || Boolean(owner) && !sites.some((r) => r !== owner && inside(p, r));
  return {
    free: (p, owner) => mask.get(p.x, p.y) === 1 && !taken.has(key(p)) && !exits.has(key(p)) && !manual(p) && outside(p, owner),
    /** A tunnel may pass here. Only belts are ignored, proposed or existing. */
    under: (p) => below.get(p.x, p.y) === 1 && outside(p),
    /** Same-tier ends pair with the nearest one on their line, so two spans may never touch. */
    pairFree(a, b, tier) {
      const s = span(a, b);
      if ([...pairs, ...lifted ? [] : drawnPairs].some((q) => q.name === tier.underground && touches(q, s))) return false;
      // Existing ends on both sides, near enough to be one pair, would be cut off from each other.
      const on = ends.filter((e) => e.name === tier.underground && (s.row ? e.y : e.x) === s.line).map((e) => s.row ? e.x : e.y);
      const before = Math.max(...on.filter((n) => n < s.lo)), after = Math.min(...on.filter((n) => n > s.hi));
      return !(after - before - 1 <= tier.reach);
    },
    accept(path, tier) {
      path.forEach((tile, i) => {
        taken.add(key(tile));
        if (tile.type === "input") pairs.push({ ...span(tile, path[i + 1]), name: tier.underground });
      });
    },
    /** No proposed belt here. Existing belts already keep a tile's distance from any free tile. */
    idle: (p) => !taken.has(key(p)) && !manual(p),
    /** Hold a splitter's second half and the tile at its idle end, so nothing enters or leaves there. */
    splitter({ side, idle }) {
      taken.add(key(side));
      taken.add(key(idle));
    },
    /** Keep the first tile outside a port clear until `open` gives it to the port's own route. Tunnels may pass. */
    hold: (ports) => ports.forEach((p) => exits.add(key(p))),
    /** Returns the ports whose exits were held. */
    open: (ports) => ports.filter((p) => [exits.delete(key(p)), open.delete(key(p))].includes(true)),
    reset() { taken.clear(); exits.clear(); pairs = []; holdOpen(); },
    /** The hand-drawn belt on this tile, if any. */
    drawnAt: (p) => drawn.get(key(p)),
    /** Answers `ask` as if no hand-drawn belt were there, to tell whether one is in the way. */
    lift(ask) {
      lifted = true;
      try { return ask(); } finally { lifted = false; }
    },
  };
}

/**
 * Places for a splitter on this accepted path. It replaces one surface tile and covers the tile
 * beside it. A splitter only takes items from straight behind, so the tiles before, at and after it
 * must run the same way. `open` is the tile where the other belt meets the second half, ahead (1) or
 * behind (-1), and `idle` the one at its other end. Both halves and `open` stay outside districts,
 * including their access margins.
 */
function splitterPoints(path, grid, end, first, last) {
  const points = [];
  for (let at = Math.max(1, first); at < Math.min(path.length - 1, last); at++) {
    const { x, y, direction, type } = path[at], dir = direction / 4, [dx, dy] = steps[dir];
    if (type || path[at - 1].direction !== direction || path[at + 1].direction !== direction) continue;
    for (const turn of [3, 1]) {
      const [sx, sy] = steps[(dir + turn) % 4], side = { x: x + sx, y: y + sy };
      const point = { x: side.x + end * dx, y: side.y + end * dy, dir: end < 0 ? (dir + 2) % 4 : dir, strip: [], at, side,
        idle: { x: side.x - end * dx, y: side.y - end * dy } };
      if (grid.free(side) && grid.free(point) && grid.idle(point.idle)) points.push(point);
    }
  }
  return points;
}
/** Goals for findPath where another belt can join this path, entered like a port facing against the flow. */
export const mergePoints = (path, grid, first = 0) => splitterPoints(path, grid, -1, first, Infinity);
/** Starts for findPath where a branch can leave this path. */
export const splitPoints = (path, grid, last = Infinity) => splitterPoints(path, grid, 1, 0, last);

// Stable binary min-heap. Prefer progress towards the goal on equal scores.
function before(a, b) {
  return a.f < b.f || (a.f === b.f && (a.g > b.g || (a.g === b.g && a.order < b.order)));
}

function passed(p, { x, y }) {
  for (let q = p; q; q = q.prev) if (q.x === x && q.y === y) return true;
  return false;
}

function push(heap, node) {
  let i = heap.length;
  while (i && before(node, heap[(i - 1) >> 1])) {
    heap[i] = heap[(i - 1) >> 1];
    i = (i - 1) >> 1;
  }
  heap[i] = node;
}

function pop(heap) {
  const first = heap[0], last = heap.pop();
  if (heap.length) {
    let i = 0;
    while (2 * i + 1 < heap.length) {
      let child = 2 * i + 1;
      if (heap[child + 1] && before(heap[child + 1], heap[child])) child++;
      if (!before(heap[child], last)) break;
      heap[i] = heap[child];
      i = child;
    }
    heap[i] = last;
  }
  return first;
}

// A pair must save more than this, so a tunnel is used only where the surface costs over four more tiles.
const PAIR = 40;

// Each endpoint supplies its outward direction and a straight access strip,
// ordered from the module to (but excluding) the first exterior tile.
// Moves are one surface tile, or an underground pair when `tier` is given.
// An entrance is fed from behind and an exit runs straight on.
// `start` and `end` are one port each, or a list of split or merge points of which any will do. The
// result names the ones used.
export function findPath(start, end, grid, budget, tier) {
  const starts = [start].flat().filter((s) => grid.free(s)), ends = [end].flat().filter((e) => grid.free(e)), goals = new Map();
  if (!starts.length || !ends.length)
    return { reason: "Port approach blocked · crossing or alternate port needed" };
  for (const e of ends) goals.set(key(e), [...goals.get(key(e)) ?? [], e]);
  const heap = [], best = new Map();
  let order = 0;
  // An exit keeps its entrance as `prev`.
  function visit(x, y, dir, g, prev, exit = false, start = prev.start) {
    const id = x + "," + y + "," + dir + (exit ? "e" : "");
    if (best.has(id) && best.get(id) <= g) return false;
    const p = { x, y, dir, g, prev, start, id, exit, order: order++ };
    if (!grid.free(p)) return false;
    const own = exit && span(prev, p);
    for (let q = prev; q; q = q.prev) {
      if (q.x === x && q.y === y) return false;      // never through its own belts
      if (own && q.exit && touches(own, span(q.prev, q))) return false;
    }
    if (exit && !grid.pairFree(prev, p, tier)) return false;
    best.set(id, g);
    // Weighted A* (1.2) trades optimality for progress within the search cap.
    let near = Infinity;
    for (const e of ends) near = Math.min(near, distance(p, e));
    p.f = g + 12 * near;
    push(heap, p);
    return true;
  }
  for (const s of starts) visit(s.x, s.y, s.dir, 0, null, false, s);
  let limit = budget.each ?? Infinity;
  while (heap.length) {
    if (!limit-- || budget.left <= 0) return { limited: true, reason: "Search limit reached · a path may still exist" };
    budget.left--;
    const p = pop(heap);
    if (best.get(p.id) !== p.g) continue;
    const here = goals.get(key(p));
    // Running through the goal from its module can never end there. An exit cannot turn into it.
    // A belt may not pass through its own splitters or the tiles at their idle ends.
    const goal = here?.find((e) => p.dir !== e.dir && !(p.exit && p.dir !== (e.dir + 2) % 4) &&
      ![e.side, e.idle, p.start.side, p.start.idle].some((t) => t && (passed(p, t) || p.start.strip.some((s) => !distance(s, t)))) &&
      !(p.start.side && e.side && [e.side, e.idle].some((t) => [p.start.side, p.start.idle].some((s) => !distance(s, t)))));
    if (here && !goal && ends.length === 1) continue;
    if (goal) {
      const middle = [];
      for (let q = p, input = false; q; q = q.prev) {
        middle.push({ x: q.x, y: q.y, dir: q.dir, type: q.exit ? "output" : input ? "input" : undefined });
        input = q.exit;
      }
      const tiles = [...p.start.strip, ...middle.reverse(), ...goal.strip.slice().reverse()];
      const path = tiles.map(({ x, y, dir: along, type }, i) => {
        if (type) return { x, y, direction: along * 4, type };
        const next = tiles[i + 1];
        const dir = next ? steps.findIndex(([dx, dy]) => x + dx === next.x && y + dy === next.y)
          : (goal.dir + 2) % 4;
        return { x, y, direction: dir * 4 };
      });
      return { path, goal, start: p.start };
    }
    for (const turn of p.exit ? [0] : [0, 1, 3]) {
      const dir = (p.dir + turn) % 4, [dx, dy] = steps[dir];
      visit(p.x + dx, p.y + dy, dir, p.g + (turn ? 14 : 10), p);
    }
    // Tunnel only where the surface ahead is taken. Entering earlier never reaches further.
    const [dx, dy] = steps[p.dir], ahead = (n) => ({ x: p.x + n * dx, y: p.y + n * dy });
    if (!tier || p.exit || (grid.free(ahead(1)) && !passed(p, ahead(1)))) continue;
    for (let n = 1; n <= tier.reach && grid.under(ahead(n)); n++) {
      const { x, y } = ahead(n + 1);
      // Surface at the first exit that can run on. Longer spans reach nothing more.
      if (visit(x, y, p.dir, p.g + 10 * (n + 1) + PAIR, p, true) && grid.free(ahead(n + 2))) break;
    }
  }
  return { reason: "No path · blocked on the surface and underground" };
}

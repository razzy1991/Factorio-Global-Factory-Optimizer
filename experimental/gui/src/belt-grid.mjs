import { SparseRaster } from "./raster.mjs";

// Tile coordinates are top-left. Directions use clockwise quarter turns from north.
export const steps = [[0, -1], [1, 0], [0, 1], [-1, 0]];
export const key = ({ x, y }) => x + "," + y;
export const distance = (a, b) => Math.abs(a.x - b.x) + Math.abs(a.y - b.y);

export function occupancy(map, sites, options = {}) {
  // Mirror preview_map.masks, including protection beyond structure hitboxes.
  const mask = new SparseRaster(), taken = new Set();
  function paint(r, value, pad = 0) {
    mask.fill(r.x - pad, r.y - pad, r.width + 2 * pad, r.height + 2 * pad, value);
  }
  for (const r of map.terrain) if (r.kind === "generated") paint(r, 1);
  for (const r of map.terrain) {
    if (r.kind === "water" || (r.kind === "cliff" && !options.allow_cliff_removal)) paint(r, 0);
  }
  for (const r of map.resources) mask.fill(r.x, r.y, 1, 1, 0);
  for (const r of map.structures) {
    const rail = r.kind === "rails" || (r.kind === "entity_ghosts" && r.name.includes("rail"));
    paint(r, 0, rail ? 6 : r.kind === "enemy_spawners" ? 8 : r.kind === "reserved" ? 0 : 1);
  }
  for (const r of options.reserved ?? []) paint(r, 0);
  const inside = (p, r) => p.x >= r.x && p.y >= r.y && p.x < r.x + r.width && p.y < r.y + r.height;
  return {
    free(p, owner) {
      return mask.get(p.x, p.y) === 1 && !taken.has(key(p)) &&
        !sites.some((r) => r !== owner && inside(p, r));
    },
    accept(path) { for (const tile of path) taken.add(key(tile)); },
    reset() { taken.clear(); },
  };
}

// Stable binary min-heap. Prefer progress towards the goal on equal scores.
function before(a, b) {
  return a.f < b.f || (a.f === b.f && (a.g > b.g || (a.g === b.g && a.order < b.order)));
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

// Each endpoint supplies its outward direction and a straight access strip,
// ordered from the module to (but excluding) the first exterior tile.
export function findPath(start, end, grid, budget) {
  if (!grid.free(start) || !grid.free(end))
    return { reason: "Port approach blocked · crossing or alternate port needed" };
  const heap = [], best = new Map();
  let order = 0;
  function visit(x, y, dir, g, prev) {
    const id = x + "," + y + "," + dir;
    if (best.has(id) && best.get(id) <= g) return;
    const p = { x, y, dir, g, prev, id, order: order++ };
    if (!grid.free(p)) return;
    for (let q = prev; q; q = q.prev) if (q.x === x && q.y === y) return;      // never cross itself
    best.set(id, g);
    // Weighted A* (1.2) trades optimality for progress within the search cap.
    p.f = g + 12 * distance(p, end);
    push(heap, p);
  }
  visit(start.x, start.y, start.dir, 0, null);
  let limit = budget.each ?? Infinity;
  while (heap.length) {
    if (!limit-- || budget.left <= 0) return { limited: true, reason: "Search limit reached · a path may still exist" };
    budget.left--;
    const p = pop(heap);
    if (best.get(p.id) !== p.g) continue;
    if (!distance(p, end)) {
      if (p.dir === end.dir) continue;      // running through the goal from its module can never end there
      const middle = [];
      for (let q = p; q; q = q.prev) middle.push({ x: q.x, y: q.y });
      const tiles = [...start.strip, ...middle.reverse(), ...end.strip.slice().reverse()];
      const path = tiles.map(({ x, y }, i) => {
        const next = tiles[i + 1];
        const dir = next ? steps.findIndex(([dx, dy]) => x + dx === next.x && y + dy === next.y)
          : (end.dir + 2) % 4;
        return { x, y, direction: dir * 4 };
      });
      return { path };
    }
    for (const turn of [0, 1, 3]) {
      const dir = (p.dir + turn) % 4, [dx, dy] = steps[dir];
      visit(p.x + dx, p.y + dy, dir, p.g + (turn ? 14 : 10), p);
    }
  }
  return { reason: "No surface path · blocked or crossing required" };
}

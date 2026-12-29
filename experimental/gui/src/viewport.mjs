// Pan and zoom. A view is {x, y, scale}: the world tile at the canvas's top-left and pixels per tile.
export const MIN_SCALE = 0.02;
export const MAX_SCALE = 64;
const GRID_STEPS = [1, 8, 32, 128, 512, 2048, 8192];

export const worldToScreen = (view, x, y) => ({ x: (x - view.x) * view.scale, y: (y - view.y) * view.scale });
export const screenToWorld = (view, x, y) => ({ x: view.x + x / view.scale, y: view.y + y / view.scale });
export const panBy = (view, dx, dy) => ({ ...view, x: view.x - dx / view.scale, y: view.y - dy / view.scale });

const clamp = (scale) => Math.min(MAX_SCALE, Math.max(MIN_SCALE, scale));

export function zoomAt(view, sx, sy, factor) {
  const scale = clamp(view.scale * factor);
  if (scale === view.scale) return view;
  const at = screenToWorld(view, sx, sy);
  return { x: at.x - sx / scale, y: at.y - sy / scale, scale };
}

export function fitBounds(bounds, width, height, pad = 24) {
  const w = bounds.max_x - bounds.min_x, h = bounds.max_y - bounds.min_y;
  const scale = clamp(Math.min((width - 2 * pad) / w, (height - 2 * pad) / h));
  return { x: bounds.min_x + w / 2 - width / 2 / scale, y: bounds.min_y + h / 2 - height / 2 / scale, scale };
}

export function visibleBounds(view, width, height) {
  const end = screenToWorld(view, width, height);
  return { min_x: view.x, min_y: view.y, max_x: end.x, max_y: end.y };
}

export const gridStep = (scale) => GRID_STEPS.find((step) => step * scale >= 48) ?? GRID_STEPS.at(-1);

/** The extent of scanned land, or the full bounds if nothing was scanned. */
export function knownBounds({ bounds, terrain }) {
  const land = terrain.filter((t) => t.kind === "generated");
  return land.reduce((b, t) => ({
    min_x: Math.min(b.min_x, t.x), min_y: Math.min(b.min_y, t.y),
    max_x: Math.max(b.max_x, t.x + t.width), max_y: Math.max(b.max_y, t.y + t.height),
  }), land.length ? { min_x: Infinity, min_y: Infinity, max_x: -Infinity, max_y: -Infinity } : bounds);
}

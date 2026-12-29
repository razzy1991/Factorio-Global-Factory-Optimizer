// One pixel per tile, stored in sparse chunks. Drawing cost depends on the screen, not on entity count.
export const CHUNK = 512;

export const PALETTE = {
  terrain: { generated: "#2b2f27", water: "#1d4a66", cliff: "#7a6748", tree: "#2f4a2b", rock: "#5d5a50" },
  resources: {
    "iron-ore": "#6f9bb8", "copper-ore": "#cf7440", coal: "#0e0e10", stone: "#b8a67c", "uranium-ore": "#7bd23c",
    "crude-oil": "#b04fc0", other: "#e4d53a",
  },
  structures: {
    structures: "#9aa0a6", rails: "#c3b9a4", rail_signals: "#d9c04a", rail_supports: "#a79c86", rolling_stock: "#8c7fb0",
    train_stops: "#d85b4a", entity_ghosts: "#5f7f9c", enemy_spawners: "#8e2f3c", reserved: "#d9c04a",
  },
};

/** "#rrggbb" to the little-endian RGBA integer that ImageData uses. */
const pack = (hex) => {
  const n = parseInt(hex.slice(1), 16);
  return (0xff000000 | (n & 255) << 16 | (n >> 8 & 255) << 8 | n >> 16) >>> 0;
};
export const COLORS = Object.fromEntries(Object.entries(PALETTE).map(([group, set]) =>
  [group, Object.fromEntries(Object.entries(set).map(([k, hex]) => [k, pack(hex)]))]));

export class SparseRaster {
  chunks = new Map();

  fill(x, y, width, height, color) {
    for (let cy = Math.floor(y / CHUNK); cy * CHUNK < y + height; cy++) {
      for (let cx = Math.floor(x / CHUNK); cx * CHUNK < x + width; cx++) {
        const key = `${cx},${cy}`, left = cx * CHUNK, top = cy * CHUNK;
        let chunk = this.chunks.get(key);
        if (!chunk) this.chunks.set(key, chunk = { x: left, y: top, pixels: new Uint32Array(CHUNK * CHUNK) });
        const from = Math.max(x, left) - left, to = Math.min(x + width, left + CHUNK) - left;
        for (let row = Math.max(y, top) - top; row < Math.min(y + height, top + CHUNK) - top; row++) {
          chunk.pixels.fill(color, row * CHUNK + from, row * CHUNK + to);
        }
      }
    }
  }

  get(x, y) {
    const cx = Math.floor(x / CHUNK), cy = Math.floor(y / CHUNK);
    return this.chunks.get(`${cx},${cy}`)?.pixels[(y - cy * CHUNK) * CHUNK + x - cx * CHUNK] ?? 0;
  }
}

const ORDER = ["generated", "tree", "rock", "cliff", "water"];

export function buildRasters(map) {
  const terrain = new SparseRaster(), resources = new SparseRaster(), structures = new SparseRaster();
  for (const kind of ORDER) {
    for (const t of map.terrain) if (t.kind === kind) terrain.fill(t.x, t.y, t.width, t.height, COLORS.terrain[kind]);
  }
  for (const r of map.resources) resources.fill(r.x, r.y, 1, 1, COLORS.resources[r.name] ?? COLORS.resources.other);
  // Reserved zones can cover whole factories, so the renderer draws them as outlines instead.
  for (const s of map.structures) if (s.kind !== "reserved") structures.fill(s.x, s.y, s.width, s.height, COLORS.structures[s.kind]);
  return { terrain, resources, structures };
}

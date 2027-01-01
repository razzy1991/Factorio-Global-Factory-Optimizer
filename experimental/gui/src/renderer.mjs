// Draws everything on one canvas. Terrain, resources and structures are prepared once as images.
import { drawManual, drawPorts, drawRoutes } from "./belt-view.mjs";
import { tierEntity } from "./belts.mjs";
import { PIN_HEIGHT, pinTip } from "./destinations.mjs";
import { drawEntities } from "./entities.mjs";
import { drawLibrary } from "./library-preview.mjs";
import { CHUNK, PALETTE } from "./raster.mjs";
import { gridStep, visibleBounds, worldToScreen } from "./viewport.mjs";

const PIN = "#ee7fd5", PROPOSED = "#55c7e0", SELECTED = "#f0932b", BLUEPRINT = "#c3a6ff", MANUAL = "#ffffff", DETAIL_SCALE = 6;
const FONT = '12px "Segoe UI", system-ui, sans-serif';

const HALVINGS = 4;

/** Each chunk at full, half, quarter... size. Halving once here is far cheaper than smoothing every frame. */
function toImages(raster) {
  return [...raster.chunks.values()].map(({ x, y, pixels }) => {
    const sizes = [];
    for (let i = 0; i <= HALVINGS; i++) {
      const image = document.createElement("canvas"), c = image.getContext("2d");
      image.width = image.height = CHUNK >> i;
      if (i) c.drawImage(sizes[i - 1], 0, 0, image.width, image.height);
      else c.putImageData(new ImageData(new Uint8ClampedArray(pixels.buffer), CHUNK, CHUNK), 0, 0);
      sizes.push(image);
    }
    return { x, y, sizes };
  });
}

function hatch(ctx, color) {
  const tile = document.createElement("canvas"), c = tile.getContext("2d");
  tile.width = tile.height = 8;
  c.strokeStyle = color;
  c.globalAlpha = 0.45;
  c.beginPath();
  for (const d of [-8, 0, 8]) { c.moveTo(d - 1, 9); c.lineTo(d + 9, -1); }
  c.stroke();
  return ctx.createPattern(tile, "repeat");
}

export function createRenderer(canvas) {
  const ctx = canvas.getContext("2d");
  const hatches = { [PROPOSED]: hatch(ctx, PROPOSED), [SELECTED]: hatch(ctx, SELECTED), [BLUEPRINT]: hatch(ctx, BLUEPRINT) };
  let images = null, map = null, ratio = 1;

  const overlaps = (r, v) => r.x < v.max_x && r.y < v.max_y && r.x + r.width > v.min_x && r.y + r.height > v.min_y;
  const place = (view, r) => {
    const { x, y } = worldToScreen(view, r.x, r.y);
    return [x, y, r.width * view.scale, r.height * view.scale];
  };

  function drawImages(list, view, visible) {
    ctx.imageSmoothingEnabled = view.scale < 1;
    const size = Math.min(HALVINGS, Math.max(0, Math.floor(-Math.log2(view.scale * ratio))));
    // Whole device pixels keep neighbouring chunks from showing a seam.
    const snap = (v) => Math.round(v * ratio) / ratio;
    for (const { x, y, sizes } of list) {
      if (!overlaps({ x, y, width: CHUNK, height: CHUNK }, visible)) continue;
      const a = worldToScreen(view, x, y), b = worldToScreen(view, x + CHUNK, y + CHUNK);
      ctx.drawImage(sizes[size], snap(a.x), snap(a.y), snap(b.x) - snap(a.x), snap(b.y) - snap(a.y));
    }
  }

  function drawStructureDetail(view, visible) {
    ctx.lineWidth = 1;
    if (view.scale >= DETAIL_SCALE) {
      ctx.strokeStyle = "rgb(0 0 0 / .65)";
      ctx.beginPath();
      for (const s of map.structures) if (s.kind !== "reserved" && overlaps(s, visible)) ctx.rect(...place(view, s));
      ctx.stroke();
    }
    ctx.strokeStyle = PALETTE.structures.reserved;
    ctx.setLineDash([2, 3]);
    for (const s of map.structures) if (s.kind === "reserved" && overlaps(s, visible)) ctx.strokeRect(...place(view, s));
    ctx.setLineDash([]);
  }

  function drawGrid(view, width, height, visible) {
    const step = gridStep(view.scale);
    ctx.lineWidth = 1;
    ctx.font = '11px "Segoe UI", system-ui, sans-serif';
    const line = (axis, value) => {
      const at = Math.round((value - view[axis]) * view.scale) + 0.5;
      ctx.strokeStyle = value === 0 ? "rgb(255 255 255 / .42)" : "rgb(255 255 255 / .11)";
      ctx.beginPath();
      if (axis === "x") { ctx.moveTo(at, 0); ctx.lineTo(at, height); } else { ctx.moveTo(0, at); ctx.lineTo(width, at); }
      ctx.stroke();
      if (axis === "x") tag(String(value), at + 3, 3, "#c9c8c2"); else if (at > 20) tag(String(value), 3, at + 3, "#c9c8c2");
    };
    for (let x = Math.ceil(visible.min_x / step) * step; x < visible.max_x; x += step) line("x", x);
    for (let y = Math.ceil(visible.min_y / step) * step; y < visible.max_y; y += step) line("y", y);
  }

  function tag(text, x, y, color) {
    ctx.textBaseline = "top";
    ctx.fillStyle = "rgb(12 13 14 / .78)";
    ctx.fillRect(x - 2, y - 1, ctx.measureText(text).width + 4, 15);
    ctx.fillStyle = color;
    ctx.fillText(text, x, y);
  }

  function drawDistricts(view, visible, placements, selected, entityView, beltTier, explicit) {
    // At overview scales a frame can contain 200 copies of the exact same pinned
    // plate bank. Paint it once per orientation at this zoom and device resolution.
    const banks = new Map();
    for (const p of placements) {
      if (!overlaps(p, visible)) continue;
      const color = p.id === selected ? SELECTED : PROPOSED, box = place(view, p);
      ctx.globalAlpha = 0.2;
      ctx.fillStyle = color;
      ctx.fillRect(...box);
      ctx.globalAlpha = 1;
      const detailed = entityView && p.layout && view.scale >= 1;
      ctx.fillStyle = detailed ? "#142530ce" : hatches[color];
      ctx.fillRect(...box);
      if (detailed && p.layout.status === "validated" && p.catalog?.index === 0 && view.scale < 5) {
        if (!banks.has(p.orientation)) {
          const image = document.createElement("canvas");
          image.width = Math.ceil(box[2] * ratio);
          image.height = Math.ceil(box[3] * ratio);
          const c = image.getContext("2d");
          c.scale(image.width / box[2], image.height / box[3]);
          drawEntities(c, p, [0, 0, box[2]], view.scale);
          banks.set(p.orientation, image);
        }
        ctx.drawImage(banks.get(p.orientation), ...box);
      } else if (detailed) drawEntities(ctx, p, box, view.scale, (e) => tierEntity(p, e, beltTier));
      ctx.strokeStyle = color;
      ctx.lineWidth = p.id === selected ? 3 : 2;
      ctx.setLineDash(explicit.has(p.id) ? [] : [8, 5]);
      ctx.strokeRect(...box);
      ctx.setLineDash([]);
    }
  }

  function drawPlaced(view, p) {
    if (p.layout && view.scale >= 1) {
      drawLibrary(ctx, p.layout, { x: view.x - p.x, y: view.y - p.y, scale: view.scale }, canvas.clientWidth, canvas.clientHeight);
    }
  }

  /** Solid outline for a known footprint. Hatched and dashed when it is an estimate or cannot be drawn. */
  function drawBlueprints(view, visible, blueprints, selected, entityView) {
    for (const p of blueprints) {
      if (!overlaps(p, visible)) continue;
      const color = p.id === selected ? SELECTED : BLUEPRINT, box = place(view, p), uncertain = p.estimated || p.lost;
      ctx.fillStyle = entityView && p.layout && view.scale >= 1 ? "#241f33e0" : color + "38";
      ctx.fillRect(...box);
      if (entityView) drawPlaced(view, p);
      if (uncertain) {
        ctx.fillStyle = hatches[color];
        ctx.fillRect(...box);
        ctx.setLineDash([6, 4]);
      }
      ctx.strokeStyle = color;
      ctx.lineWidth = p.id === selected ? 3 : 2;
      ctx.strokeRect(...box);
      ctx.setLineDash([]);
    }
  }

  const blueprintLines = (p) => [p.name.length > 40 ? p.name.slice(0, 39) + "…" : p.name,
    `${p.lost ? "No drawing · " : ""}${p.estimated ? "Estimated " : ""}${p.width} × ${p.height} · ${p.orientation}° · ${p.tag ?? "Space only"}`];

  function drawLabels(view, visible, placements, selected, locked, explicit) {
    ctx.font = FONT;
    ctx.textBaseline = "top";
    const used = [];
    for (const p of [...placements].sort((a, b) => (b.id === selected) - (a.id === selected))) {
      if (!overlaps(p, visible)) continue;
      const [x, y] = place(view, p), lines = p.blueprint ? blueprintLines(p) : [p.id + (explicit.has(p.id) ? " · EXPLICIT" : "") + (locked.includes(p.id) ? " · LOCKED" : ""),
        `${p.layout?.status ?? (p.catalog ? "Catalog" : "est.")} ${p.width} × ${p.height} · ${p.orientation ?? 0}°`];
      const box = { x: x + 4, y: y + 4, width: Math.max(...lines.map((t) => ctx.measureText(t).width)) + 10, height: 34 };
      // A small footprint would vanish under its own label, so the label goes above it.
      if (p.width * view.scale < box.width + 8 || p.height * view.scale < box.height * 2 || ((p.layout || p.blueprint) && view.scale < 10)) Object.assign(box, { x: x - 1, y: y - box.height - 4 });
      if (used.some((u) => overlaps(box, { min_x: u.x, min_y: u.y, max_x: u.x + u.width, max_y: u.y + u.height }))) continue;
      used.push(box);
      ctx.fillStyle = "rgb(12 13 14 / .86)";
      ctx.fillRect(box.x, box.y, box.width, box.height);
      ctx.fillStyle = p.id === selected ? SELECTED : p.blueprint ? BLUEPRINT : PROPOSED;
      ctx.fillText(lines[0], box.x + 5, box.y + 3);
      ctx.fillStyle = "#c9c8c2";
      ctx.fillText(lines[1], box.x + 5, box.y + 18);
    }
  }

  function drawSources(view, site, choosing) {
    const source = site.assigned_patch;
    if (source && site.status === "placed") {
      const a = worldToScreen(view, site.x + site.width / 2, site.y + site.height / 2);
      const b = worldToScreen(view, source.x, source.y);
      ctx.beginPath();
      ctx.setLineDash([4, 6]);
      ctx.strokeStyle = SELECTED;
      ctx.lineWidth = 2;
      ctx.moveTo(a.x, a.y);
      ctx.lineTo(b.x, b.y);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    const circle = (patch, current) => {
      const { x, y } = worldToScreen(view, patch.x, patch.y);
      ctx.beginPath();
      ctx.arc(x, y, current ? 13 : 10, 0, Math.PI * 2);
      ctx.lineWidth = 5;
      ctx.strokeStyle = "#17181a";
      ctx.stroke();
      ctx.lineWidth = 3;
      ctx.strokeStyle = current ? SELECTED : "#fff";
      ctx.stroke();
      if (current) {
        ctx.fillStyle = SELECTED;
        ctx.fillRect(x - 3, y - 3, 6, 6);
      }
    };
    if (choosing === "ore") for (const patch of site.patches) circle(patch, false);
    if (source) circle(source, true);
  }

  /** Dashed lines from each producing district to its pin. Estimated trips, not belts. */
  function drawLegs(view, legs) {
    ctx.strokeStyle = PIN;
    ctx.lineWidth = 1.5;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    for (const { site, mark } of legs) {
      const from = worldToScreen(view, site.x + site.width / 2, site.y + site.height / 2), to = pinTip(view, mark);
      ctx.moveTo(from.x, from.y);
      ctx.lineTo(to.x, to.y);
    }
    ctx.stroke();
    ctx.setLineDash([]);
  }

  function drawPins(view, pins) {
    ctx.font = FONT;
    const seen = [];
    for (const { mark, label, ghost } of pins) {
      const { x, y } = pinTip(view, mark);
      // Products delivered to one place share a pin, so their names stack.
      const row = seen.filter((p) => Math.hypot(p.x - x, p.y - y) < 12).length;
      seen.push({ x, y });
      ctx.globalAlpha = ghost ? 0.65 : 1;
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.arc(x, y - PIN_HEIGHT, 8, Math.PI * 0.85, Math.PI * 0.15);
      ctx.closePath();
      ctx.fillStyle = PIN;
      ctx.fill();
      ctx.strokeStyle = "#17181a";
      ctx.lineWidth = 1.5;
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(x, y - PIN_HEIGHT, 3, 0, Math.PI * 2);
      ctx.fillStyle = "#17181a";
      ctx.fill();
      tag(label, x + 14, y - PIN_HEIGHT - 7 + row * 16, PIN);
      ctx.globalAlpha = 1;
    }
  }

  return {
    setMap(next, rasters) {
      map = next;
      images = rasters && Object.fromEntries(Object.entries(rasters).map(([name, raster]) => [name, toImages(raster)]));
    },
    resize() {
      ratio = window.devicePixelRatio || 1;
      canvas.width = Math.round(canvas.clientWidth * ratio);
      canvas.height = Math.round(canvas.clientHeight * ratio);
    },
    draw({ view, layers, placements, blueprints = [], plan, selected, pins = [], legs = [], decisions, ghost, choosing, entityView = true, belts = [], manual = [], draft, ports = [], beltTier }) {
      const width = canvas.clientWidth, height = canvas.clientHeight, visible = visibleBounds(view, width, height);
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.clearRect(0, 0, width, height);
      if (!map) return;
      if (layers.has("terrain")) drawImages(images.terrain, view, visible);
      if (layers.has("resources")) drawImages(images.resources, view, visible);
      if (layers.has("structures")) {
        drawImages(images.structures, view, visible);
        drawStructureDetail(view, visible);
      }
      const placed = placements.filter((p) => p.status === "placed");
      const explicit = new Set(plan?.instances?.filter((i) => i.explicit).map((i) => i.id));
      if (layers.has("districts")) drawDistricts(view, visible, placed, selected, entityView, beltTier, explicit);
      if (layers.has("districts")) drawLegs(view, legs);
      drawBlueprints(view, visible, blueprints, selected, entityView);
      const toScreen = (x, y) => worldToScreen(view, x, y);
      drawRoutes(ctx, belts, toScreen, view.scale);
      for (const { id, entities } of manual) drawManual(ctx, entities, toScreen, view.scale, id === selected ? SELECTED : MANUAL);
      if (layers.has("grid")) drawGrid(view, width, height, visible);
      if (layers.has("labels")) drawLabels(view, visible, [...placed, ...blueprints], selected, decisions.locked, explicit);
      const site = placements.find((p) => p.id === selected);
      if (site && (choosing || layers.has("districts"))) drawSources(view, site, choosing);
      drawPins(view, pins);
      drawPorts(ctx, ports, toScreen, view.scale);
      if (draft) {
        ctx.globalAlpha = .85;
        drawManual(ctx, draft.entities, toScreen, view.scale, draft.why ? "#ff453a" : "#7dffb0");
        ctx.globalAlpha = 1;
      }
      if (ghost) {
        const box = place(view, ghost);
        ctx.fillStyle = ghost.pending ? "#ffffff30" : "#ff453a55";
        ctx.strokeStyle = ghost.pending ? "#fff" : "#ff655c";
        ctx.lineWidth = 3;
        ctx.fillRect(...box);
        if (entityView && ghost.blueprint) drawPlaced(view, ghost);
        else if (entityView) drawEntities(ctx, ghost, box, view.scale, (e) => tierEntity(ghost, e, beltTier));
        // Tint again above a dense blueprint, so a refused site still reads as red.
        if (ghost.blueprint && !ghost.pending) ctx.fillStyle = "#ff453a70", ctx.fillRect(...box);
        ctx.setLineDash(ghost.estimated || ghost.lost ? [6, 4] : []);
        ctx.strokeRect(...box);
        ctx.setLineDash([]);
      }
    },
  };
}

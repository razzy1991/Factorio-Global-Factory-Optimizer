// Drawing and wording for route proposals. No routing decisions here.
import { beltColor } from "./entities.mjs";

const ENTRANCE = "#f4efe2", EXIT = "#b9aef5", SPLITTER = "#ff9ff3", ARROW = "#1c1622";
const fmt = (n) => Number(n.toFixed(3)).toLocaleString("en-US");
const plural = (n, word) => `${n.toLocaleString("en-US")} ${word}${n === 1 ? "" : "s"}`;

/**
 * The proposed entities with their real sizes, in tier colors. Tunnel ends are lighter and a dashed
 * line covers each tunnel. A splitter is a framed block two tiles wide.
 */
export function drawRoutes(ctx, entities, toScreen, scale) {
  const size = Math.max(2, scale);
  for (const { name, x, y, direction, type, to } of entities) {
    const at = toScreen(x, y), splitter = name.endsWith("splitter"), w = splitter ? 2 * size : size;
    ctx.save();
    ctx.translate(at.x, at.y);
    ctx.rotate(direction * Math.PI / 8);
    ctx.fillStyle = splitter ? SPLITTER : type === "input" ? ENTRANCE : type === "output" ? EXIT : beltColor(name);
    ctx.fillRect(-w / 2, -size / 2, w, size);
    if (size >= 5) {
      if (splitter || type) {
        // The tier shows as a band. On a tunnel end it marks the side that goes underground.
        ctx.fillStyle = beltColor(name);
        ctx.fillRect(-.44 * w, (type === "input" ? -.46 : type === "output" ? .2 : -.18) * size, .88 * w, (splitter ? .36 : .26) * size);
      }
      ctx.fillStyle = ARROW;
      for (const side of splitter ? [-.5, .5] : [0]) {
        ctx.beginPath();
        ctx.moveTo(side * size, -.36 * size);
        ctx.lineTo((side + .3) * size, .22 * size);
        ctx.lineTo((side - .3) * size, .22 * size);
        ctx.fill();
      }
    }
    ctx.restore();
    if (type === "input") {
      const exit = toScreen(to.x, to.y);
      ctx.strokeStyle = ENTRANCE;
      ctx.lineWidth = Math.max(1, scale / 6);
      ctx.setLineDash([Math.max(2, scale / 3), Math.max(2, scale / 4)]);
      ctx.beginPath();
      ctx.moveTo(at.x, at.y);
      ctx.lineTo(exit.x, exit.y);
      ctx.stroke();
      ctx.setLineDash([]);
    }
  }
}

/** Hand-drawn belts: the same belts inside a bright edge that proposed routes never have. */
export function drawManual(ctx, entities, toScreen, scale, edge) {
  const size = Math.max(2, scale) + 2 * Math.max(1, .16 * scale);
  ctx.fillStyle = edge;
  for (const { x, y } of entities) {
    const at = toScreen(x, y);
    ctx.fillRect(at.x - size / 2, at.y - size / 2, size, size);
  }
  drawRoutes(ctx, entities, toScreen, scale);
}

/** Ports a belt may connect to. The marked tile is the one it has to cover. */
export function drawPorts(ctx, ports, toScreen, scale) {
  if (scale < 2) return;
  ctx.font = '11px "Segoe UI", system-ui, sans-serif';
  ctx.textBaseline = "middle";
  for (const { kind, items, contact, lane, dir } of ports) {
    const color = kind === "in" ? "#65d8ff" : "#ffca54", at = toScreen(contact.x + .5, contact.y + .5);
    ctx.fillStyle = color + "40";
    for (const t of lane) {
      const p = toScreen(t.x, t.y);
      ctx.fillRect(p.x, p.y, scale, scale);
    }
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.strokeRect(at.x - scale / 2, at.y - scale / 2, scale, scale);
    if (scale < 9) continue;
    const text = `${kind === "in" ? "In" : "Out"} · ${items.join(", ")}`, w = ctx.measureText(text).width + 6;
    const x = at.x + (dir === 3 ? -scale * (lane.length || 1) - w : dir === 1 ? scale * (lane.length || 1) : scale * .7), y = at.y - scale * 1.1;
    ctx.fillStyle = "rgb(12 13 14 / .86)";
    ctx.fillRect(x, y - 8, w, 16);
    ctx.fillStyle = color;
    ctx.fillText(text, x + 3, y);
  }
}

const CAUSES = { belt: "belt capacity", "fixed-belt": "unchanged basic belts", module: "module capacity",
  supply: "allocated supply", port: "port availability", geometry: "blocked ground", search: "search limit", manual: "manual belts" };
/** Unmet items/min by cause, largest first. */
export const unmetText = (unmet) => Object.entries(unmet).sort((a, b) => b[1] - a[1])
  .map(([kind, n]) => `${fmt(n)} ${CAUSES[kind] ?? kind}`).join(", ");

export function routeText(routes, manual) {
  if (!routes.length) return manual ? "Connected by your belts" : "No route";
  const list = (value) => routes.map((r) => value(r).toLocaleString("en-US")).join(" + ");
  const splitters = routes.reduce((n, r) => n + Boolean(r.from) + Boolean(r.join), 0);
  return `${list((r) => r.path.length)} belts · ${list((r) => r.length)} tiles · ` +
    plural(routes.reduce((n, r) => n + r.undergrounds, 0), "underground pair") +
    (splitters ? " · " + plural(splitters, "splitter") : "");
}

export function chainText({ kind, limit, modules }) {
  return `${plural(modules.length, "joined module")} ${kind === "in" ? "from the entry" : "towards the exit"} · ` +
    modules.map((m) => `${fmt(m.served)}/${fmt(m.demand)}`).join(", ") +
    ` · busiest belt ${fmt(Math.max(...modules.map((m) => m.load)))} of ${fmt(limit)}`;
}

export function searchText({ orders, visited, limited }) {
  return `${plural(orders, "link order")} tried · ${plural(visited, "search step")}` +
    (limited ? " · stopped by the search limit" : "");
}

// Drawing and wording for route proposals. No routing decisions here.
const SURFACE = "#70efb4", ENTRANCE = "#ffb454", EXIT = "#65d8ff", ARROW = "#12382f";
const fmt = (n) => Number(n.toFixed(3)).toLocaleString("en-US");
const plural = (n, word) => `${n.toLocaleString("en-US")} ${word}${n === 1 ? "" : "s"}`;

/** Surface tiles, tunnel ends in their own colors and a dashed line over each tunnel. */
export function drawRoutes(ctx, routes, toScreen, scale) {
  const size = Math.max(2, scale);
  for (const { path } of routes) for (const [i, tile] of path.entries()) {
    const { x, y } = toScreen(tile.x + .5, tile.y + .5);
    ctx.fillStyle = tile.type === "input" ? ENTRANCE : tile.type === "output" ? EXIT : SURFACE;
    ctx.fillRect(x - size / 2, y - size / 2, size, size);
    if (tile.type === "input") {
      const exit = toScreen(path[i + 1].x + .5, path[i + 1].y + .5);
      ctx.strokeStyle = ENTRANCE;
      ctx.lineWidth = Math.max(1, scale / 6);
      ctx.setLineDash([Math.max(2, scale / 3), Math.max(2, scale / 4)]);
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(exit.x, exit.y);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    if (size < 5) continue;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(tile.direction * Math.PI / 8);
    ctx.fillStyle = ARROW;
    // The mouth of a tunnel: a dark bar on the side that goes underground.
    if (tile.type) ctx.fillRect(-.5 * size, (tile.type === "input" ? -.5 : .28) * size, size, .22 * size);
    ctx.beginPath();
    ctx.moveTo(0, -.36 * size);
    ctx.lineTo(.3 * size, .22 * size);
    ctx.lineTo(-.3 * size, .22 * size);
    ctx.fill();
    ctx.restore();
  }
}

export function routeText(routes) {
  if (!routes.length) return "No route";
  const list = (value) => routes.map((r) => value(r).toLocaleString("en-US")).join(" + ");
  return `${list((r) => r.path.length)} belts · ${list((r) => r.length)} tiles · ` +
    plural(routes.reduce((n, r) => n + r.undergrounds, 0), "underground pair");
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

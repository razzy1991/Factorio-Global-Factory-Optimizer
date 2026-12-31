// Management reports changed links and sites. Merged routes are one physical proposal.
import { steps } from "./belt-grid.mjs";
import { routeEntities } from "./belts.mjs";

const linkKey = ({ item, from, to }) => JSON.stringify([item, from, to]);

function crosses(rect, a, b = a) {
  return Math.min(a.x, b.x) < rect.x + rect.width && Math.max(a.x, b.x) >= rect.x
    && Math.min(a.y, b.y) < rect.y + rect.height && Math.max(a.y, b.y) >= rect.y;
}

export function invalidateRoutes(proposal, before, after, tier) {
  const { changed, affected_links: affected } = after.management;
  const changedIds = new Set(changed), links = new Set(affected.map(linkKey));
  const footprints = [...before.placements, ...after.placements]
    .filter((p) => p.status === "placed" && changedIds.has(p.id));
  const invalid = new Set();
  for (const row of proposal.rows) {
    if (changedIds.has(row.from) || changedIds.has(row.to) || links.has(linkKey(row))) {
      for (const route of row.routes) invalid.add(route);
    }
  }
  for (const route of proposal.routes) {
    const hit = route.path.some((tile, i) => footprints.some((rect) =>
      crosses(rect, tile, tile.type === "input" ? route.path[i + 1] : tile)));
    const join = route.join;
    const trunk = join && proposal.routes[join.route];
    const splitter = trunk && trunk.path[join.at];
    const dir = splitter && steps[splitter.direction / 4];
    const ahead = dir && { x: join.side.x + dir[0], y: join.side.y + dir[1] };
    if (hit || (join && footprints.some((rect) => crosses(rect, join.side, ahead || join.side)))) invalid.add(route);
  }
  // A splitter and its shared downstream loads must be regenerated with all its feeds.
  let previous;
  do {
    previous = invalid.size;
    for (const route of proposal.routes) {
      if (!route.join) continue;
      const trunk = proposal.routes[route.join.route];
      if (invalid.has(trunk) || invalid.has(route)) {
        invalid.add(trunk);
        invalid.add(route);
      }
    }
  } while (invalid.size !== previous);
  const routes = proposal.routes.filter((r) => !invalid.has(r));
  const indices = new Map(routes.map((route, i) => [route, i]));
  const visible = routes.map((r) => r.join ? { ...r, join: { ...r.join, route: indices.get(proposal.routes[r.join.route]) } } : r);
  return { ...proposal, plan: after, entities: routeEntities(visible, tier), rows: proposal.rows.map((row) => ({ ...row, routes: row.routes.filter((r) => indices.has(r)).map((r) => visible[indices.get(r)]) })),
    routes: visible,
    invalidated: (proposal.invalidated ?? 0) + invalid.size };
}

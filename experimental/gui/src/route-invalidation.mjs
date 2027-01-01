// Management reports changed links and sites. Routes joined by splitters are one physical proposal.
import { steps } from "./belt-grid.mjs";
import { routeEntities } from "./belts.mjs";

const linkKey = ({ item, from, to }) => JSON.stringify([item, from, to]);

function crosses(rect, a, b = a) {
  return Math.min(a.x, b.x) < rect.x + rect.width && Math.max(a.x, b.x) >= rect.x
    && Math.min(a.y, b.y) < rect.y + rect.height && Math.max(a.y, b.y) >= rect.y;
}

/** Splitters that tie a route to others, with the direction of the idle end along the belt. */
const taps = ({ from, join }) => [from && { ...from, end: -1 }, join && { ...join, end: 1 }].filter(Boolean);

/** Management edits: also drops the links they changed, and carries the rest over to the new plan. */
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
  return { ...dropRoutes(proposal, footprints, tier, invalid), plan: after };
}

/** Drops the routes in `invalid` and any that cross these footprints, with every route joined to them. */
export function dropRoutes(proposal, footprints, tier, invalid = new Set()) {
  for (const route of proposal.routes) {
    const hit = route.path.some((tile, i) => footprints.some((rect) =>
      crosses(rect, tile, tile.type === "input" ? route.path[i + 1] : tile)));
    // A splitter also needs its second half and the tile at its idle end: ahead of a merge, behind a branch.
    const cut = taps(route).some(({ route: on, at, side, end }) => {
      const [dx, dy] = steps[proposal.routes[on].path[at].direction / 4];
      return footprints.some((rect) => crosses(rect, side, { x: side.x + end * dx, y: side.y + end * dy }));
    });
    if (hit || cut) invalid.add(route);
  }
  // A splitter and its shared downstream loads must be regenerated with all its belts.
  let previous;
  do {
    previous = invalid.size;
    for (const route of proposal.routes) {
      const group = [route, ...taps(route).map((t) => proposal.routes[t.route])];
      if (group.some((r) => invalid.has(r))) for (const r of group) invalid.add(r);
    }
  } while (invalid.size !== previous);
  const routes = proposal.routes.filter((r) => !invalid.has(r));
  const indices = new Map(routes.map((route, i) => [route, i]));
  const moved = (tap) => ({ ...tap, route: indices.get(proposal.routes[tap.route]) });
  const visible = routes.map((r) => r.join || r.from ? { ...r, ...r.from && { from: moved(r.from) }, ...r.join && { join: moved(r.join) } } : r);
  return { ...proposal, entities: routeEntities(visible, tier), rows: proposal.rows.map((row) => ({ ...row, routes: row.routes.filter((r) => indices.has(r)).map((r) => visible[indices.get(r)]) })),
    routes: visible,
    invalidated: (proposal.invalidated ?? 0) + invalid.size };
}

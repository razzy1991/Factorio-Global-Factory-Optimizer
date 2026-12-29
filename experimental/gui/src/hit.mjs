// What is under the pointer.
import { formatRate } from "./rational.mjs";
import { itemName } from "./request.mjs";

const inside = (r, x, y) => x >= r.x && y >= r.y && x < r.x + r.width && y < r.y + r.height;

export const districtAt = (placements, x, y) =>
  placements.find((p) => p.status === "placed" && inside(p, x, y))?.id ?? null;

export function tileInfo(map, x, y) {
  const tx = Math.floor(x), ty = Math.floor(y), found = [];
  for (const r of map.resources) {
    if (r.x === tx && r.y === ty) found.push(itemName(r.name) + (r.amount === null ? "" : ` ${formatRate(r.amount)}`));
  }
  const built = map.structures.filter((s) => inside(s, x, y));
  found.push(...built.filter((s) => s.kind !== "reserved").map((s) => itemName(s.name)));
  found.push(...built.filter((s) => s.kind === "reserved").map((s) => `${itemName(s.name)} (reserved)`));
  const land = map.terrain.filter((t) => inside(t, x, y)).map((t) => t.kind);
  found.push(...new Set(land.filter((k) => k !== "generated").map(itemName)));
  return found.length || land.length ? found : ["Unknown land"];
}

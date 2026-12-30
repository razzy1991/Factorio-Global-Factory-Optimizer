// Where the player wants each product delivered: marking, grabbing and describing the pins.
import { formatRate } from "./rational.mjs";
import { worldToScreen } from "./viewport.mjs";

export const PIN_HEIGHT = 17;     // screen pixels from the tip to the middle of the head
const REACH = 11;

/** The tile at a world position, or null where the export has no scanned land. */
export function markAt({ terrain }, at) {
  const x = Math.floor(at.x), y = Math.floor(at.y);
  return terrain.some((t) => t.kind === "generated" && x >= t.x && y >= t.y && x < t.x + t.width && y < t.y + t.height)
    ? { x, y } : null;
}

export const pinTip = (view, mark) => worldToScreen(view, mark.x + 0.5, mark.y + 0.5);

/** The product whose pin is under a screen position, or null. */
export function pinAt(marks, view, sx, sy) {
  let best = null, nearest = REACH;
  for (const [item, mark] of Object.entries(marks)) {
    const tip = pinTip(view, mark);
    const away = Math.min(Math.hypot(sx - tip.x, sy - tip.y), Math.hypot(sx - tip.x, sy - tip.y + PIN_HEIGHT));
    if (away <= nearest) { best = item; nearest = away; }
  }
  return best;
}

const FALLBACK = {
  supply: "Placed by its ore supply and linked districts instead. The trip to where you use it is not counted.",
  none: "No matching ore is mapped either, so its position is arbitrary. Mark a destination to guide it.",
  existing: "Made by existing machines, whose location is unknown. No new district is placed for it.",
};

/** One plan row as a title and explanation. */
export function destinationText({ x, y, basis, legs }) {
  if (basis !== "marked") return { title: "Not marked", lines: [FALLBACK[basis]] };
  return {
    title: `${x}, ${y}`,
    lines: legs.map(({ from, rate, tiles }) => (tiles !== null
      ? `${formatRate(rate)}/min travels ${formatRate(Math.round(tiles))} tiles from ${from}, in a straight line`
      : from === "existing" ? `${formatRate(rate)}/min comes from existing machines, location unknown`
        : `${from} has no site, so its trip is unknown`)),
  };
}

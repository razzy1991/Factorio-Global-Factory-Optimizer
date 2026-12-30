// Checks that a chosen file is a Factorio map export before anything is sent.
export const COUNTED = ["generated_chunks", "resources", "structures", "rails", "rail_signals", "rail_supports",
  "rolling_stock", "train_stops", "entity_ghosts", "enemy_spawners", "cliffs", "rocks", "tree_cells", "water_runs", "water_cells"];

export class ImportError extends Error {
  name = "ImportError";
}
const need = (ok, message) => { if (!ok) throw new ImportError(message); };
const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const emptyTable = (v) => isObject(v) && Object.keys(v).length === 0;     // how Lua writes an empty list

export function parseExport(source) {
  const text = source.replace(/^\ufeff/, "");
  need(text.trim(), "The file is empty.");
  let raw;
  try {
    raw = JSON.parse(text);
  } catch (error) {
    throw new ImportError(`The file is not valid JSON. ${error.message}`);
  }
  need(isObject(raw), "Expected a JSON object at the top level of the export.");
  need(!String(raw.format).startsWith("gfoe-planner/"),
    "This is a saved plan, not a map export. Import its map first, then choose Open plan.");
  need(!("targets" in raw && "raw_limits" in raw), "This is a production request, not a map export.");
  need(!Array.isArray(raw.terrain) && raw.bounds?.min_x === undefined,
    "This is a processed map result. Import the original Factorio map export instead.");
  need(isObject(raw.bounds), "Missing bounds. This does not look like a Factorio map export.");
  for (const corner of ["left_top", "right_bottom"]) for (const axis of ["x", "y"]) {
    need(Number.isSafeInteger(raw.bounds[corner]?.[axis]), `bounds.${corner}.${axis} must be a whole number.`);
  }
  const { left_top: a, right_bottom: b } = raw.bounds;
  need(b.x > a.x && b.y > a.y, "bounds.right_bottom must be right of and below bounds.left_top.");
  need(raw.generated_chunks !== undefined, "Missing generated_chunks. This does not look like a Factorio map export.");
  const counts = {};
  for (const layer of COUNTED) {
    const value = raw[layer];
    if (value === undefined) continue;
    need(Array.isArray(value) || emptyTable(value), `${layer} must be a list.`);
    counts[layer] = value.length ?? 0;
  }
  return {
    text,
    summary: {
      bounds: { min_x: a.x, min_y: a.y, max_x: b.x, max_y: b.y }, width: b.x - a.x, height: b.y - a.y, counts,
      dataset: typeof raw.dataset_id === "string" ? raw.dataset_id : null, demo: raw._demo === true,
    },
  };
}

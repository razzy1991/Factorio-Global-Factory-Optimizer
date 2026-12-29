// Layer visibility, saved in the URL hash as #layers=terrain,grid
export const LAYERS = [
  { id: "terrain", label: "Terrain" },
  { id: "resources", label: "Resource patches" },
  { id: "structures", label: "Existing structures" },
  { id: "districts", label: "Proposed districts" },
  { id: "labels", label: "District labels" },
  { id: "grid", label: "Grid" },
];

export function parseLayers(hash) {
  const value = new URLSearchParams(hash.replace(/^#/, "")).get("layers");
  const names = value === null ? null : value.split(",");
  return new Set(LAYERS.map((l) => l.id).filter((id) => names === null || names.includes(id)));
}

export const formatLayers = (on) => "#layers=" + LAYERS.map((l) => l.id).filter((id) => on.has(id)).join(",");

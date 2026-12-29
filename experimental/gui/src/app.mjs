import { createApi, MAX_BYTES } from "./api.mjs";
import { createControls } from "./controls.mjs";
import { demoFetch, SCENARIOS, showsDemoData } from "./demo.mjs";
import { el } from "./dom.mjs";
import { districtAt, tileInfo } from "./hit.mjs";
import { ImportError, parseExport } from "./importer.mjs";
import { renderInspector } from "./inspector.mjs";
import { formatLayers, LAYERS, parseLayers } from "./layers.mjs";
import { buildRasters, PALETTE } from "./raster.mjs";
import { itemName } from "./request.mjs";
import { createRenderer } from "./renderer.mjs";
import { exportPlan } from "./results.mjs";
import { fitBounds, knownBounds, panBy, screenToWorld, zoomAt } from "./viewport.mjs";

const $ = (id) => document.getElementById(id);
const canvas = $("map"), renderer = createRenderer(canvas);
const realApi = createApi();
const loadFixture = async (name) => {
  const response = await fetch(new URL(`../fixtures/${name}`, import.meta.url));
  if (!response.ok) throw new Error(`Missing fixture ${name}`);
  return response.text();
};

const state = {
  demoMode: false, scenario: SCENARIOS[0].id, layers: parseLayers(location.hash),
  file: null,             // {name, text, summary} of the imported export
  importError: null, map: null, plan: null, planned: null, error: null, busy: null, selected: null,
  view: { x: 0, y: 0, scale: 1 }, pointer: null,
};
let job = null;           // the request in progress

const api = () => (state.demoMode ? createApi({ fetch: demoFetch(state.scenario, loadFixture) }) : realApi);

// Requests

/** Runs one request at a time. Starting another, or cancelling, drops the earlier answer. */
async function run(kind, work, done) {
  job?.abort();
  const mine = job = new AbortController();
  Object.assign(state, { busy: kind, error: null });
  update();
  try {
    const result = await work(mine.signal);
    if (mine === job) done(result);
  } catch (error) {
    if (mine !== job) return;
    if (error.kind !== "cancelled") state.error = Object.assign(error, { during: kind });
    if (error.kind === "unreachable") checkHealth();
  }
  if (mine !== job) return;
  job = null;
  state.busy = null;
  update();
}

function stop() {
  job?.abort();
  job = null;
  state.busy = null;
}

function clearPlan() {
  Object.assign(state, { plan: null, planned: null, selected: null });
}

function loadMap() {
  clearPlan();
  setMap(null);
  state.importError = null;
  return run("map", (signal) => api().map(state.file.text, signal), (map) => { setMap(map); fit(); });
}

function setMap(map) {
  state.map = map;
  renderer.setMap(map, map && buildRasters(map));
}

async function importFile(file) {
  if (!file) return;
  if (state.demoMode) setDemo(false);
  stop();
  state.importError = null;
  try {
    if (file.size > MAX_BYTES) throw new ImportError("The file is over the backend's 64 MiB limit.");
    state.file = { name: file.name, ...parseExport(await file.text()) };
  } catch (error) {
    // The previous map stays as it was, because nothing was replaced.
    state.importError = `${file.name}: ${error.message}`;
    return update();
  }
  return loadMap();
}

function generate() {
  if (state.busy) { stop(); return update(); }
  const request = controls.check();
  if (!request || !state.map) return;
  const options = controls.options();
  clearPlan();
  return run("plan", (signal) => api().plan({ mapText: state.file.text, request, options, signal }), (plan) => {
    Object.assign(state, { plan, planned: { request, options } });
  });
}

async function checkHealth() {
  const node = $("health");
  if (state.demoMode) { node.dataset.state = ""; node.replaceChildren("Demo, backend not used"); return; }
  let ok = true, text = "Backend connected";
  try { await realApi.health(); } catch (error) {
    ok = false;
    text = error.kind === "unreachable" ? "Backend not reachable" : "Backend answered incorrectly";
  }
  if (state.demoMode) return;
  node.dataset.state = ok ? "ok" : "bad";
  node.replaceChildren(text, ok ? "" : el("button", { type: "button", onclick: checkHealth }, "Retry"));
}

async function setDemo(on) {
  stop();
  clearPlan();
  setMap(null);
  Object.assign(state, { demoMode: on, file: null, importError: null, error: null });
  checkHealth();
  update();
  if (!on) return;
  const text = await loadFixture("map-export.json");
  if (!state.demoMode || state.file) return;
  state.file = { name: "Synthetic demo map", text, summary: parseExport(text).summary };
  await loadMap();
}

// Panels

const controls = createControls($("controls"), { onSubmit: generate, onChange: () => updateInspector() });
const picker = el("input", { type: "file", accept: ".json,application/json", hidden: true, onchange: (e) => { importFile(e.target.files[0]); e.target.value = ""; } });
document.body.append(picker);

function updateMapPanel() {
  const s = state.file?.summary;
  controls.mapPanel.replaceChildren(...[
    el("h2", {}, "Map"),
    el("button", { type: "button", onclick: () => picker.click() }, "Import map export"),
    state.importError && el("p", { className: "error", role: "alert" }, state.importError),
    s && el("div", { id: "map-summary" },
      el("p", {}, state.file.name),
      el("p", { className: "dim" }, `x ${s.bounds.min_x} to ${s.bounds.max_x}, y ${s.bounds.min_y} to ${s.bounds.max_y}. ${s.width} × ${s.height} tiles`),
      el("details", {}, el("summary", {}, `${Object.values(s.counts).reduce((a, b) => a + b, 0).toLocaleString("en-US")} entries in the export`),
        el("table", {}, el("tbody", {}, Object.entries(s.counts).filter(([, n]) => n).map(([k, n]) =>
          el("tr", {}, el("td", {}, itemName(k.replaceAll("_", "-"))), el("td", { className: "num" }, n.toLocaleString("en-US")))))))),
  ].filter(Boolean));
}

function isStale() {
  if (!state.planned || state.demoMode) return false;
  const now = { request: controls.build().request, options: controls.options() };
  return JSON.stringify(now) !== JSON.stringify(state.planned);
}

function updateInspector() {
  renderInspector($("inspector"), {
    ...state, stale: isStale(), onSelect: (id) => select(id, true),
    onRetry: () => (state.error.during === "map" ? loadMap() : generate()),
  });
}

function update() {
  updateMapPanel();
  updateInspector();
  $("demo-banner").hidden = !showsDemoData({ ...state, summary: state.file?.summary });
  $("demo-mode").checked = state.demoMode;
  $("scenario").hidden = !state.demoMode;
  $("export").disabled = !state.plan;
  $("empty").hidden = Boolean(state.map || state.busy || state.file);
  controls.setButton(state.busy === "plan" ? { label: "Cancel", disabled: false, note: "Waiting for the plan." } : {
    label: state.demoMode ? "Show demo plan" : "Generate plan", disabled: !state.map || Boolean(state.busy),
    note: state.demoMode ? "Demo plans are fixed. The inputs above are checked but do not change them."
      : state.map ? "" : state.busy ? "Loading the map." : state.file ? "The map has not loaded. See the error on the right." : "Import a map first.",
  });
  draw();
}

function select(id, reveal = false) {
  state.selected = state.selected === id && reveal ? null : id;
  const site = state.plan?.placements.find((p) => p.id === state.selected && p.status === "placed");
  if (site && reveal) {
    const w = canvas.clientWidth, h = canvas.clientHeight, a = screenToWorld(state.view, 0, 0), b = screenToWorld(state.view, w, h);
    const shown = site.x >= a.x && site.y >= a.y && site.x + site.width <= b.x && site.y + site.height <= b.y;
    const tiny = Math.max(site.width, site.height) * state.view.scale < 80;
    if (!shown || tiny) state.view = fitBounds({ min_x: site.x, min_y: site.y, max_x: site.x + site.width, max_y: site.y + site.height }, w, h, Math.min(w, h) / 4);
  }
  updateInspector();
  if (!reveal && state.selected) $("inspector").querySelector(`[data-id="${CSS.escape(state.selected)}"]`)?.scrollIntoView({ block: "nearest" });
  draw();
}

// Map

let queued = false;
function draw() {
  if (queued) return;
  queued = true;
  requestAnimationFrame(() => {
    queued = false;
    renderer.draw({ ...state, placements: state.plan?.placements ?? [] });
    readout();
  });
}

function readout() {
  const zoom = `${state.view.scale.toFixed(2)} px per tile`;
  if (!state.map) { $("readout").textContent = ""; return; }
  if (!state.pointer) { $("readout").textContent = zoom; return; }
  const at = screenToWorld(state.view, state.pointer.x, state.pointer.y);
  const district = districtAt(state.plan?.placements ?? [], at.x, at.y);
  $("readout").textContent = [`x ${Math.floor(at.x)}, y ${Math.floor(at.y)}`, zoom, district && `Proposed ${district}`,
    ...tileInfo(state.map, at.x, at.y)].filter(Boolean).join("  ·  ");
}

function fit() {
  if (state.map) state.view = fitBounds(knownBounds(state.map), canvas.clientWidth, canvas.clientHeight);
  draw();
}
const zoom = (factor, x = canvas.clientWidth / 2, y = canvas.clientHeight / 2) => { state.view = zoomAt(state.view, x, y, factor); draw(); };
const position = (event) => { const r = canvas.getBoundingClientRect(); return { x: event.clientX - r.left, y: event.clientY - r.top }; };

let drag = null;
canvas.addEventListener("pointerdown", (event) => {
  if (event.button > 1) return;
  canvas.setPointerCapture(event.pointerId);
  drag = { start: position(event), last: position(event), moved: false };
});
canvas.addEventListener("pointermove", (event) => {
  state.pointer = position(event);
  if (drag) {
    drag.moved ||= Math.hypot(state.pointer.x - drag.start.x, state.pointer.y - drag.start.y) > 4;
    if (drag.moved) {
      canvas.classList.add("dragging");
      state.view = panBy(state.view, state.pointer.x - drag.last.x, state.pointer.y - drag.last.y);
      drag.last = state.pointer;
    }
  }
  draw();
});
const release = (event) => {
  if (drag && !drag.moved && event.type === "pointerup" && state.plan && state.layers.has("districts")) {
    const at = screenToWorld(state.view, drag.start.x, drag.start.y);
    select(districtAt(state.plan.placements, at.x, at.y));
  }
  drag = null;
  canvas.classList.remove("dragging");
};
canvas.addEventListener("pointerup", release);
canvas.addEventListener("pointercancel", release);
canvas.addEventListener("pointerleave", () => { state.pointer = null; draw(); });
canvas.addEventListener("wheel", (event) => {
  event.preventDefault();
  const { x, y } = position(event);
  zoom(Math.exp(-event.deltaY * (event.deltaMode === 1 ? 0.03 : 0.0015)), x, y);
}, { passive: false });
canvas.addEventListener("keydown", (event) => {
  const pan = { ArrowLeft: [60, 0], ArrowRight: [-60, 0], ArrowUp: [0, 60], ArrowDown: [0, -60] }[event.key];
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  if (pan) { state.view = panBy(state.view, ...pan); draw(); } else if (event.key === "+" || event.key === "=") zoom(1.5);
  else if (event.key === "-") zoom(1 / 1.5);
  else if (event.key === "0") fit();
  else return;
  event.preventDefault();
});

// Page wiring

const SWATCH = {
  terrain: `background:${PALETTE.terrain.water}`, resources: `background:${PALETTE.resources["copper-ore"]}`,
  structures: `background:${PALETTE.structures.structures}`, districts: "border:2px dashed #55c7e0",
  labels: "border-bottom:2px solid #55c7e0", grid: "border:1px solid #6b6e72",
};
function layerToggles() {
  $("layers").querySelectorAll("label").forEach((n) => n.remove());
  for (const { id, label } of LAYERS) {
    $("layers").append(el("label", { className: "check" }, el("input", {
      type: "checkbox", checked: state.layers.has(id), "data-layer": id,
      onchange: (event) => {
        if (event.target.checked) state.layers.add(id); else state.layers.delete(id);
        history.replaceState(null, "", formatLayers(state.layers));
        draw();
      },
    }), el("i", { className: "swatch", style: SWATCH[id] }), label));
  }
}
addEventListener("hashchange", () => { state.layers = parseLayers(location.hash); layerToggles(); draw(); });

$("scenario").append(...SCENARIOS.map((s) => el("option", { value: s.id }, s.label)));
$("scenario").addEventListener("change", (event) => {
  stop();
  clearPlan();
  Object.assign(state, { scenario: event.target.value, error: null });
  if (state.map) generate(); else update();
});
$("demo-mode").addEventListener("change", (event) => setDemo(event.target.checked));
$("empty-demo").addEventListener("click", () => setDemo(true));
$("empty-import").addEventListener("click", () => picker.click());
$("zoom").addEventListener("click", (event) => { if (event.target.dataset.zoom) zoom(Number(event.target.dataset.zoom)); });
$("fit").addEventListener("click", fit);
$("export").addEventListener("click", () => {
  const { filename, data } = exportPlan({ plan: state.plan, ...state.planned, summary: state.file.summary });
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2) + "\n"], { type: "application/json" }));
  el("a", { href: url, download: filename }).click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
});
$("viewport").addEventListener("dragover", (event) => event.preventDefault());
$("viewport").addEventListener("drop", (event) => { event.preventDefault(); importFile(event.dataTransfer.files[0]); });
addEventListener("focus", () => { if (!state.demoMode && $("health").dataset.state !== "ok") checkHealth(); });
new ResizeObserver(() => { renderer.resize(); draw(); }).observe(canvas);

layerToggles();
checkHealth();
update();

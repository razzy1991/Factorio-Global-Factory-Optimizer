import { setupDiagnostics } from "./diagnostic-view.mjs";
import { rejection } from "./diagnostics.mjs";
import { createApi, MAX_BYTES } from "./api.mjs";
import { createControls } from "./controls.mjs";
import { chainText, routeText, searchText, unmetText } from "./belt-view.mjs";
import { advise, beltTiers, currentRoutes, defaultTier, routeJob } from "./belts.mjs";
import { demoFetch, SCENARIOS, showsDemoData } from "./demo.mjs";
import { markAt, pinAt } from "./destinations.mjs";
import { el } from "./dom.mjs";
import { districtAt, tileInfo } from "./hit.mjs";
import { ImportError, parseExport } from "./importer.mjs";
import { renderInspector } from "./inspector.mjs";
import { formatLayers, LAYERS, parseLayers } from "./layers.mjs";
import { buildRasters, PALETTE } from "./raster.mjs";
import { addOperation, addedDistrict, guarded, managementRequest, removalBlock } from "./management.mjs";
import { invalidateRoutes } from "./route-invalidation.mjs";
import { itemName } from "./request.mjs";
import { checkReplay, emptyDecisions, fixedSites, identities, mapId, parseSave, patchAt, positionOf, readSave, rotate, same, saveData, siteSizes } from "./planner.mjs";
import { rejectedSites, releaseSite } from "./planner.mjs";
import { createHistory } from "./history.mjs";
import { connection, identityText } from "./identity.mjs";
import { createRenderer } from "./renderer.mjs";
import { exportPlan } from "./results.mjs";
import { fitBounds, knownBounds, panBy, screenToWorld, zoomAt } from "./viewport.mjs";
import { statusText } from "./entities.mjs";
import { setupLibrary } from "./library.mjs";

const $ = (id) => document.getElementById(id);
const canvas = $("map"), renderer = createRenderer(canvas);
const realApi = createApi();
setupLibrary(realApi);
const loadFixture = async (name) => {
  const response = await fetch(new URL(`../fixtures/${name}`, import.meta.url));
  if (!response.ok) throw new Error(`Missing fixture ${name}`);
  return response.text();
};

const state = {
  demoMode: false, scenario: SCENARIOS[0].id, layers: parseLayers(location.hash),
  catalog: null, references: null, rejected: [], panel: "overview",
  file: null,             // {name, text, summary} of the imported export
  importError: null, map: null, plan: null, planned: null, error: null, busy: null, selected: null,
  view: { x: 0, y: 0, scale: 1 }, pointer: null,
  picking: null,          // the product whose destination is being marked
  decisions: emptyDecisions(), choosing: false, ghost: null,
};
const history = createHistory();
const selectedSite = () => state.plan?.placements.find((p) => p.id === state.selected);
const editable = () => state.plan && !state.demoMode && !state.busy && !isStale();
let fileRead = 0;
let job = null;           // the request in progress

const api = () => (state.demoMode ? createApi({ fetch: demoFetch(state.scenario, loadFixture) }) : realApi);

const diagnostics = setupDiagnostics(canvas, state, select, draw);
let conflict = null;
function updateDiagnostics() {
  if (conflict && (conflict.ghost ? conflict.ghost !== state.ghost : !state.rejected.includes(conflict.id))) conflict = null;
  diagnostics.update(proposal, conflict);
}

// Requests

/** Runs one request at a time. Starting another, or cancelling, drops the earlier answer. */
async function run(kind, work, done) {
  job?.abort();
  const mine = job = new AbortController();
  Object.assign(state, { busy: kind, error: null, rejected: [] });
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
  history.clear();
  Object.assign(state, { plan: null, planned: null, selected: null, decisions: emptyDecisions(), choosing: false, ghost: null });
  feedback();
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
  if (state.plan && !state.demoMode && !confirm("Replacing the map clears this plan, locks and undo history. Save first to keep them. Continue?")) return;
  if (state.demoMode) setDemo(false);
  const read = ++fileRead;
  stop();
  state.importError = null;
  state.picking = null;
  try {
    if (file.size > MAX_BYTES) throw new ImportError("The file is over the backend's 64 MiB limit.");
    const parsed = parseExport(await file.text());
    const digest = await mapId(parsed.text);
    if (read !== fileRead) return;
    state.file = { name: file.name, ...parsed, digest };
  } catch (error) {
    if (read !== fileRead) return;
    // The previous map stays as it was, because nothing was replaced.
    state.importError = `${file.name}: ${error.message}`;
    return update();
  }
  controls.clearDestinations();     // marks belong to the map they were made on
  return loadMap();
}

function generate(fresh = false) {
  if (state.busy) { stop(); state.ghost = null; feedback(); return update(); }
  if (!state.map || (!state.demoMode && !state.catalog)) return;
  const request = controls.check();
  if (!request) return;
  const options = controls.options();
  const planned = { request, options, form: controls.snapshot() };
  if (state.demoMode) {
    clearPlan();
    return run("plan", (signal) => api().plan({ mapText: state.file.text, request, options, signal }),
      (plan) => Object.assign(state, { plan, planned }));
  }
  const decisions = fresh ? emptyDecisions() : state.decisions;
  const fixed = !fresh && state.plan ? fixedSites(state.plan, decisions) : {};
  if (state.plan?.management && !fresh && !Object.keys(request.targets).some((id) => Object.hasOwn(state.catalog.products, id))) {
    feedback("Keep at least one supported target to retain managed districts.", true);
    return;
  }
  return propose({ planned, fixed, decisions, overview: true, fresh });
}

async function loadCatalog() {
  try {
    const catalog = await realApi.catalog(AbortSignal.timeout(8000));
    if (state.catalog) return;
    controls.setCatalog(catalog);
    state.catalog = catalog;
    $("catalog-error").hidden = true;
    update();
  } catch (error) {
    $("catalog-error").hidden = false;
    $("catalog-error").replaceChildren("Catalog unavailable. ", error.message,
      el("button", { type: "button", onclick: loadCatalog }, "Retry catalog"));
    return;
  }
  try {
    state.references = await realApi.references(AbortSignal.timeout(8000));
  } catch {
    state.references = false;
  }
  updateInspector();
}

let healthCheck = 0;
async function checkHealth() {
  const mine = ++healthCheck;
  let health = null, error = null;
  if (!state.demoMode) {
    try { health = await realApi.health(AbortSignal.timeout(5000)); } catch (e) { error = e; }
    if (mine !== healthCheck) return;
  }
  const node = $("health"), now = connection({ demo: state.demoMode, health, error });
  if (health && now.state === "ok" && !state.catalog) loadCatalog();
  if (health) {
    const { text, title } = identityText(health);
    Object.assign($("identity"), { textContent: text, title });
  }
  const text = `${now.mode}, ${now.text}`;
  if (node.dataset.text === text) return;     // announce changes only
  Object.assign(node.dataset, { state: now.state, text });
  node.replaceChildren(text, now.state === "bad" ? el("button", { type: "button", onclick: checkHealth }, "Retry") : "");
}

async function setDemo(on) {
  fileRead++;
  stop();
  clearPlan();
  setMap(null);
  Object.assign(state, { demoMode: on, file: null, importError: null, error: null, picking: null });
  controls.clearDestinations();
  checkHealth();
  update();
  if (!on) return;
  const text = await loadFixture("map-export.json");
  if (!state.demoMode || state.file) return;
  state.file = { name: "Synthetic demo map", text, summary: parseExport(text).summary };
  await loadMap();
}

// Panels

const controls = createControls($("controls"), { onSubmit: generate, onChange: () => {
  state.rejected = [];
  if (state.picking && !controls.hasTarget(state.picking)) return pick(null);
  state.choosing = false;
  state.ghost = null;
  feedback();
  update();
}, onPick: pick });
const picker = el("input", { type: "file", accept: ".json,application/json", hidden: true, onchange: (e) => { importFile(e.target.files[0]); e.target.value = ""; } });
document.body.append(picker);

const expansion = $("expand"), product = $("district-product"), output = $("district-rate");
function updateExpansion() {
  expansion.hidden = !state.plan?.production || !state.catalog || state.demoMode;
  if (expansion.hidden) return;
  if (!product.options.length) {
    product.append(...Object.keys(state.catalog.products).sort().map((id) =>
      el("option", { value: id, selected: id === "iron-plate" }, itemName(id))));
  }
  $("expand-fields").disabled = !editable();
  $("expand-note").hidden = !isStale();
}
expansion.addEventListener("submit", (event) => {
  event.preventDefault();
  if (!editable()) return;
  try {
    const operation = addOperation(product.value, output.value, state.catalog);
    output.setCustomValidity("");
    manage(operation);
  } catch (error) {
    output.setCustomValidity(error.message);
    output.reportValidity();
  }
});
output.addEventListener("input", () => output.setCustomValidity(""));

function updateMapPanel() {
  const s = state.file?.summary;
  controls.mapPanel.replaceChildren(...[
    el("h2", {}, "01   Map"),
    el("button", { type: "button", onclick: () => picker.click() }, s ? "Change map" : "Import map export"),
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
  return !same(now.request, state.planned.request) || !same(now.options, state.planned.options);
}

function updateInspector() {
  renderInspector($("inspector"), {
    ...state, stale: isStale(), beltTier: beltTier(), onSelect: (id) => select(id, true),
    onPanel: (panel) => {
      state.panel = panel;
      select(null);
      $("inspector").scrollTop = 0;
    },
    onRetry: () => (state.error.during === "map" ? loadMap() : generate()),
  });
}

let proposal = null, routing = null, router = null;
const tiers = () => beltTiers(state.plan.districts.policy.belt, state.catalog?.belts);
const tier = () => $("belt-tier").value;
const beltTier = () => ($("belts").hidden ? undefined : tiers().find((t) => t.name === tier()));
const perMin = (n) => Number(n.toFixed(3)).toLocaleString("en-US");
$("show-belts").addEventListener("change", draw);
$("belt-tier").addEventListener("change", update);
$("generate-belts").addEventListener("click", () => {
  if (!editable() || routing) return;
  // Off the main thread, so the map stays usable. A job whose plan or tier changed is dropped.
  const job = routing = { plan: state.plan, tier: tier() }, available = tiers(), results = [];
  router = new Worker(new URL("./belt-worker.mjs", import.meta.url), { type: "module" });
  router.onmessage = ({ data }) => {
    if (routing !== job) return;
    results.push(data);
    if (results.length === 1) showRoutes({ ...data, ...job });
    if (results.length === available.length) {
      endRouting();
      showComparison(advise(results, job.tier));
    }
  };
  router.onerror = (event) => {
    if (routing !== job) return;
    endRouting();
    $("belt-report").replaceChildren(el("p", { className: "failure" }, "Routing failed. ", event.message));
  };
  router.postMessage(routeJob(state.plan, state.map, state.planned.options, available, job.tier));
  proposal = null;
  $("belt-report").replaceChildren(el("p", { className: "dim" }, "Routing…"));
  update();
});

function endRouting() {
  router.terminate();
  routing = null;
  $("generate-belts").disabled = !editable();
}

function showRoutes(result) {
  proposal = result;
  updateDiagnostics();
  $("show-belts").checked = true;
  const fmt = perMin, external = el("details", {}, el("summary", {}, "External and unplaced endpoints"));
  const report = $("belt-report"), swatch = (className, text) => [el("i", { className }), text];
  const count = proposal.routes.length, { requested, connected, unmet } = proposal.totals;
  const outcome = (done, short) => (short <= 1e-6 ? undefined : done ? "partial" : "failure");
  report.replaceChildren(
    el("p", {}, el("strong", { className: outcome(connected, requested - connected) }, `Connected ${fmt(connected)} of ${fmt(requested)}/min`),
      ` · ${count} route${count === 1 ? "" : "s"} · ${proposal.count} belts · ${proposal.ms.toFixed(1)} ms`),
    unmetText(unmet) && el("p", { className: "partial" }, "Unmet: ", unmetText(unmet)),
    el("p", { className: "dim" }, "Between placed districts. Production is not reduced by missing belts, and sustained delivery is unverified."),
    el("div", { id: "belt-comparison" }, el("p", { className: "dim" }, "Comparing the other tiers…")),
    el("p", { className: "dim" }, searchText(proposal.search)),
    el("p", { className: "legend" }, swatch("tier-" + proposal.tier.toLowerCase(), proposal.tier + " belt"), swatch("in", "Tunnel entrance"),
      swatch("out", "Exit"), swatch("splitter", "Splitter"), swatch("bridge", "Bridge between modules")));
  const placed = new Set(state.plan.placements.filter((s) => s.status === "placed").map((s) => s.id));
  const owner = new Map(proposal.rows.flatMap((r) => r.routes.map((b) => [b, r.from])));
  proposal.rows.forEach((r, i) => {
    const parent = placed.has(r.from) && placed.has(r.to) ? report : external;
    parent.append(el("article", { "data-row": i },
      el("b", {}, itemName(r.item)), el("div", {}, r.from, " → ", r.to),
      el("div", {}, `Requested ${fmt(r.requested)} · allocated ${fmt(r.allocated)} · ${r.required} belt${r.required === 1 ? "" : "s"} needed`),
      el("strong", { className: outcome(r.connected, r.unmet) }, `Connected ${fmt(r.connected)} · unmet ${fmt(r.unmet)}`),
      el("div", {}, routeText(r.routes)),
      ...r.routes.flatMap((b) => ["from", "join"].filter((end) => b[end]).map((end) => {
        const { at, priority } = b[end], trunk = proposal.routes[b[end].route], { x, y } = trunk.path[at];
        return el("div", {}, `${end === "from" ? "Branches off" : "Merges into"} the belt from ${owner.get(trunk)} at ${x}, ${y}. ` +
          `Together ${fmt(trunk.loads[at])} of ${fmt(b.tier)}/min` +
          (priority ? `. Set the splitter's ${end === "from" ? "output" : "input"} priority to ${priority}` : ""));
      })),
      ...r.routes.flatMap((b) => b.chains.map((c) => el("div", { className: "dim" }, `${c.site} · ${chainText(c)}`))),
      ...r.shortfalls.map((s) => el("div", { className: r.connected ? "partial" : "failure" }, `${fmt(s.rate)} unmet · ${s.reason}`))));
  });
  if (external.childElementCount > 1) report.append(external);
  draw();
}

/** Connected items/min for every tier, and advice only for links that lack belt capacity. */
function showComparison({ tiers, rows, enough }) {
  const short = (t) => Object.values(t.unmet).some((n) => n > 1e-6);
  $("belt-comparison").replaceChildren(
    el("table", {}, el("thead", {}, el("tr", {}, ["Tier", "Belt / min", "Connected", "Unmet"].map((h) => el("th", { scope: "col" }, h)))),
      el("tbody", {}, tiers.map((t) => el("tr", { "aria-current": t.name === proposal.tier ? "true" : undefined },
        el("td", {}, t.name), el("td", {}, perMin(t.rate)), el("td", {}, `${perMin(t.connected)} / ${perMin(t.requested)}`),
        el("td", {}, (short(t) ? unmetText(t.unmet) : "none") + (t.limited ? " · search limit reached" : "")))))),
    el("p", { className: "dim" }, enough ? `${enough} is the lowest tier where belt capacity limits no link here.` :
      "Belt capacity limits a link in every available tier.", " Checked banks keep basic belts in all of them."));
  rows.forEach((advice, i) => advice &&
    $("belt-report").querySelector(`[data-row="${i}"]`).append(el("div", { className: "advice" }, advice.text)));
}

function update() {
  const policy = state.plan?.districts?.policy;
  $("belts").hidden = !policy?.belt || !state.plan.districts.links || state.demoMode;
  const choices = $("belts").hidden ? [] : tiers().map((t) => [t.name, `${t.name} · ${t.rate.toLocaleString("en-US")}/min`]);
  if (choices.length && choices.join() !== [...$("belt-tier").options].map((o) => [o.value, o.text]).join())
    $("belt-tier").replaceChildren(...choices.map(([value, text]) => el("option", { value, selected: value === defaultTier(tiers()) }, text)));
  if (routing && !currentRoutes(routing, state.plan, isStale(), tier())) {
    endRouting();
    $("belt-report").replaceChildren();
  }
  $("generate-belts").disabled = !editable() || Boolean(routing);
  if (proposal && !currentRoutes(proposal, state.plan, isStale(), tier())) {
    proposal = null;
    $("belt-report").replaceChildren();
  }
  updateDiagnostics();
  updateMapPanel();
  updateExpansion();
  updateInspector();
  updateEditor();
  for (const id of ["map-tools", "layers", "zoom", "readout"]) $(id).hidden = !state.map;
  $("focus-plan").hidden = !state.plan?.placements.some((p) => p.status === "placed");
  $("save").disabled = !editable();
  $("open").disabled = !state.map || !state.catalog || state.demoMode || Boolean(state.busy);
  $("open").title = state.map ? "" : "Import the map this plan was saved for first";
  $("undo").disabled = !history.canUndo || !editable();
  $("redo").disabled = !history.canRedo || !editable();
  $("demo-banner").hidden = !showsDemoData({ ...state, summary: state.file?.summary });
  $("demo-mode").checked = state.demoMode;
  $("scenario").hidden = !state.demoMode;
  $("export").disabled = !state.plan;
  $("empty").hidden = Boolean(state.map || state.busy || state.file);
  controls.body.inert = !state.catalog && !state.demoMode;
  controls.setMarking({ picking: state.picking, canMark: Boolean(state.map) && !state.demoMode });
  canvas.classList.toggle("picking", Boolean(state.picking || state.choosing));
  $("picking").hidden = !state.picking;
  if (state.picking) $("picking").replaceChildren(el("span", {}, ""), `Click where ${itemName(state.picking)} should be delivered. Drag to pan, Esc to cancel.`);
  controls.setButton(state.busy === "plan" ? { label: "Cancel", disabled: false, note: "Waiting for the plan." } : {
    label: state.demoMode ? "Show demo plan" : state.plan ? "Replan factory" : "Generate factory",
    disabled: !state.map || Boolean(state.busy) || (!state.demoMode && !state.catalog),
    note: state.demoMode ? "Demo plans are fixed. The inputs above are checked but do not change them."
      : !state.catalog ? "Waiting for production catalog…" : state.map ? "" : state.busy ? "Loading the map." : state.file ? "Map unavailable." : "Load a map to generate.",
  });
  draw();
}

// District editing. Only a successful backend response replaces the current plan.

function feedback(message = "", bad = false) {
  const note = $("feedback");
  note.textContent = message;
  note.hidden = !message;
  note.classList.toggle("bad", bad);
}

const snapshot = ({ plan, planned, decisions, selected, panel }) => ({ plan, planned, decisions, selected, panel });
/** Call once per accepted change. A drag reaches this only through its release. */
function remember(label) {
  if (state.plan) history.record(label, snapshot(state));
}

function step(kind) {
  if (!editable() || drag) return;
  const entry = history[kind](snapshot(state));
  if (!entry) return;
  Object.assign(state, entry.state, { choosing: false, picking: null, ghost: null, error: null });
  state.rejected = [];
  controls.restore(state.planned.form);
  feedback(`${kind === "undo" ? "Undid" : "Redid"} ${entry.label}.`);
  update();
}

function propose({ planned = state.planned, fixed, decisions, previous = state.plan && identities(state.plan),
  message = "", label = "replan", opening = false, sizes, overview = opening, fresh = false,
  accepted = !opening && !fresh ? state.plan?.management?.state : undefined, operation, reposition }) {
  const { request, options } = planned;
  fileRead++;
  const before = state.plan;
  const mapText = state.file.text;
  state.picking = null;
  state.choosing = false;
  if (!state.ghost?.pending) state.ghost = null;
  feedback("Checking sites…");
  return run("plan", async (signal) => {
    try {
      let prior = accepted;
      const call = (sites, management) => realApi.plan({ mapText, request,
        options: { ...options, fixed: sites, ore: decisions.ore }, management, signal });
      if (operation && !prior) {
        // Adopt the exact currently placed sites before asking for an edit by stable ID.
        const adopt = fixedSites(before, decisions, true);
        const adopted = await call(adopt, {});
        if (signal.aborted) return;
        checkReplay(adopted, previous, adopt, decisions, siteSizes(before));
        prior = adopted.management.state;
      }
      const released = prior && !opening ? sitesToRelease(prior, fixed, decisions, reposition, !accepted) : [];
      const plan = await call(opening && prior ? {} : fixed,
        prior && managementRequest(prior, operation, released, reposition));
      if (!plan.engine) throw Error("Expected a production engine response. Restart the backend.");
      checkReplay(plan, previous, fixed, decisions, opening ? sizes : siteSizes(state.plan));
      return plan;
    } catch (error) {
      if (signal.aborted) return;
      if (!state.plan && !opening) { feedback(); throw error; }
      if (!opening && overview && !operation) state.rejected = rejectedSites(error.message, state.decisions);
      if (state.ghost) state.ghost.pending = false;
      if (!opening) conflict = rejection(error.message, state.ghost, state.rejected);
      feedback(`${error.status ? `HTTP ${error.status} · ` : ""}${error.message} ${state.plan ? "Previous plan kept." : "Plan not opened."}`, true);
    }
  }, (plan) => {
    if (!plan) return;
    remember(label);
    if (opening) controls.restore(planned.form);
    const nextDecisions = { ...decisions };
    if (!opening) delete nextDecisions.released;
    if (before && routing) {
      endRouting();
      $("belt-report").replaceChildren();
    }
    if (!opening && !fresh && plan.management && proposal?.plan === before &&
        planned.options.allow_cliff_removal === state.planned.options.allow_cliff_removal) {
      proposal = invalidateRoutes(proposal, before, plan, beltTier());
      $("belt-report").replaceChildren(el("p", { className: "dim" },
        proposal.invalidated ? `${proposal.invalidated} ${proposal.invalidated === 1 ? "route" : "routes"} invalidated. ` : "",
        proposal.routes.length ? "Unaffected belts remain visible. " : "",
        "Generate Belt Routes to update the full proposal."));
    }
    Object.assign(state, { plan, planned, decisions: nextDecisions, ghost: null });
    if (operation) {
      const added = addedDistrict(before, plan);
      state.selected = added ?? null;
      state.panel = "overview";
      $("inspector").scrollTop = 0;
      fitFactory();
    }
    if (overview || !selectedSite()) state.selected = null;
    if (overview) { state.panel = "overview"; $("inspector").scrollTop = 0; }
    if (overview) fitFactory();
    const outcome = plan.status === "infeasible" ? "HTTP 422 · Insufficient supply or machine capacity. Deficits are shown in Overview."
      : plan.status === "partial" ? "Partial plan. See Overview for placement and production gaps." : "";
    feedback([message, outcome].filter(Boolean).join(" "));
  });
}

function sitesToRelease(prior, fixed, decisions, reposition, adopting) {
  const ids = new Set(decisions.released);
  if (reposition && Object.hasOwn(prior.options.fixed, reposition)) ids.add(reposition);
  // The bootstrap pins automatic sites only while adopting the current plan.
  if (adopting) for (const id of Object.keys(prior.options.fixed)) ids.add(id);
  return [...ids].filter((id) => !Object.hasOwn(fixed, id) && Object.hasOwn(prior.districts, id));
}

function manage(operation) {
  if (!editable() || drag) return;
  const id = operation.id;
  if (operation.action === "remove" && removalBlock(state.plan, state.decisions, id)) return;
  const label = operation.action === "add" ? `add ${itemName(operation.product)} district` : `${operation.action} ${id}`;
  propose({ fixed: fixedSites(state.plan, state.decisions), decisions: state.decisions, operation, label,
    message: operation.action === "remove" ? `Removed ${id}.` : "District added." });
}

const releaseFixed = (decisions, id) => ({ ...decisions, released: [...new Set([...decisions.released ?? [], id])] });

function adjust(next) {
  if (!next || !editable() || state.decisions.locked.includes(next.id) || guarded(state.plan, next.id)) return;
  const before = state.plan.placements.find((p) => p.id === next.id);
  if (before.status === "placed" && same(positionOf(before), positionOf(next))) {
    state.ghost = null;     // under one tile, so nothing to check or undo
    feedback("Position unchanged.");
    return draw();
  }
  const label = `${before.status !== "placed" ? "placement" : before.orientation !== next.orientation ? "rotation" : "move"} of ${next.id}`;
  const decisions = structuredClone(state.decisions);
  if (!decisions.manual.includes(next.id)) decisions.manual.push(next.id);
  const fixed = fixedSites(state.plan, decisions, !state.plan.management);
  fixed[next.id] = positionOf(next);
  state.ghost = { ...next, pending: true };
  propose({ fixed, decisions, label, message: `Placed ${next.id} at ${next.x}, ${next.y} · ${next.orientation}°` });
}

function assign(p, patch) {
  const decisions = structuredClone(state.decisions);
  if (patch) decisions.ore[p.id] = patch.anchor;
  else delete decisions.ore[p.id];
  propose({ fixed: fixedSites(state.plan, decisions, !state.plan.management), decisions, label: `ore source of ${p.id}`, message: "Source updated. Existing sites held." });
}

function updateEditor() {
  const p = selectedSite(), panel = $("editor");
  panel.hidden = !state.plan || state.demoMode || Boolean(state.busy) || (!p && !isStale() && !state.rejected.length);
  if (panel.hidden) return;
  const button = (label, onclick, disabled = false) => el("button", { type: "button", onclick, disabled }, label);
  const reset = button("New plan", () => {
    if (confirm("Generate from the current inputs without explicit districts, sites, locks or ore choices?")) generate(true);
  }, Boolean(state.busy));
  if (isStale() || state.rejected.length) {
    const actions = state.rejected.map((id) => {
      const locked = state.decisions.locked.includes(id);
      const manual = state.decisions.manual.includes(id) || state.decisions.ore[id];
      const action = locked ? "Unlock" : "Release";
      return button(`${action} ${id}${manual ? " & clear site choices" : ""}`, () => {
        remember(`${action} ${id}`);
        const released = releaseSite(state.decisions, id);
        state.decisions = state.plan.management ? releaseFixed(released, id) : released;
        state.rejected = state.rejected.filter((other) => other !== id);
        feedback(`Released ${id}. Replan to apply your targets.`);
        update();
      });
    });
    panel.replaceChildren(el("p", { className: "stale" }, actions.length
      ? "Replan rejected. Release the named site or restore your inputs. Other locks stay in place."
      : "Showing the previous plan. Replan to check changes against held sites."), ...actions,
      button("Restore inputs", () => { controls.restore(state.planned.form); state.rejected = []; feedback(); update(); }), reset);
    return;
  }
  const { locked, manual, ore } = state.decisions, held = locked.includes(p.id);
  const guard = guarded(state.plan, p.id);
  const removeWhy = removalBlock(state.plan, state.decisions, p.id);
  const explicit = state.plan.instances.find((i) => i.id === p.id)?.explicit;
  const placed = p.status === "placed", patch = p.assigned_patch;
  const fallback = state.plan.gaps?.missing_layouts.find((g) => g.districts.includes(p.id));
  const choices = p.patches ?? [];
  const source = patch ?? choices.find((v) => same(v.anchor, ore[p.id]));
  const label = (v) => `[${v.anchor.join(", ")}] · ${v.stock === null ? "unknown stock" : v.stock.toLocaleString("en-US") + " ore"}`;
  const placeAt = (orientation) => button(`Place ${orientation}°`, () => {
    const size = p.catalog ? p.catalog.core.map((n) => n + 2 * p.catalog.access)
      : state.plan.districts.districts.find((d) => d.id === p.id).size;
    const [width, height] = orientation ? [...size].reverse() : size;
    state.choosing = { id: p.id, orientation, width, height };
    state.ghost = null;
    feedback(`Click the center of a ${width} × ${height} site. Esc cancels.`);
    update();
  });
  panel.replaceChildren(...[
    el("button", { className: "close", type: "button", "aria-label": "Close district", onclick: () => select(null) }, "×"),
    el("h2", {}, p.id, held ? " · Locked" : guard ? " · Protected" : manual.includes(p.id) ? " · Manual site" : ""),
    el("p", { className: explicit ? "explicit" : "dim" }, explicit ? "Explicit district" : "Automatic district"),
    ...diagnostics.production(p.id),
    button("Duplicate district", () => manage({ action: "duplicate", id: p.id })),
    el("button", { type: "button", disabled: Boolean(removeWhy), "aria-describedby": removeWhy ? "remove-reason" : undefined,
      onclick: () => manage({ action: "remove", id: p.id }) }, "Remove district"),
    removeWhy && el("p", { id: "remove-reason", className: "dim" }, removeWhy),
    p.layout && el("p", {}, statusText[p.layout.status], ` · ${p.layout.entities.length} entities`),
    p.layout?.reserves.length > 0 && el("p", {}, "Dashed bays reserved for expansion"),
    fallback && el("p", {}, fallback.reason),
    el("p", {}, p.schematic ? `${p.schematic.repeats} catalog modules · ${p.schematic.reserved} reserved`
      : p.catalog ? `Catalog #${p.catalog.index} · ${p.catalog.core.join(" × ")} + ${p.catalog.access} access per side` : "Estimated footprint",
      placed ? ` · ${p.width} × ${p.height} · ${p.orientation}°` : ` · ${p.reason}`),
    placed && button("Zoom to district", () => {
      state.view = fitBounds({ min_x: p.x, min_y: p.y, max_x: p.x + p.width, max_y: p.y + p.height },
        canvas.clientWidth, canvas.clientHeight, 68);
      draw();
    }),
    placed && button("Rotate 90°", () => adjust(rotate(p)), held || guard),
    !placed && placeAt(0),
    !placed && placeAt(90),
    placed && !guard && button(held ? "Unlock" : "Lock", () => {
      remember(`${held ? "unlock" : "lock"} of ${p.id}`);
      state.choosing = false;
      state.decisions = { ...state.decisions, locked: held ? locked.filter((id) => id !== p.id) : [...locked, p.id] };
      if (held && state.plan.management && !manual.includes(p.id)) state.decisions = releaseFixed(state.decisions, p.id);
      state.ghost = null;
      feedback();
      update();
    }),
    button("Reposition", () => {
      const decisions = { ...state.decisions, manual: manual.filter((id) => id !== p.id) };
      const fixed = fixedSites(state.plan, decisions, !state.plan.management);
      delete fixed[p.id];
      propose({ fixed, decisions, reposition: state.plan.management && p.id,
        label: `reposition of ${p.id}`, message: "Automatic site search complete." });
    }, held || guard),
    choices.length && el("p", {}, itemName(choices[0].name), ore[p.id] ? " · Manual" : " · Automatic",
      source ? ` ${label(source)}` : " · No site"),
    p.stock_warning && el("p", { className: "short" }, p.stock_warning),
    choices.length && el("select", { "aria-label": "Ore source", onchange: (e) => assign(p, choices[Number(e.target.value)]) },
      el("option", { value: "-1", selected: !ore[p.id] }, "Automatic source"),
      choices.map((v, i) => el("option", { value: String(i), selected: same(v.anchor, ore[p.id]) }, label(v)))),
    choices.length && button(state.choosing === "ore" ? "Cancel" : "Pick ore on map", () => {
      state.choosing = state.choosing === "ore" ? false : "ore";
      state.ghost = null;
      if (state.choosing) fit();
      feedback(state.choosing ? "Click a circled deposit. Zoom to separate nearby sources. Esc cancels." : "");
      update();
    }),
    reset,
  ].filter(Boolean));
}

// Destinations

/** Starts marking a product's destination, or stops with null. */
function pick(item) {
  state.choosing = false;
  state.ghost = null;
  feedback();
  const before = state.picking;
  state.picking = item;
  state.pointer = null;
  update();
  if (item) canvas.focus();
  else if (before) document.querySelector(`[aria-label="${CSS.escape(`Mark where ${itemName(before)} is delivered`)}"], [aria-label="${CSS.escape(`Move the ${itemName(before)} destination`)}"]`)?.focus();
}

/** The tile being aimed at: under the pointer, or the middle of the view for the keyboard. */
function aim() {
  const p = state.pointer ?? { x: canvas.clientWidth / 2, y: canvas.clientHeight / 2 };
  return markAt(state.map, screenToWorld(state.view, p.x, p.y));
}

function placeMark() {
  const mark = aim(), item = state.picking;
  if (!mark) { $("picking").firstChild.textContent = "That land is not scanned. "; return; }
  state.picking = null;
  update();
  controls.setDestination(item, mark);
}

function pinsAndLegs() {
  const marks = controls.destinations(), pins = [], legs = [];
  for (const row of state.demoMode ? [] : state.plan?.destinations ?? []) {
    const mark = marks[row.item];
    if (row.basis !== "marked" || drag?.pin === row.item || mark?.x !== row.x || mark?.y !== row.y) continue;
    for (const leg of row.legs) {
      const site = state.plan.placements.find((p) => p.id === leg.from && p.status === "placed");
      if (site) legs.push({ site, mark });
    }
  }
  for (const [item, mark] of Object.entries(marks)) {
    if (item !== state.picking) pins.push({ mark: drag?.pin === item && drag.mark ? drag.mark : mark, label: itemName(item) });
  }
  const ghost = state.picking && state.map && aim();
  if (ghost) pins.push({ mark: ghost, label: itemName(state.picking), ghost: true });
  return { pins, legs };
}

function select(id, reveal = false) {
  state.choosing = false;
  state.ghost = null;
  feedback();
  state.selected = state.selected === id && reveal ? null : id;
  if (state.selected) state.panel = "districts";
  const site = state.plan?.placements.find((p) => p.id === state.selected && p.status === "placed");
  if (site && reveal) {
    const w = canvas.clientWidth, h = canvas.clientHeight, a = screenToWorld(state.view, 0, 0), b = screenToWorld(state.view, w, h);
    const shown = site.x >= a.x && site.y >= a.y && site.x + site.width <= b.x && site.y + site.height <= b.y;
    const tiny = Math.max(site.width, site.height) * state.view.scale < 80;
    if (!shown || tiny) state.view = fitBounds({ min_x: site.x, min_y: site.y, max_x: site.x + site.width, max_y: site.y + site.height }, w, h, Math.min(w, h) / 4);
  }
  updateInspector();
  updateEditor();
  updateDiagnostics();
  diagnostics.selected();
  if (state.selected) { $("inspector").scrollTop = 0; $("editor").scrollTop = 0; }
  draw();
}

// Map

let queued = false;
function draw() {
  if (queued) return;
  queued = true;
  requestAnimationFrame(() => {
    queued = false;
    renderer.draw({ ...state, entityView: $("view-mode").value === "entity",
      belts: $("show-belts").checked ? proposal?.entities : undefined, beltTier: beltTier(),
      placements: state.plan?.placements ?? [], ...pinsAndLegs() });
    diagnostics.paint($("show-belts").checked);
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

function fitFactory() {
  const sites = state.plan.placements.filter((p) => p.status === "placed");
  if (!sites.length) return fit();
  state.view = fitBounds({
    min_x: Math.min(...sites.map((p) => p.x)), min_y: Math.min(...sites.map((p) => p.y)),
    max_x: Math.max(...sites.map((p) => p.x + p.width)), max_y: Math.max(...sites.map((p) => p.y + p.height)),
  }, canvas.clientWidth, canvas.clientHeight, Math.min(85, canvas.clientWidth / 6));
  draw();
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
  const at = position(event);
  drag = { start: at, last: at, moved: false, pin: state.picking ? null : pinAt(controls.destinations(), state.view, at.x, at.y) };
  if (state.choosing || event.button === 1) drag.pin = null;
  if (!event.button && !drag.pin && !state.picking && !state.choosing && editable() && state.layers.has("districts")) {
    const world = screenToWorld(state.view, at.x, at.y);
    const id = districtAt(state.plan.placements, world.x, world.y);
    if (id) {
      select(id);
      drag.site = selectedSite();
      drag.locked = state.decisions.locked.includes(id) || guarded(state.plan, id);
    }
  }
});
canvas.addEventListener("pointermove", (event) => {
  state.pointer = position(event);
  if (drag) {
    drag.moved ||= Math.hypot(state.pointer.x - drag.start.x, state.pointer.y - drag.start.y) > 4;
    if (drag.moved && drag.site) {
      if (drag.locked) return feedback("District locked. Unlock it before moving.", true);
      const x = drag.site.x + Math.round((state.pointer.x - drag.start.x) / state.view.scale);
      const y = drag.site.y + Math.round((state.pointer.y - drag.start.y) / state.view.scale);
      state.ghost = { ...drag.site, x, y, pending: true };
      feedback(`Move to ${x}, ${y} · Release to check`);
    } else if (drag.moved && drag.pin) {
      drag.mark = aim() ?? drag.mark;
    } else if (drag.moved) {
      canvas.classList.add("dragging");
      state.view = panBy(state.view, state.pointer.x - drag.last.x, state.pointer.y - drag.last.y);
      drag.last = state.pointer;
    }
  } else canvas.classList.toggle("pin", !state.picking && Boolean(pinAt(controls.destinations(), state.view, state.pointer.x, state.pointer.y)));
  draw();
});
const release = (event) => {
  const done = drag && event.type === "pointerup" ? drag : null;
  if (drag?.site && !done) {
    state.ghost = null;
    feedback();
  } else if (done?.site && done.moved && !done.locked) {
    adjust(state.ghost);
  } else if (done && !done.moved && state.choosing && editable()) {
    if (state.choosing === "ore") {
      const p = selectedSite(), patch = patchAt(p.patches, state.view, done.start);
      if (patch) assign(p, patch);
      else feedback("Click the center of a circled deposit.", true);
    } else {
      const at = screenToWorld(state.view, done.start.x, done.start.y), shape = state.choosing;
      adjust({ ...shape, x: Math.round(at.x - shape.width / 2), y: Math.round(at.y - shape.height / 2) });
    }
  } else if (done && !done.moved && !done.site && !done.pin && !state.picking && !state.choosing &&
      $("show-belts").checked && diagnostics.routeAt(screenToWorld(state.view, done.start.x, done.start.y))) {
    // The route inspector owns this click. District drags and destination pins take priority.
  } else if (done?.mark) {
    drag = null;
    controls.setDestination(done.pin, done.mark);
  } else if (done && !done.moved && state.picking) {
    state.pointer = done.start;
    placeMark();
  } else if (drag && !drag.moved && event.type === "pointerup" && state.plan && state.layers.has("districts")) {
    const at = screenToWorld(state.view, drag.start.x, drag.start.y);
    select(districtAt(state.plan.placements, at.x, at.y));
  }
  drag = null;
  canvas.classList.remove("dragging");
  draw();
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
  if (event.key === "Enter" && state.picking) { placeMark(); event.preventDefault(); return; }
  if (pan) { state.view = panBy(state.view, ...pan); draw(); } else if (event.key === "+" || event.key === "=") zoom(1.5);
  else if (event.key === "-") zoom(1 / 1.5);
  else if (event.key === "0") fit();
  else return;
  event.preventDefault();
});

addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  if (state.busy) return;
  if (state.picking) pick(null);
  drag = null;
  state.choosing = false;
  state.ghost = null;
  feedback();
  update();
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
        window.history.replaceState(null, "", formatLayers(state.layers));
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
$("demo-mode").addEventListener("change", (event) => {
  if (event.target.checked && state.plan && !confirm("Demo mode clears the current plan and locks. Continue?")) return update();
  setDemo(event.target.checked);
});
$("empty-sample").addEventListener("click", async () => {
  const sample = JSON.parse(await loadFixture("map-export.json"));
  delete sample._demo;  // Only the terrain is synthetic. The live engine computes the plan.
  if (!state.file && !state.busy) importFile(new File([JSON.stringify(sample)], "Synthetic basin.json"));
});
$("empty-import").addEventListener("click", () => picker.click());
$("zoom").addEventListener("click", (event) => { if (event.target.dataset.zoom) zoom(Number(event.target.dataset.zoom)); });
$("fit").addEventListener("click", fit);
$("focus-plan").addEventListener("click", fitFactory);
$("view-mode").addEventListener("change", draw);
function download({ filename, data }) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2) + "\n"], { type: "application/json" }));
  el("a", { href: url, download: filename }).click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
$("export").addEventListener("click", () => download(exportPlan({ plan: state.plan, ...state.planned, summary: state.file.summary })));
$("save").addEventListener("click", () => download({ filename: "factory.gfoe.json", data: saveData(state) }));
const opener = el("input", { type: "file", accept: ".json", hidden: true, id: "plan-file" });
document.body.append(opener);
$("open").addEventListener("click", () => opener.click());
opener.addEventListener("change", async () => {
  const file = opener.files[0];
  opener.value = "";
  if (!file) return;
  const read = ++fileRead, before = state.plan, map = state.file;
  try {
    const source = await file.text();
    if (read !== fileRead || before !== state.plan || map !== state.file || state.busy) return;
    const { fixed, decisions, districts, sizes, migration, management, ...planned } = readSave(parseSave(source), map.digest, state.catalog);
    if (migration && !confirm(migration)) return;
    if (state.plan && !confirm("Replace the current districts, sites and locks with this saved plan? You can undo this.")) return;
    if (planned.options.allow_cliff_removal && !confirm("This plan allows cliff removal. Allow it for this preview?")) return;
    if (!migration && !same(controls.build().request, planned.request) && !confirm("Production request differs. Restore the saved inputs and recheck all sites and locks?")) return;
    propose({ planned, fixed, decisions, sizes, previous: districts, opening: true, accepted: management, label: "opened plan",
      message: migration ? "Older inputs restored. Sites regenerated without old locks or ore choices." : "Plan reopened. Saved sites and locks rechecked." });
  } catch (error) { feedback(error.message, true); }
});
$("undo").addEventListener("click", () => step("undo"));
$("redo").addEventListener("click", () => step("redo"));
addEventListener("keydown", (event) => {
  if (!(event.ctrlKey || event.metaKey) || event.altKey || event.target.matches?.("input:not([type=checkbox]), select, textarea")) return;
  const key = event.key.toLowerCase(), kind = key === "y" || (key === "z" && event.shiftKey) ? "redo" : key === "z" ? "undo" : null;
  if (!kind) return;
  event.preventDefault();
  step(kind);
});
$("viewport").addEventListener("dragover", (event) => event.preventDefault());
$("viewport").addEventListener("drop", (event) => { event.preventDefault(); importFile(event.dataTransfer.files[0]); });
addEventListener("focus", () => { if (!state.demoMode && $("health").dataset.state !== "ok") checkHealth(); });
setInterval(() => { if (!document.hidden && !state.demoMode && !state.busy) checkHealth(); }, 10_000);
new ResizeObserver(() => { renderer.resize(); draw(); }).observe(canvas);

Object.assign($("identity"), { textContent: identityText(null).text, title: identityText(null).title });
layerToggles();
checkHealth();
update();

// Results panel: idle, working, each kind of failure, and the plan itself.
import { destinationText } from "./destinations.mjs";
import { el } from "./dom.mjs";
import { formatRate } from "./rational.mjs";
import { itemName } from "./request.mjs";
import { clearingCounts, describePlan } from "./results.mjs";

const rate = (value) => (value === null ? "" : el("span", { title: `${value} per minute` }, formatRate(value)));
const table = (heads, rows) => el("table", {},
  el("thead", {}, el("tr", {}, heads.map((h, i) => el("th", { className: i ? "num" : "", scope: "col" }, h)))),
  el("tbody", {}, rows.map((cells) => el("tr", {}, cells.map((c, i) => el("td", { className: i ? "num" : "" }, c ?? ""))))));

export function describeFailure(error) {
  const doing = error.during === "map" ? "loading the map" : "planning";
  switch (error.kind) {
    case "unreachable": return { title: "Cannot reach the backend", retry: true };
    case "http": return { title: error.status >= 500 ? `The backend failed while ${doing}` : "The backend refused the request" };
    case "malformed": return { title: "The response does not match the API contract" };
    case "too-large": return { title: "The request is too large" };
    default: return { title: `Something went wrong while ${doing}` };
  }
}

function failure(error, demoMode, onRetry) {
  const { title, retry } = describeFailure(error);
  return el("div", { className: "state failed", role: "alert", "data-kind": error.kind },
    el("h3", {}, title),
    error.status && el("p", {}, `HTTP ${error.status}`, error.code && [" · ", el("code", {}, error.code)]),
    error.field && el("p", {}, "Failing field: ", el("code", {}, error.field)),
    el("p", {}, error.message),
    el("p", { className: "dim" }, (error.during === "map" ? "The map was not loaded" : "No plan is shown") + (demoMode ? "." : ", and no example data was used in its place.")),
    retry && el("button", { type: "button", onclick: onRetry }, "Retry"));
}

function districtDetail(d, terrain, cliffConsent) {
  const counts = clearingCounts(d.footprint, terrain);
  const flows = (title, list) => list.length > 0 && [el("h3", {}, title), table(["Item", "/min", "Belts"],
    list.map((f) => [itemName(f.item), rate(f.rate), f.medium === "belt" ? String(f.belts) : "pipe"]))];
  return el("div", { className: "detail" },
    d.catalog && el("p", {}, `Catalog #${d.catalog.index} · ${d.catalog.core.join(" × ")} core + ${d.catalog.access} tiles of access per side. Geometry only.`),
    el("p", {}, d.footprint
      ? `${d.catalog ? "Catalog" : "Estimated"} footprint ${d.footprint.width} × ${d.footprint.height} tiles, top left at ${d.footprint.x}, ${d.footprint.y}.`
      : d.catalog ? "No site for this catalog footprint."
      : d.estimate ? `Estimated size ${d.estimate[0]} × ${d.estimate[1]} tiles. Not on the map.` : "Existing site."),
    d.footprint && el("p", {}, d.footprint.orientation === 90 ? "Orientation 90° · Quarter turn" : "Orientation 0°"),
    d.why && el("p", { className: "dim" }, `Why here: ${d.why}`),
    counts && [
      el("h3", {}, "Clearing"),
      el("p", {}, `${counts.tree} tree cell${counts.tree === 1 ? "" : "s"} · ${counts.rock} rock box${counts.rock === 1 ? "" : "es"} · ${counts.cliff} cliff box${counts.cliff === 1 ? "" : "es"}`),
      el("p", { className: "dim" }, "Trees and rocks cost zero. A cell may contain several trees.",
        cliffConsent && " Cliff removal allowed for this plan."),
    ],
    el("h3", {}, "Machines"),
    table(["Module", "Machines"], d.modules.map((m) => [
      `${Object.keys(m.steps).map(itemName).join(", ")} (${itemName(m.machine)})`, String(m.machines)])),
    flows("Needs", d.inputs), flows("Delivers", d.outputs));
}

function planView(plan, { selected, stale, onSelect, terrain, cliffConsent }) {
  const v = describePlan(plan), split = v.status === "infeasible";
  const missing = v.districts.filter((d) => d.reason).length;
  return [
    el("div", { className: `state ${v.status}`, "data-status": v.status },
      el("h3", {}, v.outcome.title), el("p", {}, v.outcome.detail),
      v.error && el("p", {}, el("code", {}, v.error.code), ` · ${v.error.message}`),
      el("p", { className: "dim" }, v.outcome.caveat)),
    stale && el("p", { className: "stale" }, "The inputs changed after this plan was made. Generate again to update it."),

    v.shortages.length > 0 && [el("h2", {}, "Shortages"), table(["Item", "Limit", "Missing"], v.shortages.map((s) => [
      itemName(s.item), s.kind, el("span", { className: "short", title: s.missing }, formatRate(s.missing) + s.unit)]))],
    v.limits.length > 0 && el("p", { className: "dim" }, `Held back first by ${v.limits.map((l) =>
      `${itemName(l.item)} (${l.kind === "raw_limit" ? "ore limit" : "machine cap"})`).join(" and ")}.`),

    el("h2", {}, "Production, items per minute"),
    v.targets.map((t) => [
      el("div", { className: "row", style: "grid-template-columns: 1fr auto; margin: 0" }, itemName(t.item),
        el("span", { className: "num" }, rate(t.achieved), " of ", rate(t.requested))),
      el("div", { className: `bar ${t.share < 1 ? "under" : ""}` }, el("i", { style: `width:${Math.floor(t.share * 100)}%` })),
    ]),
    el("p", { className: "dim" }, "Achievable of requested, if every district is built."),

    v.destinations.length > 0 && [el("h2", {}, "Destinations"), v.destinations.map((d) => {
      const { title, lines } = destinationText(d);
      return el("div", { className: `destination ${d.basis}`, "data-item": d.item },
        el("div", {}, el("strong", {}, itemName(d.item)), el("span", { className: "num" }, title)),
        lines.map((line) => el("p", { className: "dim" }, line)));
    })],

    el("h2", {}, `Districts${missing ? `, ${missing} without a site` : ""}`),
    split && v.districts.length > 0 && el("p", { className: "dim", style: "margin-bottom: 6px" }, "Footprints are sized for the requested rates, not the achievable ones."),
    !v.districts.length && el("p", { className: "dim" }, "No new districts. Existing idle capacity covers this request."),
    v.districts.map((d) => [
      el("button", {
        type: "button", className: `district ${d.reason ? "missing" : d.status === "existing" ? "existing" : ""}`,
        "aria-pressed": String(d.id === selected), "data-id": d.id, onclick: () => onSelect(d.id),
      }, el("strong", {}, d.id), el("span", { className: "dim" },
        d.footprint ? `Proposed at ${d.footprint.x}, ${d.footprint.y}` : d.status === "existing" ? "Existing site"
          : d.status === "blocked" ? "Blocked, not on the map" : "Not placed, not on the map"),
      d.reason && el("span", { className: "short" }, d.reason)),
      d.id === selected && districtDetail(d, terrain, cliffConsent),
    ]),

    el("h2", {}, "New machines"),
    table(split ? ["Product", "Requested", "Achievable", "Reserve"] : ["Product", "Machines", "Reserve"], v.machines.map((m) => [
      el("span", { title: itemName(m.machine) }, itemName(m.item), m.reused !== "0" && el("span", { className: "dim" }, ` (${formatRate(m.reused)}/min reused)`)),
      String(m.requested), ...(split ? [String(m.achievable ?? "")] : []), String(m.reserve)])),

    el("h2", {}, "Materials, items per minute"),
    table(split ? ["Item", "Requested", "Achievable", "Limit"] : ["Item", "Needed", "Limit"], v.materials.map((m) => [
      itemName(m.item), rate(m.required), ...(split ? [rate(m.achievable)] : []), rate(m.limit)])),

    el("h2", {}, `Warnings (${v.warnings.length})`),
    el("ul", {}, v.warnings.map((w) => el("li", {}, w))),
    el("details", {}, el("summary", {}, "Assumptions"), el("ul", {}, v.assumptions.map((a) => el("li", {}, a)))),
  ];
}

export function renderInspector(root, { plan, error, demoMode, busy, selected, stale, onSelect, onRetry, map, planned }) {
  const scroll = root.scrollTop;
  const content = error ? failure(error, demoMode, onRetry)
    : busy ? el("div", { className: "state" }, el("h3", {}, busy === "map" ? "Loading the map…" : "Planning…"))
      : plan ? planView(plan, { selected, stale, onSelect, terrain: map?.terrain,
        cliffConsent: !demoMode && planned?.options.allow_cliff_removal })
        : [el("h2", {}, "Results"), el("p", { className: "dim" }, "Set targets and limits, then generate a plan. The proposed districts, shortages and warnings appear here.")];
  root.replaceChildren(...[content].flat(4).filter(Boolean));
  root.scrollTop = scroll;
}

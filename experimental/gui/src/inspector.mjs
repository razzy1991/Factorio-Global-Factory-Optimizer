// Results panel: idle, working, each kind of failure, and the plan itself.
import { destinationText } from "./destinations.mjs";
import { el } from "./dom.mjs";
import { drawEntities } from "./entities.mjs";
import { formatRate } from "./rational.mjs";
import { guarded } from "./management.mjs";
import { itemName } from "./request.mjs";
import { clearingCounts, describePlan, portLoads } from "./results.mjs";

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
      ? `${d.catalog || d.schematic ? "Catalog" : "Estimated"} footprint ${d.footprint.width} × ${d.footprint.height} tiles, top left at ${d.footprint.x}, ${d.footprint.y}.`
      : d.catalog || d.schematic ? "No site for this catalog footprint."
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

function referencesView(references, products) {
  if (!references) return el("p", { className: "dim" }, references === false ? "Reference gallery unavailable." : "Loading references…");
  const ids = Object.keys(references);
  if (!ids.length) return el("p", { className: "dim" }, "No schematic references available.");
  const match = Object.keys(products).find((id) => ids.includes(id));
  const graphic = el("div");
  function show(id) {
    const layout = references[id], scale = 560 / layout.width;
    const canvas = el("canvas", { width: 560, height: Math.ceil(layout.height * scale), "aria-label": itemName(id) + " reference" });
    drawEntities(canvas.getContext("2d"), { layout }, [0, 0, 560], scale);
    graphic.replaceChildren(canvas, el("p", { className: "dim" },
      `${layout.width} × ${layout.height} tiles · ` + Object.entries(layout.steps).map(([product, step]) =>
        `${step.machines} × ${itemName(step.machine)} for ${itemName(product)}`).join(" · ")));
  }
  show(match ?? ids[0]);
  return el("details", { className: "references" },
    el("summary", {}, "Schematic references"),
    el("p", {}, "Gallery only. These examples are never placed, sized to this district or exported."),
    !match && el("p", { className: "dim" }, "No matching reference. Browse other products below."),
    el("select", { "aria-label": "Reference product", onchange: (e) => show(e.target.value) },
      ids.map((id) => el("option", { value: id, selected: id === match }, itemName(id)))), graphic);
}

function engineDistricts(plan, { selected, onSelect, decisions, references, map, planned, beltTier }) {
  const active = plan.instances.find((i) => i.id === selected);
  const sites = new Map(plan.placements.map((p) => [p.id, p]));
  const dimensions = (i) => {
    const p = sites.get(i.id);
    return (p.status === "placed" ? [p.width, p.height] : i.layout.size).join(" × ");
  };
  const detail = active && describePlan(plan).districts.find((d) => d.id === selected);
  const match = detail?.schematic, loads = match ? portLoads(match, beltTier ? beltTier.rate / plan.districts.policy.belt : 1) : [];
  const fallback = plan.gaps.missing_layouts.find((g) => g.districts.includes(selected));
  return [
    active && [
      el("h2", {}, active.explicit ? "Explicit" : "Automatic", " · ", itemName(active.layout.readiness), " · items / min"),
      table(["Product", "Machines", "Requested", "Installed"], Object.entries(active.products).map(([id, p]) =>
        [itemName(id), String(p.machines), rate(p.output), rate(p.capacity)])),
      fallback && el("p", {}, fallback.reason),
      match && [
        el("h3", {}, `${match.repeats} × ${itemName(match.product)} · ${match.reserved} reserved`),
        el("p", {}, match.reason, " Blue inputs · gold outputs where belted."),
        table(["Installed surplus", "Ingredient limit", "Achievable"], [
          [rate(match.surplus), rate(match.ingredient_limited), rate(match.achievable)]]),
        el("p", {}, `Module use ${formatRate(100 * match.utilization)}% · last ${formatRate(100 * match.last_utilization)}%`),
        ...(loads.length ? [
          el("h3", {}, "Belt load per port"),
          table(["Port", "Planned", "Full use", "Belt limit", ""], loads.map((p) =>
            [p.label, rate(p.planned), rate(p.full), rate(p.limit), el("span", { className: p.status === "Over the limit" ? "short" : "" }, p.status)])),
          el("p", { className: "dim" }, "What the busiest module needs at each port" + (beltTier ? `, on ${beltTier.name.toLowerCase()} logistics belts` : "") + ". Delivery is not verified."),
        ] : []),
      ],
      referencesView(references, active.products),
      districtDetail(detail, map.terrain, planned.options.allow_cliff_removal),
    ],
    el("h2", {}, "Districts"),
    el("p", { className: "dim" }, "Select to inspect. Drag a district on the map to move it."),
    plan.instances.map((i) => el("button", {
      className: "district" + (i.placement !== "placed" ? " missing" : ""), "data-id": i.id,
      "aria-pressed": String(i.id === selected), onclick: () => onSelect(i.id),
    }, el("strong", {}, i.id), decisions.locked.includes(i.id) ? " · Locked" : guarded(plan, i.id) ? " · Protected" : "",
    el("span", { className: i.explicit ? "explicit" : "dim" }, i.explicit ? "Explicit" : "Automatic"),
    el("span", { className: i.placement === "placed" ? "dim" : "short" },
      `${itemName(i.placement)} · ${itemName(i.layout.readiness)} · ${dimensions(i)}`))),
  ];
}

function engineOverview(plan, onSelect) {
  const { gaps, requirements, production } = plan;
  const products = Object.entries(requirements.products);
  const raw = Object.entries(requirements.raw);
  return [
    el("h2", {}, "Targets · items / min"),
    Object.entries(plan.targets).map(([id, t]) => el("div", { className: "goal" },
      el("div", { className: "spread" }, el("strong", {}, itemName(id)),
        el("span", { className: t.status === "planned" ? "good" : "short" }, itemName(t.status))),
      el("div", { className: "spread" }, el("span", {}, rate(t.requested), " ", t.basis, " requested"),
        t.net !== null && el("span", {}, rate(t.achieved), " net achievable")),
      t.basis === "gross" && t.net !== null && el("p", { className: "dim" }, "Net target ", rate(t.net), " · Gross needed ", rate(t.gross)))),
    gaps.unsupported.map((g) => el("p", { className: "short" }, itemName(g.item), " · ", g.reason)),
    gaps.shortfalls.map((g) => el("p", { className: "short" }, itemName(g.item), " · ", itemName(g.kind.replaceAll("_", "-")),
      " short by ", rate(g.deficit), " ", g.unit)),
    gaps.unplaced.length > 0 && [
      el("h2", { className: "short" }, `${gaps.unplaced.length} without a site`),
      el("div", { className: "unplaced" }, gaps.unplaced.map((g) => el("button", {
        className: "district missing", onclick: () => onSelect(g.district),
      }, g.district, " · ", g.reason))),
      el("p", { className: "short" }, "Achievable rates ignore lost output from unplaced districts, including upstream suppliers."),
    ],
    production && !production.feasible && el("p", { className: "stale" }, "Sites and capacities below are sized for the requested rates."),
    plan.blueprints?.length > 0 && [
      el("h2", {}, "Placed blueprints · / min"),
      table(["Blueprint", "Used", "Capacity"], plan.blueprints.map((b) => [b.name || b.id,
        ...(b.installed === "0" ? ["Space only", ""] : [rate(b.operating), rate(b.installed)])])),
      el("p", { className: "dim" }, "Used output replaces new machines and appears as Idle below. Select a blueprint for its needs or the reason it does not count."),
    ],
    products.length > 0 && [
      el("h2", {}, "Factory capacity · / min"),
      table(["Product", "Gross", "Installed", "Placed"], products.map(([id, p]) =>
        [itemName(id), rate(p.gross_required), rate(p.installed_capacity), rate(p.placed_capacity)])),
      el("p", { className: "dim" }, "Gross includes internal demand. Placed capacity counts machines with a proposed site."),
      plan.management && [
        el("h2", {}, "Production balance · / min"),
        table(["Product", "New", "Internal", "Surplus"], products.map(([id, p]) =>
          [itemName(id), rate(p.new_production), rate(p.internal_consumption),
            el("span", { className: p.excess_output && p.excess_output !== "0" ? "explicit" : "" }, rate(p.excess_output ?? "0"))])),
        el("p", { className: "dim" }, "Requested new production. Internal demand includes ingredients for surplus output."),
      ],
      el("details", {}, el("summary", {}, "Supply, idle use & new machines"),
        table(["Product", "Supply", "Idle", "New / min"], products.map(([id, p]) =>
          [itemName(id), rate(p.existing_supply_used), rate(p.idle_capacity_used), rate(p.new_production)])),
        table(["Machines", "Needed", "Installed", "Spare/min"], products.map(([id, p]) =>
          [el("span", { title: itemName(p.machine) }, itemName(id)), p.required_machines, p.installed_machines, rate(p.spare_capacity)]))),
    ],
    plan.unmodeled.length > 0 && [
      el("h2", {}, "Unmodeled needs · estimates"),
      el("div", { className: "needs" }, plan.unmodeled.map((n) => el("div", { title: n.detail },
        el("span", { className: "dim" }, itemName(n.kind), n.item && " · " + n.item),
        el("strong", {}, rate(n.estimate), " ", n.unit)))),
    ],
    gaps.missing_layouts.length > 0 && [
      el("h2", {}, "Missing layouts"),
      gaps.missing_layouts.map((g) => el("p", {}, `${g.districts.length} schematic · ${g.reason}`)),
    ],
    raw.length > 0 && [el("h2", {}, "Ore · / min"), table(["Material", "Needed", "Limit"], raw.map(([id, r]) =>
      [itemName(id), rate(r.required), r.limit === null ? "Undeclared" : rate(r.limit)]))],
    plan.destinations?.length > 0 && el("details", {}, el("summary", {}, "Destinations"), plan.destinations.map((d) => {
      const { title, lines } = destinationText(d);
      return el("div", { className: "destination " + d.basis }, itemName(d.item), " · ", title, lines.map((line) => el("p", {}, line)));
    })),
    el("details", {}, el("summary", {}, "Warnings & assumptions"),
      el("ul", {}, [...new Set([...plan.warnings, ...plan.districts?.warnings ?? [], ...production?.assumptions ?? [],
        ...plan.unmodeled.map((n) => n.detail)])].map((s) => el("li", {}, s)))),
  ];
}

function engineView(plan, state) {
  const total = plan.instances.length, placed = total - plan.gaps.unplaced.length;
  const districts = state.panel === "districts" && total > 0;
  const readiness = Object.entries(Object.groupBy(plan.instances, (i) => i.layout.readiness))
    .map(([kind, group]) => group.length + " " + kind).join(" · ");
  return [
    el("div", { className: "state " + plan.status, "data-status": plan.status },
      el("h3", { className: "spread" }, itemName(plan.status),
        el("span", {}, total ? `${placed} / ${total} placed` : "No new districts")),
      readiness && el("p", {}, "Layouts · ", readiness),
      el("p", {}, plan.error && plan.status === "infeasible" ? "HTTP 422 · " : "", plan.error?.message ?? "Modeled production · Operation and delivery unverified.")),
    state.blueprintNote && el("p", { id: "blueprint-note", className: "stale" }, state.blueprintNote),
    total > 0 && el("div", { className: "basis tabs" }, ["overview", "districts"].map((panel) =>
      el("button", { "aria-pressed": String(panel === state.panel), onclick: () => state.onPanel(panel) },
        panel === "overview" ? "Overview" : "Districts · " + total))),
    districts ? engineDistricts(plan, state) : engineOverview(plan, state.onSelect),
  ];
}

export function renderInspector(root, state) {
  const { plan, error, demoMode, busy, selected, stale, onSelect, onRetry, map, planned } = state;
  const scroll = root.scrollTop;
  const content = error ? failure(error, demoMode, onRetry)
    : busy ? el("div", { className: "state" }, el("h3", {}, busy === "map" ? "Loading the map…" : "Planning…"))
      : plan?.engine ? engineView(plan, state)
      : plan ? planView(plan, { selected, stale, onSelect, terrain: map?.terrain,
        cliffConsent: !demoMode && planned?.options.allow_cliff_removal })
        : [el("h2", {}, "Factory overview"), el("h3", {}, map ? "Ready to plan" : "Awaiting map"),
          el("p", { className: "dim" }, "Choose your output goals. The engine calculates ingredients, machines and sites."),
          el("h2", {}, "Reading the map"),
          el("p", {}, "Scroll to zoom · Drag to pan"),
          el("p", { className: "dim" }, "Select a proposed district to see its machines, change its site or lock it before replanning.")];
  root.replaceChildren(...[content].flat(4).filter(Boolean));
  root.scrollTop = scroll;
}

import { beltLoad, diagnose } from "./diagnostics.mjs";
import { el } from "./dom.mjs";
import { STATUSES } from "./manual-belts.mjs";
import { formatRate } from "./rational.mjs";
import { fitBounds, worldToScreen } from "./viewport.mjs";

const tones = {
  "Below target": "#ff7068", Full: "#56e1ac", Excess: "#6ccaff", Unknown: "#b2bac5",
  Saturated: "#ffae52", Partial: "#56e1ac", "Under 50%": "#6ccaff", Bottleneck: "#ff739d",
  "External only": "#b2bac5", Complete: "#56e1ac", Disconnected: "#ff7068", Incomplete: "#ffca57", Connected: "#56e1ac",
  Illegal: "#c77dff", "Wrong way": "#ff739d", Incompatible: "#ff9dec", "Tier bottleneck": "#ffae52",
  "Insufficient capacity": "#ffca57", Unverified: "#b2bac5",
  Overlap: "#ff7068", Protected: "#ff9dec", Terrain: "#ffca57", "No site": "#b2bac5", Clear: "#56e1ac",
};
const keys = {
  production: ["Below target", "Full", "Excess", "Unknown"],
  logistics: ["Saturated", "Partial", "Under 50%", "Bottleneck", "Disconnected"],
  connectivity: ["Complete", "Incomplete", "Disconnected", "External only"],
  placement: ["Overlap", "Protected", "Terrain", "No site"],
  manual: STATUSES,
};
const rate = n => Number.isFinite(n) ? formatRate(n) : "unknown";
const ends = ({ from, to, joins }) => `${from?.name ?? "open"} → ${to?.name ?? joins ?? "open"}`;
const name = row => row.belt ? `${row.id} · ${row.item ?? "no item"} · ${ends(row)}` : row.item ? `${row.item} · ${row.from} → ${row.to}` : row.id;
const style = status => `--tone:${tones[status]}`;

function details(row, mode, tier) {
  if (row.belt) return [...row.issues, ...row.notes];
  if (row.item) return [
    `${tier ?? "unknown"} belt · required ${rate(row.requested)} · connected ${rate(row.connected)} · delivered unknown (/min)`,
    ...(row.shortfalls ?? []).map(s => `${rate(s.rate)}/min unmet · ${s.reason}`),
  ];
  if (row.reason) return [row.reason];
  if (mode === "connectivity") return row.issues;
  return row.products.map(p => `${p.item} · requested ${rate(p.requested)} · installed ${rate(p.installed)} · achievable ${rate(p.achievable)} (/min)`);
}

function paint(ctx, view, data, mode, focused, showBelts, showSites) {
  const { scale } = view;
  const outline = (site, color, dashed = false) => {
    const { x, y } = worldToScreen(view, site.x, site.y);
    const box = [x, y, site.width * scale, site.height * scale];
    ctx.fillStyle = color + "32";
    ctx.fillRect(...box);
    ctx.strokeStyle = color;
    ctx.lineWidth = 3;
    ctx.setLineDash(dashed ? [7, 4] : []);
    ctx.strokeRect(...box);
  };
  ctx.save();
  if (mode === "manual") for (const row of data.manual) for (const { x, y } of row.belt.path) {
    const at = worldToScreen(view, x + .5, y + .5), w = Math.max(5, scale * (row === focused ? 1.3 : 1));
    ctx.fillStyle = tones[row.status] + "b8";
    ctx.fillRect(at.x - w / 2, at.y - w / 2, w, w);
  }
  if (showSites && !["logistics", "manual"].includes(mode)) {
    for (const node of data.nodes.values()) {
      const status = node[mode];
      if (node.placed && status !== "Clear") outline(node.site, tones[status], node === focused);
    }
    if (mode === "placement" && data.rejected?.ghost) outline(data.rejected.ghost, tones[data.rejected.status], true);
  }
  if (mode === "logistics" && data.routed) {
    for (const row of data.links) {
      if (showSites && (row.status !== "Connected" || row === focused)) {
        for (const id of [row.from, row.to]) {
          const node = data.nodes.get(id);
          if (node?.placed) outline(node.site, tones[row.status], row !== focused);
        }
      }
    }
    ctx.setLineDash([]);
    if (showBelts) for (const row of data.links) {
      for (const route of row.routes) {
        route.path.forEach(({ x, y }, i) => {
          const at = worldToScreen(view, x + .5, y + .5);
          const w = Math.max(4, scale);
          if (row === focused) {
            ctx.fillStyle = "#ffffffad";
            ctx.fillRect(at.x - w / 2 - 2, at.y - w / 2 - 2, w + 4, w + 4);
          }
          ctx.fillStyle = tones[beltLoad(route.loads?.[i], route.tier)] + "cc";
          ctx.fillRect(at.x - w / 2, at.y - w / 2, w, w);
        });
      }
    }
  }
  ctx.restore();
}

export function setupDiagnostics(canvas, state, select, draw) {
  const panel = document.getElementById("diagnostics"), picker = document.getElementById("overlay");
  const findings = document.getElementById("findings");
  let data, focused, previousProposal, previousPlan;
  const mode = () => picker.value;

  function locate(row) {
    const sites = row.belt ? [] : row.item ? [row.from, row.to].map(id => data.nodes.get(id)?.site)
      : [row.ghost ?? data.nodes.get(row.id)?.site];
    const boxes = sites.filter(s => s && (s.status === "placed" || s === row.ghost));
    for (const route of row.belt ? [row.belt] : row.routes ?? []) for (const tile of route.path)
      boxes.push({ x: tile.x, y: tile.y, width: 1, height: 1 });
    if (boxes.length) {
      const bounds = { min_x: Infinity, min_y: Infinity, max_x: -Infinity, max_y: -Infinity };
      for (const box of boxes) {
        bounds.min_x = Math.min(bounds.min_x, box.x);
        bounds.min_y = Math.min(bounds.min_y, box.y);
        bounds.max_x = Math.max(bounds.max_x, box.x + box.width);
        bounds.max_y = Math.max(bounds.max_y, box.y + box.height);
      }
      state.view = fitBounds(bounds, canvas.clientWidth, canvas.clientHeight, 65);
    }
    if (row !== data.rejected) select(row.id ?? null);
    focused = row.belt ? data.manual.find(r => r.id === row.id) : row;
    render();
    draw();
  }

  function render() {
    if (!data) return;
    const { nodes, health, links, conflicts, routed } = data;
    const all = [...nodes.values()], current = mode();
    const summary = el("div", { className: "counts" });
    function metric(label, key, target) {
      const matches = data.groups[key];
      const n = health[key];
      summary.append(el("button", {
        className: n && key !== "meeting" ? "alert" : "",
        title: "Locate " + label.toLowerCase(),
        onclick() {
          picker.value = target;
          if (matches?.length) locate(matches[(matches.indexOf(focused) + 1) % matches.length]);
          else switchMode();
        },
      }, label + " ", el("b", {}, n ?? "unknown")));
    }
    if (state.plan) {
      metric("On target", "meeting", "production");
      metric("Below", "below", "production");
      metric("Disconnected", "disconnected", "connectivity");
      metric("Bottlenecks", "bottlenecks", "logistics");
      metric("Conflicts", "conflicts", "placement");
    }
    if (data.manual.length) metric("Manual belt issues", "manual", "manual");
    findings.replaceChildren(summary);
    if (current === "normal") return;
    const routing = current === "logistics" || current === "connectivity";
    if (routing && !routed) {
      findings.append(el("p", {}, "Unknown · Generate Belt Routes for this plan and tier."));
      return;
    }
    const rows = current === "manual" ? data.manual : current === "logistics" ? links : current === "placement" ? conflicts : all;
    const note = current === "manual" ? "Connection follows tiles and directions. Rates are planned loads, delivery is unverified." : routing ? "Internal links only · delivery unverified." : current === "production"
      ? "Modeled rates before routing · counts cover placed districts." : "Current sites and rejected placement.";
    findings.append(el("div", { className: "key" }, keys[current].map(s => el("span", { style: style(s) }, s))),
      el("p", { className: "dim" }, note));
    if (!rows.length) {
      findings.append(el("p", {}, current === "manual" ? "No manual belts. Use Draw belts on the map." : current === "placement" ? "No placement conflicts." : "No internal links or districts to show."));
      return;
    }
    const status = r => (r.status ?? r[current]) + (r.placed === false ? " · no site" : "");
    const list = el("select", { "aria-label": "Locate diagnostic", onchange: e => locate(rows[e.target.value]) },
      el("option", { disabled: true, selected: !focused }, "Locate on map…"),
      rows.map((r, i) => el("option", { value: String(i), selected: focused === r }, `${status(r)} · ${name(r)}`)));
    findings.append(el("div", { className: "focus" }, list,
      el("button", { onclick: () => locate(rows[(rows.indexOf(focused) + 1) % rows.length]) }, "Next")));
    if (focused) findings.append(el("div", { className: "finding", style: style(focused.status ?? focused[current]) },
      el("p", {}, status(focused) + " · " + name(focused)), details(focused, current, data.tier).map(t => el("p", {}, t))));
  }

  function switchMode() {
    focused = mode() === "manual" ? data?.manual.find(r => r.id === state.selected) : ["production", "connectivity"].includes(mode()) ? data?.nodes.get(state.selected) : null;
    if (mode() === "placement") focused = data?.rejected ?? data?.conflicts.find(c => c.id === state.selected) ?? data?.conflicts[0];
    render();
    draw();
  }
  picker.onchange = switchMode;
  return {
    update(proposal, rejected, manual) {
      const plan = state.plan, planned = plan?.districts && plan.instances;
      panel.hidden = (!planned && !manual.length) || state.demoMode;
      if (panel.hidden) { data = null; return; }
      if (data && plan === previousPlan && proposal === previousProposal && rejected === data.rejected && manual === data.manual) return;
      previousPlan = plan;
      previousProposal = proposal;
      data = planned ? diagnose(plan, proposal, rejected)
        : { nodes: new Map(), links: [], conflicts: [], health: {}, groups: {}, routed: false };
      data.manual = manual;
      data.groups.manual = manual.filter(r => !["Connected", "Unverified"].includes(r.status));
      data.health.manual = data.groups.manual.length;
      switchMode();
    },
    production(id) {
      const node = data?.nodes.get(id);
      return node ? details(node, "production").map(text => el("p", { className: "dim" }, text)) : [];
    },
    selected() {
      if (!data) return;
      switchMode();
    },
    routeAt(point) {
      if (!data || mode() !== "logistics") return false;
      const radius = Math.max(.5, 2 / state.view.scale);
      const row = data.links.find(r => r.routes.some(route => route.path.some(t =>
        Math.abs(point.x - t.x - .5) <= radius && Math.abs(point.y - t.y - .5) <= radius)));
      if (row) locate(row);
      return !!row;
    },
    paint(showBelts) {
      if (data && mode() !== "normal")
        paint(canvas.getContext("2d"), state.view, data, mode(), focused, showBelts, state.layers.has("districts"));
    },
  };
}

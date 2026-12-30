// The planning form. Values stay as typed text until buildRequest checks them.
import { el } from "./dom.mjs";
import { activeDestinations, buildRequest, chain, defaultForm, itemName, MACHINES, RAW, RECIPES } from "./request.mjs";

export function createControls(root, { onChange, onSubmit, onPick }) {
  const form = defaultForm(), body = el("div"), mapPanel = el("div");
  const button = el("button", { className: "primary", type: "submit" }), hint = el("p", { className: "dim" });
  let showErrors = false, capacityOpen = false, picking = null, canMark = false;
  root.append(mapPanel, body, el("div", { id: "submit-row" }, button, hint));
  root.addEventListener("submit", (event) => { event.preventDefault(); onSubmit(); });

  const changed = () => { mark(); onChange(); };
  const input = (field, value, set, label, props = {}) => el("input", {
    type: "text", inputMode: "decimal", autocomplete: "off", value: value ?? "", "data-field": field, "aria-label": label, ...props,
    oninput: (event) => { set(event.target.value); changed(); },
  });
  const select = (field, options, value, set, label) => el("select", {
    "data-field": field, "aria-label": label, onchange: (event) => { set(event.target.value); render(); changed(); },
  }, options.map((o) => (Array.isArray(o)
    ? el("optgroup", { label: o[0] }, o[1].map((id) => el("option", { value: id, selected: id === value }, itemName(id))))
    : el("option", { value: o, selected: o === value }, itemName(o)))));

  const groups = Object.entries(Object.groupBy
    ? Object.groupBy(Object.keys(RECIPES), (id) => RECIPES[id].group)
    : Object.keys(RECIPES).reduce((all, id) => ({ ...all, [RECIPES[id].group]: [...(all[RECIPES[id].group] ?? []), id] }), {}));

  /** Where a product goes: mark it on the map, move it, or clear it back to automatic. */
  function destination({ item }, i) {
    const mark = form.destinations[item], name = itemName(item);
    const button = (text, label, onclick, props = {}) => el("button", { type: "button", className: "small", "aria-label": label, onclick, ...props }, text);
    if (picking === item) {
      return el("div", { className: "deliver picking" }, el("span", {}, "Click the map to place it"),
        button("Cancel", `Cancel marking ${name}`, () => onPick(null), { "data-field": `destination.${i}` }));
    }
    const start = { "data-field": `destination.${i}`, disabled: !canMark };
    return el("div", { className: `deliver ${mark ? "marked" : ""}` },
      el("span", {}, mark ? `Deliver to ${mark.x}, ${mark.y}` : "Deliver to: not marked"),
      mark ? [button("Move", `Move the ${name} destination`, () => onPick(item), start),
        button("Clear", `Clear the ${name} destination`, () => setDestination(item, null))]
        : button("Mark on map", `Mark where ${name} is delivered`, () => onPick(item), start));
  }

  function setDestination(item, mark) {
    if (mark) form.destinations[item] = mark; else delete form.destinations[item];
    render();
    body.querySelector(`[data-field="destination.${form.targets.findIndex((t) => t.item === item)}"]`)?.focus();
    changed();
  }

  function targets() {
    return [
      el("h2", {}, "Production targets"),
      el("p", { className: "dim" }, "Items per minute. Mark where you want each product delivered, or leave it unmarked to build by its ore."),
      form.targets.map((t, i) => [el("div", { className: "row target" },
        select(`targets.${i}.item`, groups, t.item, (v) => { t.item = v; }, `Target ${i + 1} product`),
        input(`targets.${i}`, t.rate, (v) => { t.rate = v; }, `${itemName(t.item)} per minute`),
        el("button", {
          type: "button", "aria-label": `Remove ${itemName(t.item)}`,
          onclick: () => { form.targets.splice(i, 1); render(); changed(); },
        }, "×")), destination(t, i)]),
      el("button", {
        type: "button", "data-field": "targets", disabled: form.targets.length === Object.keys(RECIPES).length,
        onclick: () => {
          const free = Object.keys(RECIPES).find((id) => !form.targets.some((t) => t.item === id));
          form.targets.push({ item: free, rate: "30" });
          render();
          changed();
        },
      }, "Add target"),
    ];
  }

  const row = (label, control) => el("label", { className: "row field" }, label, control);

  function capacity() {
    const used = chain(form.targets.map((t) => t.item));
    const cell = (map, prefix, id, label) => el("td", {}, input(`${prefix}.${id}`, map[id], (v) => { map[id] = v; }, `${itemName(id)} ${label}`));
    return el("details", { open: capacityOpen, ontoggle: (e) => { capacityOpen = e.target.open; }, id: "capacity" },
      el("summary", {}, "Installed and committed capacity"),
      el("p", { className: "dim" }, "Items per minute. Idle capacity is installed minus committed. The cap limits new machines. Dimmed products are not used by these targets."),
      el("table", {},
        el("colgroup", {}, el("col", { className: "wide" }), el("col"), el("col"), el("col")),
        el("thead", {}, el("tr", {}, ["Product", "Installed", "Committed", "Cap"].map((t, i) => el("th", { className: i ? "num" : "" }, t)))),
        el("tbody", {}, Object.keys(RECIPES).map((id) => el("tr", { className: used.has(id) ? "" : "unused" },
          el("td", {}, itemName(id)), cell(form.installed, "installed", id, "installed per minute"),
          cell(form.committed, "committed", id, "committed per minute"), cell(form.caps, "caps", id, "new machine cap"))))));
  }

  function render() {
    const focused = document.activeElement?.dataset?.field;
    body.replaceChildren(...[
      targets(),
      el("h2", {}, "Machines"),
      row("Crafting", select("machines.crafting", MACHINES.crafting, form.machines.crafting, (v) => { form.machines.crafting = v; }, "Crafting machine")),
      row("Smelting", select("machines.smelting", MACHINES.smelting, form.machines.smelting, (v) => { form.machines.smelting = v; }, "Smelting machine")),
      el("h2", {}, "Limits and growth"),
      RAW.map((ore) => row(`${itemName(ore)} /min`, input(`raw.${ore}`, form.raw[ore], (v) => { form.raw[ore] = v; }, `${itemName(ore)} limit per minute`))),
      row("Headroom %", input("headroom", form.headroom, (v) => { form.headroom = v; }, "Expansion headroom percent")),
      capacity(),
      el("label", { className: "check" }, el("input", {
        type: "checkbox", checked: form.allowCliffRemoval, onchange: (e) => { form.allowCliffRemoval = e.target.checked; changed(); },
      }), "Allow cliff removal"),
    ].flat(3));
    if (focused) body.querySelector(`[data-field="${focused}"]`)?.focus();
    mark();
  }

  /** Show problems beside their fields, but only after the first attempt to submit. */
  function mark() {
    body.querySelectorAll(".error").forEach((n) => n.remove());
    body.querySelectorAll("[aria-invalid]").forEach((n) => n.removeAttribute("aria-invalid"));
    if (!showErrors) return;
    for (const { field, message } of buildRequest(form).errors) {
      const node = body.querySelector(`[data-field="${field}"]`), line = node.closest("tr, .row") ?? node;
      node.setAttribute("aria-invalid", "true");
      const note = el("p", { className: "error" }, message);
      if (line.tagName === "TR") line.after(el("tr", { className: "error" }, el("td", { colSpan: 4 }, message)));
      else line.after(note);
    }
  }

  render();
  return {
    mapPanel,
    snapshot: () => structuredClone(form),
    restore(saved) { Object.assign(form, structuredClone(saved)); showErrors = false; render(); },
    options: () => ({ allow_cliff_removal: form.allowCliffRemoval, destinations: activeDestinations(form) }),
    destinations: () => activeDestinations(form),
    setDestination,
    hasTarget: (item) => form.targets.some((t) => t.item === item),
    clearDestinations() { form.destinations = {}; render(); },
    /** Shows which product is being marked. Marking needs a real map. */
    setMarking(next) {
      if (next.picking === picking && next.canMark === canMark) return;
      ({ picking, canMark } = next);
      render();
    },
    build: () => buildRequest(form),
    /** Returns the request, or null after pointing out the first problem. */
    check() {
      const { request, errors } = buildRequest(form);
      showErrors = errors.length > 0;
      if (errors.some((e) => /^(installed|committed|caps)\./.test(e.field))) body.querySelector("#capacity").open = true;
      mark();
      if (errors.length) body.querySelector(`[data-field="${errors[0].field}"]`).focus();
      return request;
    },
    setButton({ label, disabled, note }) {
      button.textContent = label;
      button.disabled = disabled;
      hint.textContent = note;
    },
  };
}

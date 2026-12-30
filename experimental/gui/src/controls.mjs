// The planning form. Values stay as typed text until buildRequest checks them.
import { el } from "./dom.mjs";
import { activeDestinations, buildRequest, chain, defaultForm, itemName, MACHINES, PRESETS, productId, RAW, RECIPES, targetRows } from "./request.mjs";

export function createControls(root, { onChange, onSubmit, onPick }) {
  const form = defaultForm(), body = el("div"), mapPanel = el("div");
  const button = el("button", { className: "primary", type: "submit" }), hint = el("p", { className: "dim" });
  let showErrors = false, picking = null, canMark = false;
  let recipes = RECIPES, machines = MACHINES, raw = RAW;
  const open = new Set();
  const section = (id, title, ...content) => el("details", {
    id, open: open.has(id), ontoggle: (e) => {
      if (e.target.isConnected) e.target.open ? open.add(id) : open.delete(id);
    },
  }, el("summary", {}, title), ...content);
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

  function setCatalog(catalog) {
    recipes = Object.fromEntries(Object.entries(catalog.products).map(([id, row]) =>
      [id, { group: itemName(row.category), ingredients: Object.keys(row.ingredients) }]));
    machines = catalog.machines;
    raw = catalog.raw;
    Object.assign(form, defaultForm(catalog.defaults));
    if (!form.targets.every((t) => Object.hasOwn(recipes, t.item)))
      form.targets = [{ item: Object.keys(recipes)[0], rate: "60" }];
    render();
  }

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
      el("span", {}, mark ? `Deliver to ${mark.x}, ${mark.y}` : "Automatic site"),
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
    const ids = Object.keys(recipes);
    const groups = Object.entries(Object.groupBy(ids, (id) => recipes[id].group));
    const unknown = form.targets.map((t) => t.item).filter((id) => !ids.includes(id));
    if (unknown.length) groups.push(["Outside catalog", unknown]);
    return [
      el("h2", {}, "02   Production goals"),
      el("div", { className: "presets" }, Object.entries(PRESETS).filter(([, rates]) =>
        Object.keys(rates).every((id) => ids.includes(id))).map(([name, rates]) =>
        el("button", { type: "button", onclick: () => {
          form.targets = targetRows(rates);
          form.basis = "net";
          render(); changed();
        } }, name))),
      el("div", { className: "basis" }, ["net", "gross"].map((basis) =>
        el("button", { type: "button", "aria-pressed": String(form.basis === basis),
          onclick: () => { form.basis = basis; render(); changed(); } }, itemName(basis) + " / min"))),
      el("p", { className: "dim" }, form.basis === "net" ? "Output left after the factory feeds itself." : "Total output including internal use."),
      form.targets.map((t, i) => [el("div", { className: "row target" },
        select(`targets.${i}.item`, groups, t.item, (v) => { t.item = v; }, `Target ${i + 1} product`),
        input(`targets.${i}`, t.rate, (v) => { t.rate = v; }, `${itemName(t.item)} per minute`),
        el("button", {
          type: "button", "aria-label": `Remove ${itemName(t.item)}`,
          onclick: () => { form.targets.splice(i, 1); render(); changed(); },
        }, "×")), destination(t, i)]),
      el("div", { className: "add" }, el("button", {
        type: "button", "data-field": "targets", disabled: ids.every((id) => form.targets.some((t) => t.item === id)),
        onclick: () => {
          const item = ids.find((id) => !form.targets.some((t) => t.item === id));
          form.targets.push({ item, rate: "30" });
          render(); changed();
          body.querySelector(`[data-field="targets.${form.targets.length - 1}.item"]`).focus();
        },
      }, "+ Add target"), el("button", { type: "button", className: "link", onclick: () => {
        const item = prompt("Check an item outside the catalog. Enter its product ID, for example plastic-bar.")?.trim();
        if (!item) return;
        if (!productId(item)) return alert("Use a lowercase product ID. Preview-only recipes cannot be targeted.");
        form.targets.push({ item, rate: "30" });
        render(); changed();
      } }, "Check item ID")),
    ];
  }

  const row = (label, control) => el("label", { className: "row field" }, label, control);

  function capacity() {
    const used = chain(form.targets.map((t) => t.item), recipes);
    const cell = (key, id, label) => el("label", {}, label,
      input(`${key}.${id}`, form[key][id], (v) => { form[key][id] = v; }, `${itemName(id)} ${label}`, { placeholder: "—" }));
    return section("capacity", "Existing supply & capacity",
      el("p", { className: "dim" }, "Supply is finished output. Idle capacity is installed minus committed and still needs inputs. Enter rates per minute. The cap counts new machines."),
      Object.keys(recipes).sort((a, b) => Number(used.has(b)) - Number(used.has(a))).map((id) =>
        el("div", { className: "capacity-item" }, el("strong", {}, itemName(id)),
          el("div", {}, cell("supply", id, "Supply"), cell("installed", id, "Installed"),
            cell("committed", id, "Committed"), cell("caps", id, "Cap")))));
  }

  function render() {
    const focused = document.activeElement?.dataset?.field;
    body.replaceChildren(...[
      targets(),
      el("h2", {}, "03   Factory settings"),
      capacity(),
      section("equipment", "Machines & growth",
        row("Crafting", select("machines.crafting", machines.crafting, form.machines.crafting, (v) => { form.machines.crafting = v; }, "Crafting machine")),
        row("Smelting", select("machines.smelting", machines.smelting, form.machines.smelting, (v) => { form.machines.smelting = v; }, "Smelting machine")),
        row("Headroom %", input("headroom", form.headroom, (v) => { form.headroom = v; }, "Expansion headroom percent"))),
      section("limits", "Ore limits & terrain",
        el("p", { className: "dim" }, "Blank ore limits assume unrestricted supply."),
        raw.map((ore) => row(`${itemName(ore)} /min`, input(`raw.${ore}`, form.raw[ore], (v) => { form.raw[ore] = v; }, `${itemName(ore)} limit per minute`))),
        el("label", { className: "check" }, el("input", {
          type: "checkbox", checked: form.allowCliffRemoval, onchange: (e) => { form.allowCliffRemoval = e.target.checked; changed(); },
        }), "Allow cliff removal")),
    ].flat(3));
    if (focused) body.querySelector(`[data-field="${CSS.escape(focused)}"]`)?.focus();
    mark();
  }

  /** Show problems beside their fields, but only after the first attempt to submit. */
  function mark() {
    body.querySelectorAll(".error").forEach((n) => n.remove());
    body.querySelectorAll("[aria-invalid]").forEach((n) => n.removeAttribute("aria-invalid"));
    if (!showErrors) return;
    for (const { field, message } of buildRequest(form).errors) {
      const node = body.querySelector(`[data-field="${CSS.escape(field)}"]`), line = node.closest(".capacity-item, .row") ?? node;
      const section = node.closest("details");
      if (section) section.open = true;
      node.setAttribute("aria-invalid", "true");
      const note = el("p", { className: "error" }, message);
      line.after(note);
    }
  }

  render();
  return {
    mapPanel, body, setCatalog,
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

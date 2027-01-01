import { el } from "./dom.mjs";
import { createPreview } from "./library-preview.mjs";

const pageSize = 50;
const fields = { entity_count: "Entities", width: "Width", height: "Height" };
const dimensions = (e) => `${e.width} × ${e.height}`;
const pathText = (e) => [e.source, ...e.path].join("  ›  ");
const fmt = (n) => n.toLocaleString("en-US");
const action = (text, onclick) => el("button", { onclick }, text);

export function indexEntries(entries) {
  const groups = new Map();
  for (const e of entries) {
    if (!groups.has(e.id)) groups.set(e.id, []);
    const search = [e.name, e.description, ...Object.keys(e.entity_types)].join(" ").toLowerCase();
    groups.get(e.id).push({ ...e, search });
  }
  return groups;
}

export function matches(groups, filters) {
  const query = filters.query.trim().toLowerCase(), book = JSON.parse(filters.book || "[]");
  const results = [];
  for (const copies of groups.values()) {
    if (filters.status === "duplicates" && copies.length < 2) continue;
    const entry = copies.find((e) =>
      (!filters.source || filters.source === e.source) &&
      book.every((label, i) => e.path[i] === label) &&
      (!filters.status || filters.status === "duplicates" || filters.status === e.status) &&
      Object.keys(fields).every((k) => (!filters[k+"Min"] || e[k] >= Number(filters[k+"Min"])) &&
        (!filters[k+"Max"] || e[k] <= Number(filters[k+"Max"]))) &&
      e.search.includes(query));
    if (entry) results.push(entry);
  }
  return results;
}

function inventory(title, counts) {
  const rows = Object.entries(counts).sort((a, b) => b[1]-a[1]);
  return rows.length ? el("section", {}, el("h3", {}, title), rows.map(([name, n]) =>
    el("div", { className: "lib-row" }, el("span", {}, name), el("b", {}, fmt(n))))) : null;
}

function details(e, copies, select, save, place) {
  const version = e.version ? [48, 32, 16].map((bits) => Math.floor(e.version / 2**bits) % 65536).join(".") : "Unknown";
  const source = el("select", { "aria-label": "Original copy", onchange: () => select(copies[source.selectedIndex]) },
    copies.map((c, i) => el("option", { selected: c.ref === e.ref }, `${i+1} · ${c.name} · ${pathText(c)}`)));
  return [
    el("section", {}, el("div", { className: "lib-actions" }, place), el("p", { id: "lib-place-note", className: "dim" })),
    el("section", {}, el("h3", {}, "Original blueprint"),
      copies.length > 1 && el("label", {}, `${copies.length} source copies`, source),
      el("div", { className: "lib-actions" }, action("Copy string", () => save(e, true)), action("Export .txt", () => save(e))),
      el("p", { className: "dim" }, "Factorio ", version, " · ", fmt(e.tile_count), " floor tiles"),
      el("details", {}, el("summary", {}, "Catalog ID"), el("code", {}, e.id)),
      e.description && el("p", { className: "lib-description" }, e.description)),
    el("section", {}, el("h3", {}, "Geometry"),
      el("strong", { className: e.confidence }, e.confidence === "verified" ? "Verified tile dimensions" : "Estimated bounds"),
      el("p", { className: "dim" }, "Footprints only · Buildability untested"),
      e.warnings.map((warning) => el("p", { className: "lib-warning" }, warning)),
      el("p", { className: "lib-key" }, el("i"), "Basic footprint", el("i"), "Unknown")),
    inventory("Entities", e.entity_types), inventory("Recipes", e.recipes),
  ].filter(Boolean);
}

/** `map.blocked()` says why nothing can be placed now, or null. `map.place(entry, layout)` takes over from there. */
export function setupLibrary(api, map) {
  const $ = (name) => document.getElementById("lib-" + name);
  const dialog = document.getElementById("library"), filters = $("filters"), paste = $("input");
  const { source, book } = filters.elements;
  const preview = createPreview($("canvas"), $("tools"), $("hover"), $("scale"));
  let entries = [], groups = new Map(), results = [], page = 0, request, importing = false;

  function report(...content) {
    $("report").hidden = !content.length;
    $("report").replaceChildren(el("div", {}, ...content), action("Dismiss", () => report()));
  }
  async function save(e, copy) {
    try {
      const { text } = await api.blueprint(e, "export");
      if (copy) {
        await navigator.clipboard.writeText(text);
        report("Blueprint string copied.");
      } else {
        const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
        el("a", { href: url, download: e.name.replace(/[^\w -]/g, "_").slice(0, 90) + ".txt" }).click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
    } catch (error) { report(error.message); }
  }

  async function select(e) {
    request?.abort();
    preview();
    $("heading").replaceChildren();
    $("info").replaceChildren();
    $("info").scrollTop = 0;
    for (const button of $("list").children) button.setAttribute("aria-pressed", String(button.dataset.id === e?.id));
    if (!e) {
      $("message").textContent = groups.size ? "No blueprints match these filters." : "Import a file or paste a blueprint to start.";
      return;
    }
    $("heading").append(el("p", { className: "dim", title: pathText(e) }, pathText(e)),
      el("h2", {}, e.name), el("p", {}, `${fmt(e.entity_count)} entities  ·  ${dimensions(e)} tiles`));
    const place = el("button", { className: "primary", disabled: true, "aria-describedby": "lib-place-note" }, "Place on map");
    $("info").append(...details(e, groups.get(e.id), select, save, place));
    $("message").textContent = "Loading preview…";
    const job = request = new AbortController();
    try {
      const layout = await api.blueprint(e, "layout", job.signal);
      if (job.signal.aborted) return;
      $("message").textContent = e.width ? "" : "No entities or tiles.";
      if (!e.width) return;
      preview(e, layout);
      const why = map.blocked();
      place.disabled = Boolean(why);
      $("place-note").textContent = why ?? "It reserves space. A supported blueprint also counts toward production once you generate or replan.";
      place.onclick = () => {
        dialog.close();
        map.place(e, layout);
      };
    } catch (error) {
      if (!job.signal.aborted) $("message").textContent = error.message;
    }
  }

  function showPage(number) {
    page = number;
    const rows = results.slice(page*pageSize, (page+1)*pageSize);
    $("list").replaceChildren(...rows.map((e) => {
      const n = groups.get(e.id).length;
      return el("button", { "data-id": e.id, title: e.name, onclick: () => select(e) },
        el("strong", {}, e.name), el("span", {}, fmt(e.entity_count), " entities · ", dimensions(e)),
        n > 1 && el("em", {}, `×${n} copies`),
        e.status === "warning" && el("b", { title: "Import warnings" }, "⚠"));
    }));
    $("list").scrollTop = 0;
    $("pages").hidden = results.length <= pageSize;
    $("pages").querySelector("span").textContent = `${page+1} of ${Math.ceil(results.length/pageSize)}`;
    $("back").disabled = !page;
    $("next").disabled = (page+1)*pageSize >= results.length;
    select(rows[0]);
  }
  function filter() {
    results = matches(groups, Object.fromEntries(new FormData(filters)));
    $("results").textContent = fmt(results.length) + " results";
    showPage(0);
  }
  function books() {
    const paths = new Set();
    for (const e of entries) {
      if (source.value && e.source !== source.value) continue;
      e.path.forEach((_, i) => paths.add(JSON.stringify(e.path.slice(0, i+1))));
    }
    book.replaceChildren(new Option("All books", ""), ...Array.from(paths, (key) =>
      new Option(JSON.parse(key).join("  ›  "), key)));
  }
  function reset() {
    filters.reset();
    books();
    filter();
  }
  async function load() {
    entries = await api.blueprints();
    groups = indexEntries(entries);
    const sources = [...new Set(entries.map((e) => e.source))];
    $("count").textContent = `${fmt(groups.size)} unique · ${fmt(entries.length)} originals`;
    source.replaceChildren(new Option("All libraries", ""), ...sources.map((s) => new Option(s, s)));
    reset();
  }

  async function ingest(files) {
    if (importing) return;
    importing = true;
    $("file").disabled = $("paste").disabled = true;
    paste.hidden = true;
    const summaries = [];
    for (const [i, file] of files.entries()) {
      report(el("progress"), ` Importing ${i+1} of ${files.length} · ${file.name}`);
      try {
        const r = await api.importBlueprints(file.name, await file.text());
        const summary = `${file.name} · ${r.imported} imported · ${r.added} new · ${r.duplicates} duplicates · ${r.unsupported} unsupported · ${r.failed} failed · ${r.seconds} s`;
        summaries.push(r.diagnostics.length ? el("details", {}, el("summary", {}, summary),
          r.diagnostics.map((d) => el("p", {}, [...d.path, d.slots.join(".")].join(" › "), " · ", d.message))) :
          el("p", {}, summary));
        paste.querySelector("textarea").value = "";
      } catch (error) { summaries.push(el("p", { className: "lib-warning" }, file.name, " · ", error.message)); }
    }
    try { await load(); } catch (error) { summaries.push(error.message); }
    report(...summaries);
    importing = false;
    $("file").disabled = $("paste").disabled = false;
  }

  for (const [k, label] of Object.entries(fields)) {
    $("ranges").append(el("span", {}, label), ...["Min", "Max"].map((bound) =>
      el("input", { type: "number", min: "0", step: "any", name: k+bound, placeholder: bound, "aria-label": label+" "+bound })));
  }
  $("back").onclick = () => showPage(page-1);
  $("next").onclick = () => showPage(page+1);
  $("clear").onclick = reset;
  filters.onsubmit = (event) => event.preventDefault();
  filters.oninput = (event) => {
    if (event.target === source) books();
    filter();
  };
  $("paste").onclick = () => { paste.hidden = false; paste.querySelector("textarea").focus(); };
  paste.querySelector("button[type=button]").onclick = () => { paste.hidden = true; };
  paste.onsubmit = (event) => {
    event.preventDefault();
    const text = paste.querySelector("textarea").value;
    ingest([{ name: paste.querySelector("input").value.trim(), text: () => text }]);
  };
  $("file").onclick = () => {
    const input = el("input", { type: "file", multiple: true, onchange: () => ingest([...input.files]) });
    input.click();
  };
  dialog.onkeydown = (event) => event.stopPropagation();
  dialog.onclose = () => { request?.abort(); preview(); };
  $("close").onclick = () => dialog.close();
  document.getElementById("open-library").onclick = async () => {
    dialog.showModal();
    if (!importing) {
      try { await load(); } catch (error) { report(error.message); }
    }
  };
}

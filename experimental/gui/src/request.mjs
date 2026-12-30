// Offline demo defaults and v0.1 migration. The live workspace uses /api/catalog.
import { compareRates, parseRate, percentToRate, rateText, toNumber } from "./rational.mjs";

export const RAW = ["iron-ore", "copper-ore"];
export const MACHINES = {
  crafting: ["assembling-machine-1", "assembling-machine-2", "assembling-machine-3"],
  smelting: ["stone-furnace", "steel-furnace", "electric-furnace"],
};
const recipe = (group, ...ingredients) => ({ group, ingredients });
export const RECIPES = {
  "automation-science-pack": recipe("Science", "copper-plate", "iron-gear-wheel"),
  "logistic-science-pack": recipe("Science", "inserter", "transport-belt"),
  "iron-gear-wheel": recipe("Manufacturing", "iron-plate"),
  "copper-cable": recipe("Manufacturing", "copper-plate"),
  "electronic-circuit": recipe("Manufacturing", "iron-plate", "copper-cable"),
  "transport-belt": recipe("Manufacturing", "iron-plate", "iron-gear-wheel"),
  "inserter": recipe("Manufacturing", "electronic-circuit", "iron-gear-wheel", "iron-plate"),
  "assembling-machine-1": recipe("Manufacturing", "electronic-circuit", "iron-gear-wheel", "iron-plate"),
  "assembling-machine-2": recipe("Manufacturing", "steel-plate", "electronic-circuit", "iron-gear-wheel", "assembling-machine-1"),
  "iron-plate": recipe("Smelting", "iron-ore"),
  "copper-plate": recipe("Smelting", "copper-ore"),
  "steel-plate": recipe("Smelting", "iron-plate"),
};

export const itemName = (id) => id.replaceAll("-", " ").replace(/^./, (c) => c.toUpperCase());

/** Every item needed to make the targets, including the targets and ore. */
export function chain(targets, recipes = RECIPES) {
  const found = new Set(), todo = [...targets];
  while (todo.length) {
    const item = todo.pop();
    if (found.has(item)) continue;
    found.add(item);
    todo.push(...(recipes[item]?.ingredients ?? []));
  }
  return found;
}

export const PRESETS = {
  "Plates + circuits": { "iron-plate": 1800, "electronic-circuit": 900 },
  "Starter science": { "automation-science-pack": 60, "logistic-science-pack": 60 },
  "Steel": { "steel-plate": 180 },
};
export const targetRows = (rates) => Object.entries(rates).map(([item, rate]) => ({ item, rate: String(rate) }));
export const defaultForm = (defaults) => ({
  targets: targetRows(PRESETS["Plates + circuits"]),
  machines: { ...defaults?.machines ?? { crafting: "assembling-machine-2", smelting: "stone-furnace" } },
  basis: defaults?.target_basis ?? "net", headroom: String(100 * toNumber(defaults?.headroom ?? 0)),
  supply: {}, installed: {}, committed: {}, caps: {}, raw: {},
  allowCliffRemoval: false, destinations: {},
});

// Allow an explicit off-catalog ID to get the engine's unsupported-product explanation.
export const productId = (id) => typeof id === "string" && /^[a-z][a-z0-9-]{0,79}$/.test(id)
  && !["constructor", "advanced-circuit", "processing-unit"].includes(id);

export const activeDestinations = ({ targets, destinations }) =>
  Object.fromEntries(targets.filter((t) => destinations[t.item]).map((t) => [t.item, destinations[t.item]]));

const NOT_A_RATE = "Enter a number or fraction, such as 60, 7.5 or 15/2";
const filled = (map) => Object.entries(map).filter(([, value]) => value.trim() !== "");

/** Returns {request, errors}. The request is null if anything is wrong. */
export function buildRequest(form) {
  const errors = [], fail = (field, message) => errors.push({ field, message });
  const rates = (map, prefix) => Object.fromEntries(filled(map).map(([item, value]) => {
    const rate = parseRate(value);
    if (!rate) fail(`${prefix}.${item}`, NOT_A_RATE);
    return [item, rate];
  }));

  const targets = {};
  if (!form.targets.length) fail("targets", "Add at least one production target");
  form.targets.forEach(({ item, rate }, i) => {
    const value = parseRate(rate);
    if (item in targets) fail(`targets.${i}`, `${itemName(item)} is already a target`);
    else if (!value) fail(`targets.${i}`, NOT_A_RATE);
    targets[item] = value;
  });

  const headroom = percentToRate(form.headroom);
  if (headroom === null) fail("headroom", "Enter a percentage, such as 25");

  const installed = rates(form.installed, "installed"), committed = rates(form.committed, "committed");
  for (const [item, used] of Object.entries(committed)) {
    if (used && installed[item] !== null && compareRates(used, installed[item] ?? { n: 0n, d: 1n }) > 0) {
      fail(`committed.${item}`, "Committed is more than installed");
    }
  }

  const caps = {};
  for (const [item, value] of filled(form.caps)) {
    if (/^\d{1,9}$/.test(value.trim())) caps[item] = Number(value);
    else fail(`caps.${item}`, "Enter a whole number of machines");
  }

  const raw = rates(form.raw, "raw"), supply = rates(form.supply, "supply");

  if (errors.length) return { request: null, errors };
  const text = (map) => Object.fromEntries(Object.entries(map).map(([item, rate]) => [item, rateText(rate)]));
  return {
    errors,
    request: {
      targets: text(targets), target_basis: form.basis, existing_supply: text(supply),
      machines: { ...form.machines }, headroom, installed: text(installed),
      committed: text(committed), raw_limits: text(raw), machine_caps: caps,
    },
  };
}

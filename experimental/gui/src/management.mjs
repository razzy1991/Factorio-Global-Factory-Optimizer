import { parseRate, rateText } from "./rational.mjs";

export function addOperation(product, value, catalog) {
  if (!Object.hasOwn(catalog.products, product)) throw Error("Choose a supported product.");
  const rate = parseRate(value);
  if (!rate || rate.n <= 0n) throw Error("Enter a positive output rate in items/min.");
  return { action: "add", product, rate: rateText(rate) };
}

export function removalBlock(plan, decisions, id) {
  const state = plan.management?.state;
  if (decisions.locked.includes(id)) return "Unlock this district before removing it.";
  if (state?.guards.includes(id) || plan.districts?.districts.some((d) => d.id === id && d.protected))
    return "This site is held as locked, built or protected.";
  if (decisions.manual.includes(id) || (Object.hasOwn(state?.options.fixed ?? {}, id) && !decisions.released?.includes(id)))
    return "Reposition this district to release its fixed site before removing it.";
  if (Object.hasOwn(decisions.ore, id) || Object.hasOwn(state?.options.ore ?? {}, id))
    return "Choose an automatic ore source before removing this district.";
  return null;
}

export const guarded = (plan, id) => plan.management?.state.guards.includes(id) ?? false;

export function managementRequest(state, operation, released = [], reposition) {
  return { ...(state && { state }), ...(operation && { operation }),
    ...(released.length && { release_fixed: released }), ...(reposition && { reposition: [reposition] }) };
}

/**
 * The backend adds each request's reserved areas to its state for good. Blueprints can move and are
 * sent every time, so the state keeps only the areas it had `before`.
 */
export function ownReserved(plan, before = []) {
  if (!plan.management) return plan;
  const { state } = plan.management;
  return { ...plan, management: { ...plan.management, state: { ...state, options: { ...state.options, reserved: before } } } };
}

export function addedDistrict(before, after) {
  const known = new Set(before.instances.map((i) => i.id));
  return after.instances.find((i) => i.explicit && !known.has(i.id))?.id;
}

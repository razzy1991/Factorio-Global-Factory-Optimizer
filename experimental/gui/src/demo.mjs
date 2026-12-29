// Demo mode. Fixed fixtures go through the normal API client by way of a stand-in fetch.
// Nothing here runs unless the user turns demo mode on.
export const SCENARIOS = [
  { id: "complete", label: "Complete plan" },
  { id: "partial", label: "Partial plan" },
  { id: "infeasible", label: "Infeasible plan" },
  { id: "unreachable", label: "Backend unreachable" },
  { id: "error-400", label: "HTTP 400 error" },
  { id: "error-500", label: "HTTP 500 error" },
  { id: "malformed", label: "Malformed response" },
];
const PLANS = {
  complete: [200, "plan-complete.json"], partial: [200, "plan-partial.json"], infeasible: [422, "plan-infeasible.json"],
  malformed: [200, "plan-malformed.json"], "error-400": [400, "error-400.json"], "error-500": [500, "error-500.json"],
};

/** load(name) returns the text of a fixture file. */
export const demoFetch = (scenario, load) => async (url) => {
  if (url.endsWith("/api/health")) return new Response('{"_demo":true,"version":"0.1","status":"ok"}');
  if (url.endsWith("/api/map")) return new Response(await load("map-result.json"));
  if (scenario === "unreachable") throw new TypeError("Demo: backend unreachable");
  const [status, name] = PLANS[scenario];
  return new Response(await load(name), { status });
};

export const showsDemoData = ({ demoMode, map, plan, summary, error }) =>
  Boolean(demoMode || map?._demo || plan?._demo || summary?.demo || error?.demo);

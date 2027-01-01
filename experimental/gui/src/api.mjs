// The only file that talks to the backend. Contract: experimental/gfoe/API.md
import { SchemaError, validateCatalog, validateHealth, validateMap, validatePlan, validateReferences, validateRevisions } from "./schema.mjs";

export const API_BASE = "http://127.0.0.1:8765";
export const MAX_BYTES = 64 * 1024 * 1024;

/** kind: unreachable, http, malformed, too-large or cancelled. */
export class ApiError extends Error {
  name = "ApiError";
  constructor(kind, message, { status = null, code = null, field = null, demo = false } = {}) {
    super(message);
    Object.assign(this, { kind, status, code, field, demo });
  }
}

export function createApi({ base = API_BASE, fetch = globalThis.fetch.bind(globalThis) } = {}) {
  async function call(path, body, signal) {
    if (body !== undefined && new Blob([body]).size > MAX_BYTES) {
      throw new ApiError("too-large", "The request is over the backend's 64 MiB limit, so it was not sent.");
    }
    const init = body === undefined ? { signal } : { method: "POST", headers: { "Content-Type": "application/json" }, body, signal };
    try {
      const response = await fetch(base + path, init);
      return { status: response.status, ok: response.ok, text: await response.text() };
    } catch {
      if (signal?.aborted) throw new ApiError("cancelled", "Cancelled.");
      throw new ApiError("unreachable", `No answer from ${base}. The backend may not be running, or it may not accept requests from this page.`);
    }
  }

  function read({ status, ok, text }, validate, accept = () => false) {
    let data;
    try {
      data = JSON.parse(text);
    } catch {
      if (!ok) throw new ApiError("http", "The backend gave no error details.", { status });
      throw new ApiError("malformed", "The response is not valid JSON.", { status, field: "response" });
    }
    if (!ok && !accept(status, data)) {
      const { code, message } = data?.error ?? {};
      throw new ApiError("http", typeof message === "string" ? message : "The backend gave no error details.",
        { status, code: typeof code === "string" ? code : null, demo: data?._demo === true });
    }
    try {
      return validate(data, status);
    } catch (error) {
      if (!(error instanceof SchemaError)) throw error;
      throw new ApiError("malformed", error.message, { status, field: error.field, demo: data?._demo === true });
    }
  }

  return {
    base,
    blueprints: async () => read(await call("/api/blueprints"), (data) => data.entries),
    importBlueprints: async (source, text) =>
      read(await call("/api/blueprints", JSON.stringify({ source, text })), (data) => data),
    blueprint: async ({ id, ref }, action, signal) =>
      read(await call(`/api/blueprints/${id}/${ref}/${action}`, undefined, signal), action === "annotations" ? validateRevisions : (data) => data),
    catalog: async (signal) => read(await call("/api/catalog", undefined, signal), validateCatalog),
    references: async (signal) => read(await call("/api/layout-references", undefined, signal), validateReferences),
    health: async (signal) => read(await call("/api/health", undefined, signal), validateHealth),
    /** Takes the export's original text, so nothing is changed on the way. */
    map: async (mapText, signal) => read(await call("/api/map", mapText, signal), validateMap),
    plan: async ({ mapText, request, options, management, blueprints, signal }) => {
      const body = `{"map":${mapText},${JSON.stringify({ production_request: request, options, management, blueprints }).slice(1)}`;
      // HTTP 422 carries a full infeasible plan. Without one it is an ordinary error.
      return read(await call("/api/engine/plan", body, signal), (data, status) => {
        validatePlan(data);
        if (management && !data.management) throw new SchemaError("management", "is missing from a managed plan");
        if (blueprints && !(data.blueprints?.length === blueprints.length && blueprints.every((b) => data.blueprints.some((r) => r.id === b.id))))
          throw new SchemaError("blueprints", "must report every placed blueprint that was sent");
        if (status === 422 && data.status !== "infeasible") throw new SchemaError("status", `is ${data.status}, but the backend answered HTTP 422`);
        return data;
      }, (status, data) => status === 422 && data?.production !== undefined);
    },
  };
}

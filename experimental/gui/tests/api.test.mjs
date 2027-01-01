import test from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { createApi, MAX_BYTES } from "../src/api.mjs";

const fixture = (name) => readFileSync(new URL(`../fixtures/${name}.json`, import.meta.url), "utf8");

/** A real local HTTP server that always gives one answer. */
async function answering(status, body, run) {
  const seen = [];
  const server = createServer((req, res) => {
    let text = "";
    req.on("data", (c) => { text += c; }).on("end", () => {
      seen.push({ method: req.method, url: req.url, type: req.headers["content-type"], text });
      res.writeHead(status, { "Content-Type": "application/json" }).end(body);
    });
  });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  try {
    return await run(createApi({ base: `http://127.0.0.1:${server.address().port}` }), seen);
  } finally {
    server.closeAllConnections();
    await new Promise((done) => server.close(done));
  }
}
const failure = (promise) => promise.then(() => assert.fail("expected an error"), (e) => e);
const input = { mapText: '{"bounds":1.0}', request: { targets: { inserter: "5" } }, options: { allow_cliff_removal: true } };

test("health", () => answering(200, '{"version":"0.1","status":"ok"}', async (api, seen) => {
  assert.equal((await api.health()).status, "ok");
  assert.deepEqual([seen[0].method, seen[0].url], ["GET", "/api/health"]);
}));

test("saved revisions use the exact source copy and preserve server order and rates", async () => {
  const entry = { id: "a".repeat(64), ref: "b".repeat(64) };
  const rows = [
    { key: "c".repeat(64), usable: false, product: null, rate: null },
    { key: "d".repeat(64), usable: true, product: "iron-plate", rate: "75/2" },
  ];
  await answering(200, JSON.stringify(rows), async (api, seen) => {
    assert.deepEqual(await api.blueprint(entry, "annotations"), rows);
    assert.deepEqual([seen[0].method, seen[0].url], ["GET", `/api/blueprints/${entry.id}/${entry.ref}/annotations`]);
  });
  await answering(200, "[]", async (api) => assert.deepEqual(await api.blueprint(entry, "annotations"), []));
  await answering(200, JSON.stringify([{ ...rows[1], rate: null }]), async (api) => {
    assert.equal((await failure(api.blueprint(entry, "annotations"))).kind, "malformed");
  });
});

test("the map is sent as the original text", () => answering(200, fixture("map-result"), async (api, seen) => {
  assert.equal((await api.map('{ "bounds": 1.0 }')).bounds.min_x, -192);
  assert.deepEqual(seen[0], { method: "POST", url: "/api/map", type: "application/json", text: '{ "bounds": 1.0 }' });
}));

test("a plan request carries the three contract fields", () => answering(200, fixture("plan-partial"), async (api, seen) => {
  assert.equal((await api.plan(input)).status, "partial");
  assert.equal(seen[0].text, '{"map":{"bounds":1.0},"production_request":{"targets":{"inserter":"5"}},"options":{"allow_cliff_removal":true}}');
}));

test("HTTP 422 with a plan is an infeasible result, not a failure", () => answering(422, fixture("plan-infeasible"), async (api) => {
  const plan = await api.plan(input);
  assert.equal(plan.status, "infeasible");
  assert.equal(plan.error.code, "infeasible");
}));

test("HTTP 422 without a plan is an error with its code and message", () =>
  answering(422, '{"error":{"code":"infeasible","message":"No plan"}}', async (api) => {
    const e = await failure(api.plan(input));
    assert.deepEqual([e.kind, e.status, e.code, e.message], ["http", 422, "infeasible", "No plan"]);
  }));

test("HTTP 422 cannot claim a complete plan", () => answering(422, fixture("plan-complete"), async (api) => {
  const e = await failure(api.plan(input));
  assert.deepEqual([e.kind, e.field], ["malformed", "status"]);
}));

for (const [status, code] of [[400, "invalid_input"], [500, "internal_error"]]) {
  test(`HTTP ${status} keeps the backend's code and message`, () => answering(status, fixture(`error-${status}`), async (api) => {
    const e = await failure(api.plan(input));
    assert.deepEqual([e.kind, e.status, e.code], ["http", status, code]);
    assert.match(e.message, /^Demo error/);
  }));
}

test("an error page that is not JSON still reports the HTTP status", () => answering(502, "<html>", async (api) => {
  const e = await failure(api.map("{}"));
  assert.deepEqual([e.kind, e.status, e.code], ["http", 502, null]);
}));

test("a malformed success names the failing field", () => answering(200, fixture("plan-malformed"), async (api) => {
  const e = await failure(api.plan(input));
  assert.deepEqual([e.kind, e.field], ["malformed", "placements[0].width"]);
}));

test("a success that is not JSON is malformed", () => answering(200, "hello", async (api) => {
  assert.equal((await failure(api.health())).kind, "malformed");
}));

test("nothing listening is unreachable, with no substitute result", async () => {
  let base;
  await answering(200, "{}", async (_, __) => {});
  const server = createServer();
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  base = `http://127.0.0.1:${server.address().port}`;
  await new Promise((done) => server.close(done));
  const e = await failure(createApi({ base }).plan(input));
  assert.equal(e.kind, "unreachable");
  assert.ok(e.message.includes(base));
});

test("cancelling is not reported as a connection problem", async () => {
  const stop = new AbortController();
  const slow = (_, { signal }) => new Promise((_, no) => signal.addEventListener("abort", () => no(signal.reason)));
  const waiting = failure(createApi({ base: "", fetch: slow }).plan({ ...input, signal: stop.signal }));
  stop.abort();
  assert.equal((await waiting).kind, "cancelled");
});

test("a request over the backend's size limit is not sent", async () => {
  let sent = false;
  const api = createApi({ base: "", fetch: async () => { sent = true; } });
  const e = await failure(api.map("x".repeat(MAX_BYTES + 1)));
  assert.equal(e.kind, "too-large");
  assert.equal(sent, false);
});

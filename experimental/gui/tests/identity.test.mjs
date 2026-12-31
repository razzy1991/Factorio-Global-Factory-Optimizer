import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { ApiError } from "../src/api.mjs";
import { connection, identityText, MILESTONE } from "../src/identity.mjs";
import { validateHealth } from "../src/schema.mjs";

const app = { milestone: MILESTONE, branch: "main", commit: "0123456789abcdef0123456789abcdef01234567" };
const health = { version: "0.1", status: "ok", app };

test("the page and the backend declare the same milestone", () => {
  const source = readFileSync(new URL("../../gfoe/api.py", import.meta.url), "utf8");
  assert.equal(source.match(/^MILESTONE = "([^"]+)"/m)[1], MILESTONE);
});

test("identity shows the milestone, branch and short commit", () => {
  assert.deepEqual(identityText(health), { text: `M${MILESTONE} · 0123456 · main`, title: `Milestone ${MILESTONE}, branch main, commit ${app.commit}` });
});

test("identity falls back to the page's milestone without git or a backend", () => {
  for (const h of [null, { version: "0.1", status: "ok" }, { ...health, app: { ...app, branch: null, commit: null } }])
    assert.equal(identityText(h).text, `M${MILESTONE}`);
  assert.equal(identityText({ ...health, app: { ...app, branch: null } }).text, `M${MILESTONE} · 0123456 · detached`);
});

test("exported game data is named in the status, with its hash in the title", () => {
  const sha256 = "ab".repeat(32), data = { ...health, app: { ...app, game_data: { game_version: "2.1.25", sha256 } } }, now = identityText(data);
  assert.equal(connection({ health: data }).text, "backend ok, Factorio 2.1.25 game data");
  assert.equal(now.text, identityText(health).text);
  assert.match(now.title, new RegExp(`2\\.1\\.25, SHA-256 ${sha256}`));
  assert.match(identityText({ ...health, app: { ...data.app, branch: null, commit: null } }).title, /2\.1\.25, SHA-256/);
});

test("connection separates demo, connected and each failure", () => {
  assert.deepEqual(connection({ demo: true, error: new ApiError("unreachable", "") }), { state: "", mode: "Demo mode", text: "backend not used" });
  assert.deepEqual(connection({ health }), { state: "ok", mode: "Connected mode", text: "backend ok" });
  assert.deepEqual([connection({ error: new ApiError("unreachable", "") }).text, connection({ error: new ApiError("cancelled", "") }).text,
    connection({ error: new ApiError("malformed", "") }).text],
  ["backend not reachable", "backend not responding", "backend answered incorrectly"]);
  assert.equal(connection({ error: new ApiError("unreachable", "") }).state, "bad");
});

test("a backend left running from another milestone is called out", () => {
  const old = connection({ health: { ...health, app: { ...app, milestone: "9.9" } } });
  assert.equal(old.state, "bad");
  assert.match(old.text, /9\.9.*restart/i);
  assert.match(connection({ health: { version: "0.1", status: "ok" } }).text, /older.*restart/i);
});

test("health accepts optional identity but rejects a malformed one", () => {
  validateHealth(health);
  validateHealth({ version: "0.1", status: "ok" });
  validateHealth({ ...health, app: { ...app, branch: null, commit: null } });
  assert.throws(() => validateHealth({ ...health, app: { ...app, commit: 7 } }), /app\.commit/);
  validateHealth({ ...health, app: { ...app, game_data: { game_version: "2.1.25", sha256: "ab" } } });
  assert.throws(() => validateHealth({ ...health, app: { ...app, game_data: { game_version: 2, sha256: "ab" } } }), /game_version/);
});

// Optional live check that placed blueprints count toward production. Run from the repository root with a stand-in
// backend on 8865 that uses a NEW, temporary --blueprint-catalog, this folder served on 8866, and GFOE_CHECK_LIBRARY
// set to that same temporary file. See README.md. Every answer comes from the live engine. Synthetic data only.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { readFileSync, writeFileSync } = require("node:fs");
const { chromium } = require("playwright");

// The two-furnace electric iron column from experimental/gfoe/test_annotations.py. It names no recipe itself.
const entities = [];
const put = (name, x, y, direction = 0) => entities.push({ entity_number: entities.length + 1, name, position: { x, y }, direction });
const column = JSON.parse(execFileSync("python", ["-B", "-c",
  "import json; from experimental.gfoe.test_annotations import column; print(json.dumps(column()))"], { encoding: "utf8" }));
for (const e of column) put(e.name, e.position.x, e.position.y, e.direction);
const design = { blueprint: { item: "blueprint", version: 2 * 2 ** 48 + 2 ** 32, label: "Iron column", entities } };
const notes = { recipes: { "electric-furnace": "iron-plate" }, ports: [{ kind: "in", position: [0, .5], items: ["iron-ore"] }, { kind: "out", position: [6, 6.5], items: ["iron-plate"] }] };

async function verify(browser) {
  const library = process.env.GFOE_CHECK_LIBRARY;
  assert.ok(library, "Set GFOE_CHECK_LIBRARY to the temporary library the stand-in backend uses.");
  const { manualTiers, sitePorts } = await import("./src/manual-belts.mjs");
  const { findPath, occupancy } = await import("./src/belt-grid.mjs");
  const { obstruction } = await import("./src/placement.mjs");
  const map = JSON.parse(readFileSync(`${__dirname}/fixtures/map-result.json`)), fast = manualTiers(900)[1];
  const page = await browser.newPage({ viewport: { width: 1540, height: 950 }, deviceScaleFactor: process.argv.includes("--screenshots") ? 2 : 1 });
  page.setDefaultTimeout(6000);
  await page.route("http://127.0.0.1:8765/**", (route) => route.continue({ url: route.request().url().replace(":8765/", ":8865/") }));
  const errors = [], sent = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("dialog", (d) => d.accept());
  const planning = (r) => r.url().endsWith("/api/engine/plan") && r.method() === "POST";
  page.on("request", (r) => { if (planning(r)) sent.push(r.postDataJSON()); });
  const text = (id) => page.locator(id).innerText();
  const button = (name) => page.getByRole("button", { name, exact: true }).click();
  const shot = async (name) => {
    await page.waitForTimeout(150);
    if (process.argv.includes("--screenshots")) await page.screenshot({ path: `${__dirname}/screenshots/${name}.png` });
  };
  const answer = async (action) => {
    const [response] = await Promise.all([page.waitForResponse((r) => planning(r.request())), action()]);
    assert.equal(response.status(), 200, await response.text());
    const plan = await response.json();
    await page.waitForSelector("#save:enabled");
    return plan;
  };
  const replan = () => answer(() => page.click("#submit-row button"));
  const save = async () => {
    const [download] = await Promise.all([page.waitForEvent("download"), page.click("#save")]);
    return JSON.parse(readFileSync(await download.path()));
  };
  const open = async () => {
    await page.goto("http://127.0.0.1:8866/");
    await page.waitForSelector("#health[data-state=ok]");
    await page.click("#empty-sample");
    await page.waitForSelector("#submit-row button:enabled");
  };
  const reopen = (data) => answer(() => page.setInputFiles("#plan-file", { name: "p.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(data)) }));
  const screen = async (x, y) => {
    await page.click("#fit");
    const area = await page.locator("#map").boundingBox(), fit = Math.min((area.width - 48) / 384, (area.height - 48) / 256);
    return [area.x + area.width / 2 + x * fit, area.y + area.height / 2 + y * fit];
  };
  const click = async (x, y) => page.mouse.click(...await screen(x, y));
  const middle = (r) => [r.x + r.width / 2, r.y + r.height / 2];
  const drag = async (from, to) => {
    const a = await screen(...from), b = await screen(...to);
    await page.mouse.move(...a);
    await page.mouse.down();
    await page.mouse.move(...b, { steps: 6 });
    await page.mouse.up();
  };
  const free = (width, height, near, sites, blueprints = [], belts = []) => {
    const open = [];
    for (let x = -190; x < 190; x += 3) for (let y = -126; y < 126; y += 3)
      if (!obstruction(map, { x: x - 3, y: y - 3, width: width + 6, height: height + 6 }, { sites, blueprints, belts })) open.push({ x, y, width, height });
    assert.ok(open.length, "no free ground");
    return open.sort((a, b) => Math.hypot(a.x - near[0], a.y - near[1]) - Math.hypot(b.x - near[0], b.y - near[1]))[0];
  };
  const made = (plan) => Number(plan.requirements.products["iron-plate"].new_production);

  await open();
  await page.click("#open-library");
  await page.getByText(/^(0 unique · 0|1 unique · 1) originals$/).waitFor();
  await page.click("#lib-paste");
  await page.fill("#lib-input textarea", JSON.stringify(design));
  await page.click("#lib-input .primary");
  await page.getByText(/1 imported/).waitFor();
  await page.click("#lib-close");
  const [entry] = (await (await fetch("http://127.0.0.1:8865/api/blueprints")).json()).entries;
  const file = `${library}.notes.json`;
  const annotate = (revision) => {
    writeFileSync(file, JSON.stringify(revision));
    return JSON.parse(execFileSync("python", ["-B", "-m", "experimental.gfoe.annotations", "--library", library, "save", entry.id, file, "--ref", entry.ref], { encoding: "utf8", maxBuffer: 1e8 })).key;
  };

  // Placing sends nothing and changes no number.
  const bare = await replan(), requests = sent.length, site = bare.placements.find((p) => p.id.startsWith("electronic-circuit"));
  assert.equal(Object.hasOwn(sent.at(-1), "blueprints"), false);
  const spot = free(6, 7, [site.x - 30, site.y], bare.placements);
  await page.click("#open-library");
  await page.locator("#lib-list button", { hasText: "Iron column" }).click();
  await page.waitForSelector("#lib-tools:visible");
  await button("Place on map");
  await click(...middle(spot));
  assert.match(await text("#feedback"), /reserves space until you replan/);
  assert.match(await text("#editor"), /Space only until the next plan/);
  assert.match(await text("#blueprint-note"), /1 placed blueprint is not in this plan's production\. Replan/);
  assert.equal(sent.length, requests);
  const spaceOnly = await save();
  assert.equal(spaceOnly.counted_blueprints, undefined);
  const row = spaceOnly.blueprints[0];

  // The engine refuses it without a recipe, and the page says why. Production stays the same.
  let plan = await replan();
  assert.deepEqual(sent.at(-1).blueprints, [row]);
  assert.equal(sent.at(-1).options.reserved, undefined);
  assert.ok(plan.blueprints[0].blockers.length);
  assert.deepEqual(plan.requirements, bare.requirements);
  assert.equal(await page.locator("#blueprint-note").count(), 0);
  await click(...middle(row));
  assert.match(await text("#editor"), /Placed blueprint · Space only\n[\s\S]*Not counted toward production/);
  assert.ok((await text("#editor")).includes(plan.blueprints[0].blockers[0]));

  // A revision key that names the recipe and ports makes it count.
  const revise = async (value) => {
    if (!await page.locator('[aria-label="Revision key"]').isVisible()) await page.getByText("Saved revision", { exact: true }).click();
    await page.fill('[aria-label="Revision key"]', value);
    await page.press('[aria-label="Revision key"]', "Enter");
  };
  const picker = page.getByRole("combobox", { name: "Saved revision" });
  const summary = page.getByText("Saved revision", { exact: true });
  await summary.click();
  await page.getByText("No saved revisions for this copy.").waitFor();
  const key = annotate(notes), blocked = annotate({});
  assert.match(key, /^[a-f0-9]{64}$/);
  await summary.click();
  let release;
  const wait = new Promise((resolve) => { release = resolve; });
  await page.route("**/annotations", async (route) => {
    await wait;
    await route.abort();
  }, { times: 1 });
  await summary.click();
  await page.getByText("Loading saved revisions…").waitFor();
  release();
  await page.getByText(/Couldn't load revisions/).waitFor();
  assert.ok(await page.locator('[aria-label="Revision key"]').isVisible());
  await page.locator("#editor").getByRole("button", { name: "Retry" }).click();
  await picker.waitFor();
  assert.deepEqual(await picker.locator("option").evaluateAll((options) => options.map((o) => [o.value, o.disabled])),
    [["", false], [blocked, true], [key, false]]);
  assert.match(await picker.innerText(), /Iron plate · 75\/min/);
  await revise("latest");
  assert.match(await text("#feedback"), /64 characters.*Nothing was changed/);
  await revise(key);
  await picker.waitFor();
  assert.equal(await picker.inputValue(), key);
  await picker.selectOption("");
  assert.match(await text("#feedback"), /Revision cleared/);
  await summary.click();
  await picker.selectOption(key);
  assert.match(await text("#feedback"), /Revision set for Iron column/);
  assert.match(await text("#blueprint-note"), /Replan/);
  plan = await replan();
  assert.equal(sent.at(-1).blueprints[0].annotation, key);
  assert.deepEqual([plan.blueprints[0].blockers, plan.blueprints[0].installed, plan.blueprints[0].operating], [[], "75", "75"]);
  assert.equal(made(bare) - made(plan), 75);
  assert.equal(plan.requirements.raw["iron-ore"].required, bare.requirements.raw["iron-ore"].required);
  await click(...middle(row));
  assert.match(await text("#editor"), /Up to 75 iron plate\/min[\s\S]*uses 75 of 75[\s\S]*Needs 75 iron ore\/min[\s\S]*Takes Iron ore · Gives Iron plate/);
  assert.match(await text("#inspector"), /Placed blueprints[\s\S]*Iron column\s+75\s+75/i);
  await shot("production-counted");

  // A belt connects its real, verified output to a district. No report is invented here.
  const b = (await save()).blueprints[0], ports = sitePorts({ plan, blueprints: [b], basic: 900, tier: fast });
  const out = ports.find((p) => p.site === b.id && p.kind === "out"), [dx, dy] = [[0, -1], [1, 0], [0, 1], [-1, 0]][out.dir];
  const grid = occupancy(map, [...plan.placements, b]);
  const path = ports.filter((p) => p.kind === "in" && p.site !== b.id && p.items.includes("iron-plate") && p.lane.length).map((to) => {
    const lane = to.lane, [ex, ey] = [lane[3].x - lane[2].x, lane[3].y - lane[2].y];
    return findPath({ strip: [out.contact], x: out.contact.x + dx, y: out.contact.y + dy, dir: out.dir },
      { strip: lane, x: lane[3].x + ex, y: lane[3].y + ey, dir: to.dir }, grid, { left: 40000, each: 40000 }, fast).path;
  }).find(Boolean);
  assert.ok(path, "no way from the blueprint to a district");
  const tile = (t) => click(t.x + .5, t.y + .5);
  await page.click("#draw-belts");
  await page.selectOption("#manual-tier", "Fast");
  await tile(path[0]);
  for (let i = 1; i < path.length; i++) {
    const t = path[i], next = path[i + 1];
    if (t.type === "output") { await page.keyboard.press("u"); await tile(t); } else if (!next || t.type || next.direction !== t.direction || path[i - 1].direction !== t.direction) await tile(t);
  }
  await tile(path.at(-1));
  assert.match(await text("#feedback"), /belt-1 · Connected/);
  await page.keyboard.press("Escape");
  const belt = (await save()).manual_belts[0];
  assert.deepEqual([belt.from, belt.to.item], [{ site: "blueprint-1", kind: "out", item: "iron-plate" }, "iron-plate"]);
  await shot("production-belt");

  // A copy keeps the revision but counts only after a replan. Until then districts can still be edited.
  await click(...middle(b));
  await page.keyboard.press("q");
  const second = free(6, 7, [spot.x, spot.y + 40], plan.placements, [b], [belt]);
  await click(...middle(second));
  assert.match(await text("#blueprint-note"), /1 placed blueprint is not/);
  const pending = await save();
  assert.deepEqual([pending.counted_blueprints, pending.blueprints[1].annotation], [["blueprint-1"], key]);
  const loose = plan.placements.find((p) => p.status === "placed" && p.id !== belt.to.site);
  await click(...middle(loose));
  const turned = await answer(() => button("Reposition"));
  assert.deepEqual(turned.requirements, plan.requirements);
  assert.deepEqual(sent.at(-1).blueprints.map((p) => p.id), ["blueprint-1"]);
  assert.ok(sent.at(-1).options.reserved.some((r) => r.width === 6 && r.height === 7));
  await page.keyboard.press("Control+z");

  // Reopened, the same plan comes back, with the same blueprint still waiting.
  await open();
  const again = await reopen(pending);
  assert.deepEqual(again.requirements, plan.requirements);
  assert.deepEqual(await save(), pending);
  assert.match(await text("#blueprint-note"), /1 placed blueprint is not/);
  const both = await replan();
  assert.equal(made(bare) - made(both), 150);
  assert.equal(await page.locator("#blueprint-note").count(), 0);

  // Moving changes no rate. Deleting one the plan relies on blocks saving and edits until a replan or undo.
  const now = (await save()).blueprints[1], to = free(6, 7, [now.x, now.y + 20], both.placements, [b, now], [belt]);
  await drag(middle(now), middle(to));
  assert.equal(await page.locator("#blueprint-note").count(), 0);
  const shifted = (await save()).blueprints[1];
  assert.notDeepEqual([shifted.x, shifted.y], [now.x, now.y]);
  await click(...middle(shifted));
  await page.keyboard.press("Delete");
  assert.match(await text("#blueprint-note"), /still counts Iron column, which you changed or deleted\. Replan/);
  assert.ok(await page.locator("#save").isDisabled());
  const count = sent.length, other = both.placements.find((p) => p.status === "placed");
  await click(...middle(other));
  await button("Reposition");
  assert.match(await text("#feedback"), /still counts Iron column.*Replan first/);
  assert.equal(sent.length, count);
  await page.keyboard.press("Control+z");
  assert.ok(await page.locator("#save").isEnabled());
  await page.keyboard.press("Control+y");
  assert.equal(made(bare) - made(await replan()), 75);

  // Managed districts: adding one leaves the blueprint counted and out of the permanent reservations.
  const product = page.locator("#district-product");
  await product.selectOption("iron-plate");
  await page.fill("#district-rate", "75");
  await button("Add district");
  await page.getByText(/District added\./).waitFor();
  await page.waitForSelector("#save:enabled");
  const held = await save();
  assert.deepEqual([held.management.options.reserved, held.counted_blueprints], [[], ["blueprint-1"]]);
  await open();
  await reopen(held);
  assert.deepEqual(await save(), held);

  // A save made before this version was planned with space alone, and still gives that plan.
  await open();
  assert.deepEqual((await reopen(spaceOnly)).requirements, bare.requirements);
  assert.deepEqual(await save(), spaceOnly);

  assert.deepEqual(errors, []);
  console.log("Blueprint production: request, reasons, revision, ports, belt, copies, edits, saves and managed plans passed.");
}

(async () => {
  const executablePath = process.env.CHROME_PATH;
  const browser = await chromium.launch(executablePath ? { executablePath } : { channel: "chrome" });
  try { await verify(browser); } finally { await browser.close(); }
})().catch((error) => { console.error(error); process.exitCode = 1; });

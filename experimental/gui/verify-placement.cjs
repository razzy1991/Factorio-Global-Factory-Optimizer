// Optional live check of blueprint placement. Run from the repository root with a stand-in backend on
// 8865 that uses a NEW, temporary --blueprint-catalog, and this folder served on 8866. See README.md.
// Synthetic maps and blueprints only.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { chromium } = require("playwright");

// Two rows of assemblers beside one belt, 20 × 7 tiles. Not symmetric, so every turn looks different.
function row(label, count, extra = []) {
  const entities = [];
  const put = (name, x, y, direction = 0, more) => entities.push({ entity_number: entities.length + 1, name, position: { x, y }, direction, ...more });
  for (let x = 0; x < count * 4; x++) put("transport-belt", x + .5, .5, 4);
  for (let x = 1.5; x < count * 4; x += 4) {
    put("inserter", x, 1.5, 0);
    put("assembling-machine-2", x, 3.5, 0, { recipe: "iron-gear-wheel" });
    put("steel-chest", x, 5.5);
    put("medium-electric-pole", x + 2, 6.5);
  }
  for (const e of extra) put(...e);
  return { blueprint: { item: "blueprint", version: 2 * 2 ** 48 + 2 ** 32, label, entities } };
}
const book = { blueprint_book: { label: "Placement examples", blueprints: [row("Gear mall", 5), row("Pump yard", 3, [["example-pump", 13.5, 3.5]])] } };

async function verify(browser) {
  const { obstruction } = await import("./src/placement.mjs");
  const map = JSON.parse(readFileSync(`${__dirname}/fixtures/map-result.json`));
  const page = await browser.newPage({ viewport: { width: 1540, height: 950 }, deviceScaleFactor: process.argv.includes("--screenshots") ? 2 : 1 });
  page.setDefaultTimeout(12000);
  await page.route("http://127.0.0.1:8765/**", (route) => route.continue({ url: route.request().url().replace(":8765/", ":8865/") }));
  // Keep what the page sends to its routing worker, and what comes back.
  await page.addInitScript(() => {
    window.routed = [];
    const Real = window.Worker;
    window.Worker = class extends Real {
      constructor(...args) { super(...args); this.addEventListener("message", ({ data }) => window.routed.push(data)); }
      postMessage(job) { window.routed = []; window.routeOptions = job.options; super.postMessage(job); }
    };
  });
  const errors = [], sent = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("dialog", (d) => d.accept());
  page.on("request", (r) => { if (r.url().endsWith("/api/engine/plan") && r.method() === "POST") sent.push(r.postDataJSON()); });
  /** Every blueprint holds its ground, as a reported blueprint or, until the next plan, as an area. */
  const held = ({ options, blueprints = [], result }) => (options.reserved?.length ?? 0) + (result?.blueprints ?? blueprints).length;
  const button = (name) => page.getByRole("button", { name, exact: true }).click();
  const text = (id) => page.locator(id).innerText();
  const shot = async (name) => {
    await page.waitForTimeout(150);
    if (process.argv.includes("--screenshots")) await page.screenshot({ path: `${__dirname}/screenshots/${name}.png` });
  };
  const plan = async (action, code = 200) => {
    const [response] = await Promise.all([page.waitForResponse((r) => r.url().endsWith("/api/engine/plan") && r.request().method() === "POST"), action()]);
    assert.equal(response.status(), code);
    const result = await response.json();
    await page.waitForSelector("#save:enabled");
    return result;
  };
  const save = async (id = "#save") => {
    const [download] = await Promise.all([page.waitForEvent("download"), page.click(id)]);
    return JSON.parse(readFileSync(await download.path()));
  };
  const reopen = async (data) => {
    const [response] = await Promise.all([page.waitForResponse((r) => r.url().endsWith("/api/engine/plan") && r.request().method() === "POST"),
      page.setInputFiles("#plan-file", { name: "p.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(data)) })]);
    assert.equal(response.status(), 200);
    await page.waitForSelector("#save:enabled");
  };
  // The sample map is centred on 0, 0, so Fit gives a known scale.
  const screen = async (x, y) => {
    await page.click("#fit");
    const area = await page.locator("#map").boundingBox(), fit = Math.min((area.width - 48) / 384, (area.height - 48) / 256);
    return [area.x + area.width / 2 + x * fit, area.y + area.height / 2 + y * fit];
  };
  const middle = (r) => [r.x + r.width / 2, r.y + r.height / 2];
  const hover = async (x, y) => { await page.mouse.move(...await screen(x, y)); await page.waitForTimeout(60); };
  const click = async (x, y) => page.mouse.click(...await screen(x, y));
  const drag = async (from, to) => {
    const a = await screen(...from), b = await screen(...to);
    await page.mouse.move(...a);
    await page.mouse.down();
    await page.mouse.move(...b, { steps: 6 });
    await page.mouse.up();
  };
  let sites = [];
  const openGround = (width, height, blueprints = []) => {
    const open = [];
    for (let x = -190; x < 190; x += 3) for (let y = -126; y < 126; y += 3) {
      // Two spare tiles, because a click at this zoom is only good to about a tile.
      if (!obstruction(map, { x: x - 2, y: y - 2, width: width + 4, height: height + 4 }, { sites, blueprints })) open.push({ x, y, width, height });
    }
    assert.ok(open.length, "no free ground");
    return open;
  };
  const free = (width, height, near, blueprints) => openGround(width, height, blueprints)
    .sort((a, b) => Math.hypot(a.x - near[0], a.y - near[1]) - Math.hypot(b.x - near[0], b.y - near[1]))[0];
  const pick = async (name) => {
    await page.click("#open-library");
    await page.locator("#lib-list button", { hasText: name }).click();
    await page.waitForSelector("#lib-tools:visible");
    return page.getByRole("button", { name: "Place on map" });
  };
  const place = async (name) => { await (await pick(name)).click(); await page.waitForSelector("#library", { state: "hidden" }); };

  await page.goto("http://127.0.0.1:8866/");
  await page.waitForSelector("#health[data-state=ok]");
  await page.click("#open-library");
  // Empty, or this script's own two examples from an earlier run. Never import into a real library.
  await page.getByText(/^(0 unique · 0|2 unique · 2) originals$/).waitFor();
  await page.click("#lib-paste");
  await page.fill("#lib-input textarea", JSON.stringify(book));
  await page.click("#lib-input .primary");
  await page.getByText(/2 imported/).waitFor();
  await page.click("#lib-close");
  assert.ok(await (await pick("Gear mall")).isDisabled());
  assert.match(await text("#lib-place-note"), /Import a map first/);
  await page.click("#lib-close");
  await page.click("#empty-sample");
  await page.waitForSelector("#submit-row button:enabled");

  // Production without blueprints, to compare with the same targets later.
  const bare = await plan(() => page.click("#submit-row button"));
  await page.reload();
  await page.waitForSelector("#health[data-state=ok]");
  await page.click("#empty-sample");
  await page.waitForSelector("#submit-row button:enabled");

  // Before any plan: refused on water, placed on land, undone and redone.
  await place("Gear mall");
  const water = map.terrain.find((t) => t.kind === "water");
  await hover(...middle(water));
  assert.match(await text("#picking"), /Overlaps water|not scanned/);
  await shot("placement-refused");
  await page.mouse.down();
  await page.mouse.up();
  assert.match(await text("#feedback"), /Nothing was placed/);
  const middleBank = bare.placements.find((p) => p.id === "iron-plate-1");
  const first = free(20, 7, [middleBank.x, middleBank.y]);     // where a district went without it
  await hover(...middle(first));
  assert.doesNotMatch(await text("#picking"), /Overlaps|Too close|scanned/);
  await page.mouse.down();
  await page.mouse.up();
  assert.match(await text("#feedback"), /Placed Gear mall/);
  assert.match(await text("#editor"), /Space only/);
  await page.keyboard.press("Control+z");
  assert.match(await text("#feedback"), /Undid placement of Gear mall/);
  assert.ok(await page.locator("#editor").isHidden());
  await page.keyboard.press("Control+y");
  assert.match(await text("#editor"), /20 × 7/);

  // Districts avoid it and production is untouched.
  const ref = await plan(() => page.click("#submit-row button"));
  const [{ x, y, width, height }] = sent.at(-1).blueprints, reserved = { x, y, width, height };
  assert.equal(sent.at(-1).options.reserved, undefined);
  assert.equal(ref.blueprints[0].installed, "0");     // gear wheels are not a supported design
  assert.equal(obstruction({ terrain: [{ ...reserved, kind: "generated" }], resources: [], structures: [] }, reserved, { sites: ref.placements }), null);
  assert.equal(ref.status, "complete");
  for (const key of ["production", "requirements", "targets"]) assert.deepEqual(ref[key], bare[key], key);
  sites = ref.placements;

  // Placing over a belt route drops only that belt, sends nothing and moves nothing.
  const routes = async () => {
    await button("Generate Belt Routes");
    await page.waitForSelector("#belt-comparison table");
    return page.evaluate(() => ({ options: window.routeOptions, entities: window.routed[0].entities }));
  };
  const before = await routes(), requests = sent.length;
  assert.deepEqual(before.options.reserved, [reserved]);
  const clear = (entities, areas) => entities.every((e) => !areas.some((r) => e.x > r.x && e.x < r.x + r.width && e.y > r.y && e.y < r.y + r.height));
  assert.ok(clear(before.entities, before.options.reserved));
  const spot = openGround(13, 7, [reserved])
    .find((r) => !clear(before.entities, [{ x: r.x + 2, y: r.y + 2, width: r.width - 4, height: r.height - 4 }]));
  assert.ok(spot, "no belt over open ground");
  await place("Pump yard");
  assert.match(await text("#picking"), /estimated footprint/);
  await click(...middle(spot));
  assert.match(await text("#belt-report"), /routes? invalidated/);
  assert.match(await text("#editor"), /Estimated footprint/);
  assert.equal(sent.length, requests);
  const two = await save();
  assert.equal(two.format, "gfoe-planner/0.4");
  assert.deepEqual(two.blueprints.map((b) => [b.name, b.estimated]), [["Gear mall", false], ["Pump yard", true]]);
  const position = ({ x, y, orientation }) => ({ x, y, orientation });
  assert.deepEqual(two.fixed, Object.fromEntries(ref.placements.map((p) => [p.id, position(p)])));
  const after = await routes();
  assert.equal(after.options.reserved.length, 2);
  assert.ok(clear(after.entities, after.options.reserved));
  await page.click("#focus-plan");
  await shot("placement");
  await button("Zoom to blueprint");
  await shot("placement-estimated");

  // Copy, cancel, copy again and place on ground with room to turn.
  await click(...middle(two.blueprints[0]));
  await page.keyboard.press("q");
  assert.match(await text("#picking"), /Click to place Gear mall/);
  await page.keyboard.press("Escape");
  assert.ok(await page.locator("#picking").isHidden());
  assert.equal((await save()).blueprints.length, 2);
  await click(...middle(two.blueprints[0]));
  await page.keyboard.press("q");
  await click(...middle(free(20, 20, [120, 60], two.blueprints)));
  const last = async () => (await save()).blueprints[2], start = await last();
  assert.deepEqual([start.id, start.name, start.orientation], ["blueprint-3", "Gear mall", 0]);

  // Keys on the selected blueprint. Typing, modifiers, the library and repeats leave it alone.
  await page.keyboard.press("r");
  const turned = await last();
  assert.deepEqual([turned.width, turned.height, turned.orientation], [7, 20, 90], await text("#feedback"));
  await button("Zoom to blueprint");
  await shot("placement-turned");
  await page.keyboard.press("Shift+R");
  await page.keyboard.press("Shift+R");
  assert.equal((await last()).orientation, 270);
  await page.keyboard.press("r");
  assert.deepEqual(await last(), start);
  const still = await save(), calls = sent.length;
  await page.focus('[data-field="targets.0"]');
  for (const key of ["r", "q", "Delete"]) await page.keyboard.press(key);
  await page.fill('[data-field="targets.0"]', still.form.targets[0].rate);
  await page.focus("#map");
  await page.evaluate(() => {
    for (const held of ["ctrlKey", "altKey", "metaKey", "repeat"]) for (const key of ["r", "q", "Delete"])
      document.getElementById("map").dispatchEvent(new KeyboardEvent("keydown", { key, [held]: true, bubbles: true }));
  });
  await page.click("#open-library");
  await page.waitForSelector("#lib-tools:visible");
  await page.focus("#lib-close");
  for (const key of ["r", "q", "Delete"]) await page.keyboard.press(key);
  await page.keyboard.press("Escape");
  await page.waitForSelector("#library", { state: "hidden" });
  assert.deepEqual(await save(), still);
  assert.equal(sent.length, calls);

  // Turn in hand and place. Then drag, delete and restore the copy.
  await click(...middle(start));
  await page.keyboard.press("Delete");
  assert.equal((await save()).blueprints.length, 2);
  await click(...middle(two.blueprints[0]));
  await page.keyboard.press("q");
  await page.keyboard.press("r");
  await click(...middle(free(7, 20, [120, 60], two.blueprints)));
  const copy = await last();
  assert.deepEqual([copy.id, copy.orientation, copy.width], ["blueprint-3", 90, 7]);
  const next = free(7, 20, [-120, 60], [...two.blueprints, copy]);
  await drag(middle(copy), middle(next));
  const moved = (await save()).blueprints[2];
  assert.ok(Math.abs(moved.x - next.x) < 2 && Math.abs(moved.y - next.y) < 2, `${moved.x}, ${moved.y}`);
  await drag(middle(moved), middle(two.blueprints[0]));
  assert.match(await text("#feedback"), /Overlaps the blueprint Gear mall/);
  await drag(middle(moved), middle(sites[0]));
  assert.match(await text("#feedback"), new RegExp(`Overlaps ${sites[0].id}`));
  assert.deepEqual((await save()).blueprints[2], moved);
  await page.keyboard.press("Delete");
  assert.deepEqual((await save()).blueprints, two.blueprints);
  await page.keyboard.press("Control+z");
  assert.deepEqual((await save()).blueprints[2], moved);
  assert.equal(sent.length, calls);

  // Managed districts: a moved blueprint must not leave its old rectangle reserved.
  await page.selectOption("#district-product", "iron-gear-wheel");
  await page.fill("#district-rate", "60");
  await plan(() => page.click("#expand .primary"));
  await page.waitForFunction(() => /District added/.test(document.querySelector("#feedback").textContent));
  await click(...middle(moved));
  await page.keyboard.press("Delete");
  const managed = await save();
  assert.deepEqual([managed.format, managed.blueprints.length, managed.management.options.reserved], ["gfoe-planner/0.4", 2, []]);
  sites = Object.entries(managed.fixed).map(([id, p]) => ({ id, status: "placed", x: p.x, y: p.y,
    width: managed.sizes[id][0], height: managed.sizes[id][1] }));

  // R on a district goes through the planner, and a lock stops it.
  const site = sites.find((s) => s.id.startsWith("manual-"));
  await click(...middle(site));
  await plan(() => page.keyboard.press("r"));
  assert.equal(held(sent.at(-1)), 2);
  assert.deepEqual(sent.at(-1).management.state.options.reserved, []);
  const spun = await save();
  assert.notEqual(spun.fixed[site.id].orientation, managed.fixed[site.id].orientation, await text("#feedback"));
  await button("Lock");
  const locked = sent.length;
  await page.keyboard.press("r");
  assert.match(await text("#feedback"), /locked/i);
  assert.equal(sent.length, locked);

  // Reopen in a new page, then with a blueprint the library does not have, then an older save.
  const full = await save();
  assert.equal(held(await save("#export")), 2);
  await page.reload();
  await page.waitForSelector("#health[data-state=ok]");
  await page.click("#empty-sample");
  await page.waitForSelector("#submit-row button:enabled");
  await reopen(full);
  assert.match(await text("#feedback"), /Plan reopened/);
  assert.deepEqual(await save(), full);
  const lost = structuredClone(full);
  lost.blueprints[0].blueprint = "0".repeat(64);
  await reopen(lost);
  assert.match(await text("#feedback"), /Kept the space of 1 blueprint .*Gear mall \(Missing from the Blueprint Library\)/);
  assert.deepEqual((await save()).blueprints, lost.blueprints);
  assert.equal(held(sent.at(-1)), 2);
  await click(...middle(lost.blueprints[0]));
  assert.match(await text("#editor"), /Missing from the Blueprint Library/);
  await button("Zoom to blueprint");
  await shot("placement-missing");
  const { blueprints, ...old } = { ...full, format: "gfoe-planner/0.3" };
  await reopen(old);
  const older = await save();
  assert.equal(older.format, "gfoe-planner/0.3");
  assert.equal(older.blueprints, undefined);
  assert.equal(held(sent.at(-1)), 0);
  await page.keyboard.press("Control+z");
  assert.deepEqual((await save()).blueprints, lost.blueprints);

  // A save edited to cover water is refused as a whole.
  const wet = structuredClone(full);
  Object.assign(wet.blueprints[0], { x: water.x, y: water.y });
  await page.setInputFiles("#plan-file", { name: "p.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(wet)) });
  await page.waitForFunction(() => /Overlaps water/.test(document.querySelector("#feedback").textContent));
  assert.deepEqual((await save()).blueprints, lost.blueprints);

  // Cliffs need consent, and withdrawing it later stops the plan instead of ignoring the blueprint.
  await page.reload();
  await page.waitForSelector("#health[data-state=ok]");
  await page.click("#empty-sample");
  await page.waitForSelector("#submit-row button:enabled");
  const cliff = map.terrain.find((t) => t.kind === "cliff"), consent = page.getByLabel(/cliff/i);
  await place("Gear mall");
  await hover(...middle(cliff));
  assert.match(await text("#picking"), /cliff removal is off/);
  await page.keyboard.press("Escape");
  await page.locator("details", { has: consent }).locator("summary").click();
  await consent.check();
  await place("Gear mall");
  await hover(...middle(cliff));
  await page.focus("#map");
  await page.keyboard.press("Enter");
  assert.match(await text("#feedback"), /Placed Gear mall/);
  await consent.uncheck();
  const quiet = sent.length;
  await page.click("#submit-row button");
  assert.match(await text("#feedback"), /Gear mall: Overlaps cliffs.*Allow cliff removal again/);
  assert.equal(sent.length, quiet);
  await consent.check();
  await plan(() => page.click("#submit-row button"));

  assert.deepEqual(errors, []);
  console.log("Placement, refusals, routes, shortcuts, drag, undo, managed edits, save and reopen passed.");
}

(async () => {
  const executablePath = process.env.CHROME_PATH;
  const browser = await chromium.launch(executablePath ? { executablePath } : { channel: "chrome" });
  try { await verify(browser); } finally { await browser.close(); }
})().catch((error) => { console.error(error); process.exitCode = 1; });

// Live 3C.2 acceptance using the GUI, public synthetic terrain and the actual HTTP backend.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { chromium } = require("playwright");

const url = "http://127.0.0.1:8766/";
const reference = JSON.parse(readFileSync("experimental/gfoe/fixtures/engine/complete.request.json")).map;
const file = (name, data) => ({ name, mimeType: "application/json", buffer: Buffer.from(JSON.stringify(data)) });
const mapFile = file("Reference basin.json", reference);
const position = ({ x, y, orientation }) => ({ x, y, orientation });
const site = (plan, id) => plan.placements.find((p) => p.id === id);
const footprint = ({ reason, ...value }) => value;
const savedSite = (plan, id) => plan.management.state.districts[id];
const isPlan = (request) => request.method() === "POST" && request.url().endsWith("/api/engine/plan");

async function verify(browser) {
  const page = await browser.newPage({ viewport: { width: 1540, height: 1050 } });
  page.setDefaultTimeout(15000);
  const errors = [], requests = [];
  page.on("dialog", (dialog) => dialog.accept());
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("request", (request) => { if (isPlan(request)) requests.push(request.postDataJSON()); });
  const $ = (selector) => page.locator(selector);
  const click = (name) => page.getByRole("button", { name, exact: true }).click();
  const plan = async (action, status = 200, operation) => {
    const response = page.waitForResponse((r) => isPlan(r.request()) &&
      (operation === undefined || r.request().postDataJSON().management?.operation?.action === operation));
    await action();
    const answer = await response, result = await answer.json();
    assert.equal(answer.status(), status, result.error?.message);
    await page.waitForSelector("#submit-row button:has-text('Replan factory'), #feedback.bad:not([hidden])");
    return result;
  };
  const generate = (status) => plan(() => $("#submit-row button").click(), status);
  const save = async () => {
    const download = page.waitForEvent("download");
    await click("Save plan");
    return JSON.parse(readFileSync(await (await download).path()));
  };
  const shot = async (name) => {
    if (process.argv.includes("--screenshots")) await page.screenshot({ path: `${__dirname}/screenshots/${name}.png` });
  };
  const open = async () => {
    await page.goto(url);
    await page.waitForSelector("#health[data-state=ok]");
    await $("input[type=file]:not(#plan-file)").setInputFiles(mapFile);
    await page.waitForSelector("#submit-row button:enabled");
  };
  const select = async (id) => {
    if (!(await $(`#inspector [data-id="${id}"]`).count()))
      await $("#inspector button").filter({ hasText: /^Districts · / }).click();
    if (await $(`#inspector [data-id="${id}"]`).getAttribute("aria-pressed") !== "true")
      await $(`#inspector [data-id="${id}"]`).click();
  };
  const add = async (product, rate = "900", status = 200) => {
    await $("#district-product").selectOption(product);
    await $("#district-rate").fill(rate);
    return plan(() => click("Add district"), status, "add");
  };
  const route = async () => {
    await click("Generate Belt Routes");
    await page.waitForSelector("#belt-comparison table");
  };
  const restore = (data) => plan(() => $("#plan-file").setInputFiles(file("factory.gfoe.json", data)));

  await open();
  const baseline = await generate(), locked = "iron-plate-1";
  const held = site(baseline, locked);
  assert.equal(baseline.status, "complete");
  await select(locked);
  await click("Lock");
  assert.ok(await page.getByRole("button", { name: "Remove district" }).isDisabled());
  assert.match(await $("#remove-reason").innerText(), /Unlock/);

  const plate = await add("iron-plate");
  const circuit = await add("electronic-circuit");
  for (const result of [plate, circuit]) {
    assert.deepEqual(footprint(site(result, locked)), footprint(held));
    assert.equal(result.requirements.products["iron-plate"].gross_required, "2700");
    assert.equal(result.requirements.products["electronic-circuit"].gross_required, "900");
    assert.equal(result.instances.length, baseline.instances.length);
  }
  assert.deepEqual(requests.slice(1, 4).map((request) => request.management?.operation?.action), [undefined, "add", "add"]);
  assert.ok(circuit.instances.find((i) => i.id === "manual-2").explicit);
  assert.match(await $("#editor").innerText(), /manual-2\s+Explicit district/);

  await route();
  const copy = await plan(() => click("Duplicate district"), 200, "duplicate");
  assert.equal(copy.requirements.products["electronic-circuit"].excess_output, "900");
  assert.equal(copy.requirements.products["iron-plate"].internal_consumption, "1800");
  assert.equal(copy.requirements.products["iron-plate"].gross_required, "3600");
  assert.equal(copy.requirements.products["copper-cable"].new_production, "5400");
  assert.equal(copy.requirements.raw["copper-ore"].required, "2700");
  assert.deepEqual(footprint(site(copy, locked)), footprint(held));
  assert.match(await $("#belt-report").innerText(), /Generate Belt Routes to update/);
  await page.getByRole("heading", { name: "Production balance · / min" }).scrollIntoViewIfNeeded();
  await shot("management-surplus");

  const removed = await plan(() => click("Remove district"), 200, "remove");
  assert.equal(removed.requirements.products["electronic-circuit"].excess_output, "0");
  assert.ok(removed.management.state.retired.includes("manual-3"));
  const count = requests.length;
  await click("Undo");
  assert.ok((await save()).management.districts["manual-3"]);
  await click("Redo");
  assert.ok(!(await save()).management.districts["manual-3"]);
  assert.equal(requests.length, count);

  await select("manual-2");
  const before = site(removed, "manual-2");
  await click("Zoom to district");
  const box = await $("#map").boundingBox();
  const scale = Math.min((box.width - 136) / before.width, (box.height - 136) / before.height);
  const center = { x: box.x + box.width / 2, y: box.y + box.height / 2 };
  const moved = await plan(async () => {
    await page.mouse.move(center.x, center.y);
    await page.mouse.down();
    await page.mouse.move(center.x + 3 * scale, center.y + 5 * scale);
    await page.mouse.up();
  });
  assert.deepEqual(position(site(moved, "manual-2")), { x: before.x + 3, y: before.y + 5, orientation: before.orientation });
  const turned = await plan(() => click("Rotate 90°"));
  assert.equal(site(turned, "manual-2").orientation, 90 - before.orientation);
  assert.deepEqual(footprint(site(turned, locked)), footprint(held));
  await route();
  await shot("management-routes");
  const saved = await save();
  assert.equal(saved.format, "gfoe-planner/0.3");
  assert.ok(saved.decisions.manual.includes("manual-2"));
  assert.deepEqual(saved.decisions.locked, [locked]);
  assert.ok(!Object.hasOwn(saved.management, "operation"));

  await open();
  const replay = await restore(saved);
  assert.equal(requests.at(-1).management.operation, undefined);
  assert.deepEqual((await save()), saved);
  assert.deepEqual(footprint(site(replay, locked)), footprint(held));
  assert.deepEqual(position(site(replay, "manual-2")), saved.fixed["manual-2"]);

  await select("manual-2");
  assert.ok(await page.getByRole("button", { name: "Remove district" }).isDisabled());
  assert.match(await $("#remove-reason").innerText(), /fixed site/);
  const repositioned = await plan(() => click("Reposition"));
  assert.deepEqual(requests.at(-1).management.release_fixed, ["manual-2"]);
  assert.deepEqual(requests.at(-1).management.reposition, ["manual-2"]);
  assert.ok(!Object.hasOwn(repositioned.management.state.options.fixed, "manual-2"));
  assert.ok(await page.getByRole("button", { name: "Remove district" }).isEnabled());
  await click("Undo");
  assert.deepEqual(await save(), saved);

  await $("#limits summary").click();
  await $('[data-field="raw.iron-ore"]').fill("1800");
  const short = await generate(422);
  assert.equal(short.targets["iron-plate"].deficit, "600");
  assert.equal(short.targets["electronic-circuit"].deficit, "300");
  assert.deepEqual(position(site(short, locked)), position(held));
  assert.match(await $("#inspector").innerText(), /HTTP 422[\s\S]*short by 600/);
  await shot("management-shortages");
  await click("Undo");
  assert.deepEqual(await save(), saved);

  // A too-large request is rejected with HTTP 400 and cannot replace the last accepted save.
  await add("electronic-circuit", "1000000", 400);
  assert.match(await $("#feedback").innerText(), /HTTP 400.*Previous plan kept/);
  assert.deepEqual(await save(), saved);

  // Accept a partial proposal on the same map, then undo it back to the complete factory.
  const partial = await add("electronic-circuit", "4500");
  assert.equal(partial.status, "partial");
  assert.ok(partial.gaps.unplaced.some((g) => g.district === "manual-4"));
  assert.deepEqual(position(site(partial, locked)), position(held));
  assert.match(await $("#inspector").innerText(), /without a site/i);
  await shot("management-partial");
  await click("Undo");
  assert.deepEqual(await save(), saved);

  // Delay one real response across cancellation and a newer accepted edit.
  let release, arrived;
  const pending = new Promise((resolve) => { release = resolve; });
  const waiting = new Promise((resolve) => { arrived = resolve; });
  await page.route("**/api/engine/plan", async (intercept) => {
    const op = intercept.request().postDataJSON().management?.operation;
    if (op?.rate !== "901") return intercept.continue();
    const response = await intercept.fetch();
    arrived();
    await pending;
    await intercept.fulfill({ response }).catch(() => {});
  });
  await $("#district-rate").fill("901");
  await click("Add district");
  await waiting;
  await click("Cancel");
  const newer = await add("electronic-circuit", "450");
  const newerSave = await save();
  release();
  await page.unrouteAll({ behavior: "wait" });
  assert.deepEqual(await save(), newerSave);
  assert.deepEqual(newerSave.management.districts, newer.management.state.districts);
  assert.deepEqual(savedSite(newer, locked).point, position(held));
  assert.deepEqual(errors, []);

  console.log("Locked footprint, adds, duplicate surplus, removal, undo/redo, drag, rotation, routes, save/reload, HTTP 422, HTTP 400, partial, and stale response passed.");
}

(async () => {
  const executablePath = process.env.CHROME_PATH;
  const browser = await chromium.launch(executablePath ? { executablePath } : { channel: "chrome" });
  try {
    console.log("Chromium", browser.version());
    await verify(browser);
  } finally { await browser.close(); }
})().catch((error) => { console.error(error); process.exitCode = 1; });

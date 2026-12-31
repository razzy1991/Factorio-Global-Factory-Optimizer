// Optional live acceptance check. Run from the repository root with both services up.
// Uses a fresh external Chrome profile and only synthetic maps. See README.md.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { readFileSync } = require("node:fs");
const { chromium } = require("playwright");

async function verify(browser) {
  const page = await browser.newPage({ viewport: { width: 1540, height: 950 },
    deviceScaleFactor: process.argv.includes("--screenshots") ? 2 : 1 });
  const belts = process.argv.includes("--belts");
  if (belts) await page.route("http://127.0.0.1:8765/**", (route) =>
    route.continue({ url: route.request().url().replace(":8765/", ":8865/") }));
  page.setDefaultTimeout(12000);
  const errors = [], dialogs = [];
  page.on("pageerror", (e) => { errors.push(e.message); console.error(e.message); });
  page.on("dialog", (d) => { dialogs.push(d.message()); return d.accept(d.type() === "prompt" ? "plastic-bar" : undefined); });
  const button = (name) => page.getByRole("button", { name, exact: true }).click();
  const field = (name, value) => page.locator(`[data-field="${name}"]`).fill(String(value));
  const ready = () => page.waitForSelector("#submit-row button:enabled");
  const open = async () => {
    await page.goto(belts ? "http://127.0.0.1:8866/" : "http://127.0.0.1:8766/");
    await page.waitForSelector("#health[data-state=ok]");
  };
  const sample = async () => { await open(); await page.click("#empty-sample"); await ready(); };
  const shot = async (name) => {
    if (process.argv.includes("--screenshots")) await page.screenshot({ path: `${__dirname}/screenshots/${name}.png` });
  };
  const plan = async (action = () => page.click("#submit-row button"), code = 200) => {
    const response = page.waitForResponse((r) => r.url().endsWith("/api/engine/plan") && r.request().method() === "POST");
    await action();
    const r = await response, result = await r.json();
    assert.equal(r.status(), code, result.error?.message);
    await page.waitForSelector("#save:enabled" + (code === 400 ? ", #feedback.bad" : ""));
    return result;
  };
  const file = (data) => ({ name: "test.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(data)) });
  const save = async (id) => {
    const pending = page.waitForEvent("download");
    await page.click(id);
    return JSON.parse(readFileSync(await (await pending).path()));
  };
  const bank = "iron-plate-3";
  const site = (result) => result.placements.find((p) => p.id === bank);
  await sample();
  const ref = await plan();
  assert.equal(ref.status, "complete");
  assert.equal(ref.requirements.products["iron-plate"].gross_required, "2700");
  assert.equal(ref.instances.length, 6);
  assert.equal(ref.instances.filter((i) => i.id.startsWith("iron-plate-")).length, 3);
  assert.match(await page.innerText("#inspector"), /schematic/i);
  if (belts) {
    assert.equal(ref.targets["electronic-circuit"].requested, "900");
    const report = page.locator("#belt-report"), number = (text) => Number(text.replaceAll(",", ""));
    // Finished once the other tiers are compared.
    const generate = async () => {
      await button("Generate Belt Routes");
      await page.waitForSelector("#belt-comparison table");
      const rows = await report.locator(":scope > article").allInnerTexts();
      const connected = rows.map((r) => number(r.match(/Connected ([\d,.]+)/)[1]));
      return { rows, total: connected.reduce((n, r) => n + r, 0),
        tiers: (await report.locator("tbody tr").allInnerTexts()).map((r) => r.split("\t").map((c) => c.trim())) };
    };
    const comparison = [["Basic", "900", "1,800 / 2,250", "450 belt capacity"], ["Fast", "1,800", "2,250 / 2,250", "none"],
      ["Express", "2,700", "2,250 / 2,250", "none"]];
    assert.deepEqual(await page.locator("#belt-tier option").allInnerTexts(),
      ["Basic · 900/min", "Fast · 1,800/min", "Express · 2,700/min"]);
    assert.equal(await page.inputValue("#belt-tier"), "Fast");
    await page.click("#focus-plan");
    const fast = await generate();
    console.log(await report.locator("p").allInnerTexts(), fast.rows);
    assert.equal(fast.total, 2250);
    assert.deepEqual(fast.tiers, comparison);
    assert.equal(fast.rows.filter((r) => /1 splitter/.test(r)).length, 1);
    assert.ok(fast.rows.some((r) => /270\/270, 270\/270, 270\/270, 270\/270, 270\/270 · busiest belt 1,350 of 1,800/.test(r)));
    assert.ok(fast.rows.every((r) => /unmet 0/.test(r)));
    await shot("belt-routes");
    const [, x, y] = fast.rows.join().match(/Merges into the belt from copper-plate-\d at (-?\d+), (-?\d+)/).map(Number);
    const area = await page.locator("#map").boundingBox();
    const zoomAt = async (x, y, clicks) => {
      await page.click("#fit");
      const fit = Math.min((area.width - 48) / 384, (area.height - 48) / 256);
      await page.mouse.move(area.x + area.width / 2 + x * fit, area.y + area.height / 2 + y * fit);
      for (let i = 0; i < clicks; i++) await page.mouse.wheel(0, -200);
      await page.waitForTimeout(300);
    };
    await zoomAt(x, y, 11);
    await shot("belt-splitter");
    await zoomAt(-33.5, -36.5, 10);      // where the copper route passes under the iron route
    await shot("belt-crossing");
    await button("Districts · " + ref.instances.length);
    await page.click('[data-id="electronic-circuit-1"]');
    await button("Zoom to district");
    await shot("belt-bridges");
    await page.selectOption("#belt-tier", "Basic");
    assert.equal(await report.innerText(), "");
    const basic = await generate();
    assert.equal(basic.total, 1800);
    assert.deepEqual(basic.tiers, comparison);
    const [short] = basic.rows.filter((r) => !/unmet 0/.test(r));
    assert.match(short, /450 unmet · Belt capacity · the belt into electronic-circuit-1 is full at 900 of 900\/min/);
    assert.match(short, /Fast \(1,800\/min\) connects all of it/);
    await page.click("#editor .close");
    await page.click("#focus-plan");
    await report.locator(".advice").scrollIntoViewIfNeeded();
    await shot("belt-tiers");
    // Tiers never move, resize or lock anything, and are not part of a saved plan.
    const kept = await save("#save");
    await page.selectOption("#belt-tier", "Express");
    assert.deepEqual(await save("#save"), kept);
    await generate();
    await page.uncheck("#show-belts");
    await page.check("#show-belts");
    await page.selectOption("#belt-tier", "Fast");
    assert.equal(await report.innerText(), "");
    await generate();
    await field("targets.0", 2700);
    assert.equal(await report.innerText(), "");
    // An edit while routing runs drops the unfinished job.
    await field("targets.0", 1800);
    await page.evaluate(() => {
      document.getElementById("generate-belts").click();
      const input = document.querySelector('[data-field="targets.0"]');
      input.value = "2700";
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await page.waitForTimeout(500);
    assert.equal(await report.innerText(), "");
    // Twice the circuits need three copper banks for two districts, so the middle bank feeds both.
    await field("targets.0", 1800);
    await field("targets.1", 1800);
    assert.equal((await plan()).status, "complete");
    const double = await generate();
    assert.equal(double.total, 4500);
    assert.ok(double.rows.every((r) => /unmet 0/.test(r)));
    const branch = double.rows.join().match(/Branches off the belt from copper-plate-2 at (-?\d+), (-?\d+)\. Together 900 of 1,800\/min\. Set the splitter's output priority to (?:left|right)/);
    assert.ok(branch, double.rows.join("\n"));
    await zoomAt(Number(branch[1]), Number(branch[2]), 11);
    await shot("belt-branch");
    assert.deepEqual(errors, []);
    return;
  }
  if (process.argv.includes("--spatial")) {
    const inspect = async (result, name) => {
      const circuit = result.placements.find((p) => p.id === "electronic-circuit-1");
      await button("Districts · " + result.instances.length);
      await page.click('[data-id="electronic-circuit-1"]');
      await button("Zoom to district");
      assert.equal(circuit.layout.status, "schematic");
      assert.match(await page.innerText("#inspector"), circuit.schematic ? /Ingredient limit/ : /selected assembling-machine-3/);
      await shot(name);
    };
    assert.equal(ref.placements.find((p) => p.schematic).schematic.repeats, 5);
    await inspect(ref, "spatial-repeats");
    const machine = page.getByLabel("Crafting machine", { exact: true });
    if (!await machine.isVisible()) await page.getByText("Machines & growth", { exact: true }).click();
    await machine.selectOption("assembling-machine-3");
    await inspect(await plan(), "spatial-fallback");
    assert.deepEqual(errors, []);
    return;
  }
  console.log("Sample bank", site(ref).layout.status, site(ref).layout.entities.length, "entities");
  await shot("workspace");
  await button("Districts · 6");
  await page.click('[data-id="electronic-circuit-1"]');
  await page.click(".references summary");
  await page.waitForSelector(".references canvas");
  await button("Zoom to district");
  await shot("workspace-reference");
  await page.selectOption(".references select", "processing-unit");
  assert.ok(!JSON.stringify(await save("#export")).includes("processing-unit"));
  await page.click("#fit");
  const box = await page.locator("#map").boundingBox();
  const scale = Math.min((box.width - 48) / 384, (box.height - 48) / 256);
  const move = (x, y) => page.mouse.move(box.x + box.width / 2 + x * scale, box.y + box.height / 2 + y * scale);
  const p = site(ref);
  await move(p.x + p.width / 2, p.y + p.height / 2);
  const moved = await plan(async () => {
    await page.mouse.down();
    await move(-105 + p.width / 2, 52 + p.height / 2);
    await page.mouse.up();
  });
  assert.equal(site(moved).x, -105);
  const turned = await plan(() => button("Rotate 90°"));
  assert.equal(site(turned).orientation, 90);
  await page.click("#undo");
  assert.match(await page.innerText("#editor"), /63 × 19 · 0°/);
  await page.click("#redo");
  await button("Lock");
  await button("Zoom to district");
  await shot("workspace-bank");
  const saved = await save("#save");
  assert.deepEqual(saved.decisions.locked, [bank]);
  assert.equal(saved.fixed[bank].orientation, 90);
  await field("targets.0", 2700);
  assert.equal(site(await plan()).x, saved.fixed[bank].x);
  await field("targets.0", 900);
  await plan(undefined, 400);
  await page.waitForSelector("#editor button:has-text('Unlock iron-plate-3')");
  await shot("workspace-lock");
  await page.click("#editor button:has-text('Unlock iron-plate-3')");
  assert.equal(site(await plan()), undefined);
  await sample();
  const restore = (data) => plan(() => page.setInputFiles("#plan-file", file(data)));
  await restore(saved);
  assert.deepEqual(await save("#save"), saved);
  const old = structuredClone(saved);
  old.format = "gfoe-planner/0.1";
  delete old.form.basis;
  delete old.form.supply;
  delete old.production_request.target_basis;
  delete old.production_request.existing_supply;
  old.districts = { "processing-1": old.districts[bank] };
  old.fixed = { "processing-1": old.fixed[bank] };
  old.decisions = { locked: ["processing-1"], manual: [], ore: {} };
  delete old.sizes;
  await restore(old);
  assert.ok(dialogs.some((text) => text.includes("locks (processing-1)")));
  const migrated = await save("#save");
  assert.deepEqual(migrated.decisions.locked, []);
  assert.deepEqual(migrated.form.targets, saved.form.targets);
  console.log("Reference, gallery, exports, drag, rotate, undo/redo, lock, HTTP 400, unlock, both save versions passed");

  await button("Gross / min");
  await field("targets.0", 2700);
  await page.click("#capacity summary");
  await field("supply.iron-plate", 600);
  await field("installed.copper-plate", 450);
  await field("committed.copper-plate", 150);
  const supply = await plan();
  assert.equal(supply.requirements.products["iron-plate"].existing_supply_used, "600");
  assert.equal(supply.requirements.products["copper-plate"].idle_capacity_used, "300");
  await sample();
  await page.click("#limits summary");
  await field("raw.iron-ore", 1800);
  await page.click("#capacity summary");
  await field("caps.electronic-circuit", 5);
  assert.equal((await plan(undefined, 422)).status, "infeasible");
  await page.click("#capacity summary");
  await shot("workspace-short");
  await sample();
  await button("Check item ID");
  assert.equal((await plan()).status, "partial");
  await button("Remove Iron plate");
  await button("Remove Electronic circuit");
  assert.equal((await plan(undefined, 422)).production, null);
  assert.match(await page.innerText("#inspector"), /Unsupported/);
  const partial = JSON.parse(readFileSync("experimental/gfoe/fixtures/engine/partial.request.json"));
  await open();
  await page.setInputFiles("input[type=file]:not(#plan-file)", file(partial.map));
  await ready();
  await field("targets.0", 4500);
  await field("targets.1", 450);
  await button("Check item ID");
  await field("targets.2", 60);
  assert.ok((await plan()).gaps.unplaced.length > 0);
  await page.waitForSelector(".unplaced button");
  await shot("workspace-partial");
  console.log("Gross, supply, idle, infeasible, unsupported, null 422, unplaced passed");
  assert.deepEqual(errors, []);
}

// Response body arrival through the second animation frame includes parse, validation,
// inspector layout and canvas drawing. Frame intervals include the display cadence.
async function benchmark(browser) {
  const page = await browser.newPage({ viewport: { width: 1540, height: 950 } });
  const source = "from experimental.gfoe.bench_engine import ask,REFERENCE; import json; print(json.dumps(ask(REFERENCE,2048,300)['map']))";
  const buffer = execFileSync("python", ["-B", "-c", source], { maxBuffer: 4000000 });
  for (const [iron, circuits, count] of [[1800, 900, 6], [9000, 4500, 28], [180000, 0, 200]]) {
    await page.goto("http://127.0.0.1:8766/");
    await page.setInputFiles("input[type=file]:not(#plan-file)", { name: "open.json", mimeType: "application/json", buffer });
    await page.waitForSelector("#submit-row button:enabled");
    await page.fill('[data-field="targets.0"]', String(iron));
    if (circuits) await page.fill('[data-field="targets.1"]', String(circuits));
    else await page.click('[aria-label="Remove Electronic circuit"]');
    const runs = [];
    for (let i = 0; i < 3; i++) {
      const result = await page.evaluate(async () => {
        performance.clearResourceTimings();
        const frame = () => new Promise(requestAnimationFrame);
        const completed = new Promise((resolve) => {
          const watch = new MutationObserver(() => {
            if (document.querySelector("[data-status], .failed, #feedback.bad:not([hidden])")) {
              watch.disconnect();
              resolve();
            }
          });
          watch.observe(document.querySelector("main"), { childList: true, subtree: true });
        });
        document.querySelector("#submit-row button").click();
        await completed;
        await frame();
        await frame();
        const end = performance.now();
        const entry = performance.getEntriesByType("resource").find((r) => r.name.endsWith("/api/engine/plan"));
        return { http: entry.duration, render: end - entry.responseEnd, status: document.querySelector(".state")?.innerText };
      });
      assert.ok(result.status.includes(count + " / " + count), result.status);
      runs.push(result);
    }
    const timings = await page.evaluate(async () => {
      const frame = () => new Promise(requestAnimationFrame);
      const map = document.getElementById("map");
      const intervals = async (a, b) => {
        let last = await frame();
        const times = [];
        for (let i = 0; i < 48; i++) {
          map.dispatchEvent(new KeyboardEvent("keydown", { key: i % 8 < 4 ? a : b }));
          const now = await frame();
          times.push(now - last);
          last = now;
        }
        return times.sort((x, y) => x - y);
      };
      const pan = await intervals("ArrowRight", "ArrowLeft");
      const zoom = await intervals("+", "-");
      return { pan, zoom };
    });
    const summary = (times) => [times[23], times[45]].map((v) => v.toFixed(1));
    console.log(count, "districts. HTTP, render ms", runs.map((r) => [Math.round(r.http), Math.round(r.render)]),
      "pan p50/p95", summary(timings.pan), "zoom p50/p95", summary(timings.zoom));
  }
}

(async () => {
  const executablePath = process.env.CHROME_PATH;      // another Chromium, if Chrome is not installed
  const browser = await chromium.launch(executablePath ? { executablePath } : { channel: "chrome" });
  try {
    console.log("Chrome", browser.version());
    if (process.argv.includes("--bench")) await benchmark(browser);
    else await verify(browser);
  } finally { await browser.close(); }
})().catch((e) => { console.error(e); process.exitCode = 1; });

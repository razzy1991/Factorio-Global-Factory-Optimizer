// Synthetic sample with the stand-in bank server on 8865 and GUI on 8866.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");

async function verify(browser) {
  const page = await browser.newPage({ viewport: { width: 1540, height: 980 } });
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  await page.route("http://127.0.0.1:8765/**", route =>
    route.continue({ url: route.request().url().replace(":8765/", ":8865/") }));
  page.setDefaultTimeout(12000);
  const $ = selector => page.locator(selector);
  const mode = value => page.selectOption("#overlay", value);
  const shot = async name => {
    if (process.argv.includes("--screenshots"))
      await page.screenshot({ path: `${__dirname}/screenshots/diagnostic-${name}.png` });
  };
  await page.goto("http://127.0.0.1:8866/");
  await page.waitForSelector("#health[data-state=ok]");
  await page.click("#empty-sample");
  const answer = page.waitForResponse(r => r.url().endsWith("/api/engine/plan") && r.request().method() === "POST");
  await page.click("#submit-row button");
  const plan = await (await answer).json();
  await page.waitForSelector("#overlay");
  const summary = () => $(".counts").innerText();
  assert.equal(await page.inputValue("#overlay"), "normal");
  assert.match(await summary(), /On target 6/);
  await mode("production");
  await page.click("#focus-plan");
  await shot("production");
  const locate = $(".focus select");
  await locate.selectOption({ label: "Excess · electronic-circuit-1" });
  assert.match(await $("#editor").innerText(), /entities/);
  assert.match(await $("#findings .finding").innerText(), /requested 900 · installed 1,350 · achievable 900/);
  await page.selectOption("#view-mode", "district");
  await page.selectOption("#view-mode", "entity");
  await page.click("#editor .close");
  await mode("connectivity");
  assert.match(await $("#findings").innerText(), /Generate Belt Routes/);
  await page.selectOption("#belt-tier", "Basic");
  await page.click("#generate-belts");
  await page.waitForSelector("#belt-comparison table");
  assert.match(await summary(), /Bottlenecks 1/);
  await $(".counts button").filter({ hasText: "Bottlenecks" }).click();
  assert.equal(await $("#overlay").inputValue(), "logistics");
  assert.match(await $("#findings .finding").innerText(), /Basic belt.*delivered unknown.*\n.*Belt capacity/s);
  await page.click("#focus-plan");
  await shot("logistics");
  // Click the center of a routed tile outside the districts on the fitted sample map.
  await page.click("#fit");
  const box = await $("#map").boundingBox();
  const scale = Math.min((box.width - 48) / 384, (box.height - 48) / 256);
  const { routeBelts, beltTiers } = await import("./src/belts.mjs");
  const { map } = require("./tests/belt-reference.json");
  const basic = routeBelts(plan, map, {}, beltTiers(900)[0]);
  const link = basic.rows.find(row => row.connected > 0);
  const tile = link.routes[0].path.find(t => !plan.placements.some(p =>
    t.x >= p.x - 2 && t.x < p.x + p.width + 2 && t.y >= p.y - 2 && t.y < p.y + p.height + 2));
  await page.mouse.click(box.x + box.width / 2 + (tile.x + .5) * scale, box.y + box.height / 2 + (tile.y + .5) * scale);
  assert.ok((await $("#findings .finding").innerText()).includes(link.from + " → " + link.to));
  await mode("connectivity");
  await $(".counts button").filter({ hasText: "Disconnected" }).click();
  assert.match(await $("#findings .finding").innerText(), /input|output/);
  await page.click("#focus-plan");
  await shot("connectivity");
  await page.selectOption("#belt-tier", "Fast");
  assert.match(await summary(), /Bottlenecks unknown/);
  await mode("placement");
  await page.click("#fit");
  const move = id => {
    const p = plan.placements.find(p => p.id === id);
    return page.mouse.move(box.x + box.width / 2 + (p.x + p.width / 2) * scale,
      box.y + box.height / 2 + (p.y + p.height / 2) * scale);
  };
  await move("iron-plate-3");
  await page.mouse.down();
  await move("iron-plate-2");
  await page.mouse.up();
  await page.waitForSelector("#feedback.bad");
  assert.match(await summary(), /Conflicts 1/);
  assert.match(await $("#findings .finding").innerText(), /overlaps/);
  await $(".counts button").filter({ hasText: "Conflicts" }).click();
  await shot("overlap");
  await page.keyboard.press("Escape");
  assert.match(await summary(), /Conflicts 0/);
  await mode("normal");
  assert.deepEqual(errors, []);
  console.log("Overlay switching, entity details, diagnostic focus, tier change and rejected drag passed.");
}
(async () => {
  const executablePath = process.env.CHROME_PATH;
  const browser = await chromium.launch(executablePath ? { executablePath } : { channel: "chrome" });
  try { await verify(browser); } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });

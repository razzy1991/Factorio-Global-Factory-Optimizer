// Run only against an empty temporary library. Synthetic diagrams, no real factory data.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { deflateSync, inflateSync } = require("node:zlib");
const { chromium } = require("playwright");

function line(label, count, machine, recipe, tier = "") {
  const entities = [];
  const put = (name, x, y, direction, extra) => entities.push({
    entity_number: entities.length+1, name, position: { x, y }, direction, ...extra,
  });
  for (let x = 0; x < count*4; x++) {
    for (const y of [0, 6, 12]) put(tier+"transport-belt", x+.5, y+.5, y === 6 ? 12 : 4);
  }
  for (let x = 1.5; x < count*4; x += 4) {
    for (const y of [3.5, 9.5]) {
      put(machine, x, y, 0, recipe ? { recipe } : {});
      for (const offset of [-2, 2]) put("inserter", x, y+offset, y < 6 ? 0 : 8);
      put("medium-electric-pole", x+2, y, 0);
    }
  }
  return { blueprint: { item: "blueprint", version: 2*2**48+2**32+25*65536, label, entities } };
}
const book = (label, ...blueprints) => ({ blueprint_book: { label, blueprints } });
const first = line("Electronic circuits", 5, "assembling-machine-2", "electronic-circuit");
first.blueprint.description = "Twin assembler rows with a shared center belt. Synthetic preview for checking spacing and direction.";
const second = line("Steam supply", 3, "steam-engine", null, "fast-");
second.blueprint.entities.push({ entity_number: 401, name: "example-pump", position: { x: 14, y: 6.5 } });
const sample = book("Workshop", book("Assembly", first,
  line("Copper cable", 4, "assembling-machine-1", "copper-cable", "fast-"),
  line("Gear wheels", 6, "assembling-machine-3", "iron-gear-wheel", "express-")),
  book("Science", line("Automation science", 4, "assembling-machine-2", "automation-science-pack"),
    line("Logistic science", 5, "assembling-machine-2", "logistic-science-pack", "fast-")),
  book("Smelting", line("Electric furnaces", 5, "electric-furnace"), line("Fast smelting", 6, "electric-furnace", null, "fast-")),
  book("Power", second));

async function verify(browser) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 920 } });
  page.setDefaultTimeout(6000);
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const $ = (name) => page.locator("#lib-"+name);
  const shot = async (name) => {
    await page.waitForFunction(() => document.querySelector("#lib-scale").textContent);
    if (process.argv.includes("--screenshots")) await page.screenshot({ path: `${__dirname}/screenshots/library-${name}.png` });
  };
  await page.goto("http://127.0.0.1:8766/");
  await page.click("#open-library");
  await page.getByText("0 unique · 0 originals", { exact: true }).waitFor();
  const chooser = page.waitForEvent("filechooser");
  await $("file").click();
  await (await chooser).setFiles({ name: "Starter kit.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(sample)) });
  await page.getByText(/8 imported/).waitFor();
  await $("paste").click();
  const copy = { blueprint: { ...first.blueprint, label: "Circuit strip" } };
  await $("input textarea").fill("0"+deflateSync(JSON.stringify(copy)).toString("base64"));
  await $("input .primary").click();
  await page.getByText(/1 duplicates/).waitFor();
  await $("report button").click();
  await page.waitForSelector("#lib-tools:visible");
  await shot("assembly");
  await $("filters input[type=search]").fill("strip");
  await page.waitForSelector("#lib-heading h2:text-is('Circuit strip')");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export .txt" }).click();
  const code = readFileSync(await (await download).path(), "utf8");
  assert.deepEqual(JSON.parse(inflateSync(Buffer.from(code.slice(1), "base64"))), copy);
  await $("clear").click();
  await $("filters select[name=source]").selectOption("Starter kit.json");
  await $("filters select[name=book]").selectOption('["Workshop","Power"]');
  await $("filters summary").click();
  await $("filters select[name=status]").selectOption("warning");
  await $("filters input[name=widthMax]").fill("20");
  await page.waitForSelector("#lib-heading h2:text-is('Steam supply')");
  await page.waitForSelector("#lib-tools:visible");
  await shot("footprints");
  const scale = await $("scale").textContent();
  await $("tools button").first().click();
  await page.waitForFunction((s) => document.querySelector("#lib-scale").textContent !== s, scale);
  const pixels = () => $("canvas").evaluate((c) => c.toDataURL());
  const before = await pixels();
  await $("canvas").hover();
  await page.mouse.down();
  await page.mouse.move(620, 380, { steps: 5 });
  await page.mouse.up();
  assert.ok(before !== await pixels());
  await $("close").click();
  await page.reload();
  await page.click("#open-library");
  await page.getByText("8 unique · 9 originals").waitFor();
  assert.deepEqual(errors, []);
  console.log("Library smoke passed in Chromium", browser.version());
}

(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try { await verify(browser); } finally { await browser.close(); }
})();

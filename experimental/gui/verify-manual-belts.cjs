// Optional live check of hand-drawn belts. Run from the repository root with a stand-in backend on 8865 that
// uses a NEW, temporary --blueprint-catalog, and this folder served on 8866. See README.md. Synthetic data only.
// Its gear mall is not a design the engine supports, so this script adds a port report in the shape that
// experimental/gfoe/API.md defines. verify-blueprint-production.cjs connects a belt to a port the engine reports.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { chromium } = require("playwright");

const entities = [];
const put = (name, x, y, direction = 0, more) => entities.push({ entity_number: entities.length + 1, name, position: { x, y }, direction, ...more });
for (let x = 0; x < 12; x++) put("transport-belt", x + .5, .5, 4);
for (const x of [1.5, 5.5, 9.5]) {
  put("inserter", x, 1.5);
  put("assembling-machine-2", x, 3.5, 0, { recipe: "iron-gear-wheel" });
  put("steel-chest", x, 5.5);
  put("medium-electric-pole", x + 2, 5.5);
}
const mall = { blueprint: { item: "blueprint", version: 2 * 2 ** 48 + 2 ** 32, label: "Gear mall", entities } };

async function verify(browser) {
  const { createGround, manualTiers, sitePorts } = await import("./src/manual-belts.mjs");
  const { beltTiers, routeBelts } = await import("./src/belts.mjs");
  const { findPath, occupancy } = await import("./src/belt-grid.mjs");
  const { obstruction } = await import("./src/placement.mjs");
  const map = JSON.parse(readFileSync(`${__dirname}/fixtures/map-result.json`)), [basic, fast] = manualTiers(900);
  const page = await browser.newPage({ viewport: { width: 1540, height: 950 }, deviceScaleFactor: process.argv.includes("--screenshots") ? 2 : 1 });
  page.setDefaultTimeout(12000);
  let reports = [];
  await page.route("http://127.0.0.1:8765/**", async (route) => {
    const url = route.request().url().replace(":8765/", ":8865/");
    if (!url.endsWith("/api/engine/plan") || route.request().method() !== "POST" || !reports.length) return route.continue({ url });
    const response = await route.fetch({ url });
    return route.fulfill({ response, json: { ...await response.json(), blueprints: reports } });
  });
  await page.addInitScript(() => {
    const Real = window.Worker;
    window.Worker = class extends Real {
      constructor(...args) { super(...args); this.addEventListener("message", ({ data }) => window.routed.push(data)); }
      postMessage(job) { window.routed = []; super.postMessage(job); }
    };
  });
  const errors = [], sent = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("dialog", (d) => d.accept());
  page.on("request", (r) => { if (r.url().endsWith("/api/engine/plan") && r.method() === "POST") sent.push(r.postDataJSON()); });
  const text = (id) => page.locator(id).innerText();
  const button = (name) => page.getByRole("button", { name, exact: true }).click();
  const shot = async (name) => {
    await page.waitForTimeout(150);
    if (process.argv.includes("--screenshots")) await page.screenshot({ path: `${__dirname}/screenshots/${name}.png` });
  };
  const plan = async (action) => {
    const [response] = await Promise.all([page.waitForResponse((r) => r.url().endsWith("/api/engine/plan") && r.request().method() === "POST"), action()]);
    assert.equal(response.status(), 200, await response.text());
    await page.waitForSelector("#save:enabled");
    return response.json();
  };
  const save = async () => {
    const [download] = await Promise.all([page.waitForEvent("download"), page.click("#save")]);
    return JSON.parse(readFileSync(await download.path()));
  };
  const belts = async () => (await save()).manual_belts ?? [];
  const screen = async (x, y) => {
    await page.click("#fit");
    const area = await page.locator("#map").boundingBox(), fit = Math.min((area.width - 48) / 384, (area.height - 48) / 256);
    return [area.x + area.width / 2 + x * fit, area.y + area.height / 2 + y * fit];
  };
  const tile = async ({ x, y }) => page.mouse.click(...await screen(x + .5, y + .5));
  const press = (name) => page.keyboard.press(name);
  const tool = async (on) => { if ((await page.getAttribute("#draw-belts", "aria-pressed") === "true") !== on) await page.click("#draw-belts"); };
  /** Clicks a path's corners and tunnel ends, as a player would. */
  const draw = async (path, tier = "Fast") => {
    await tool(true);
    await page.selectOption("#manual-tier", tier);
    await tile(path[0]);
    for (let i = 1; i < path.length; i++) {
      const t = path[i], next = path[i + 1];
      if (t.type === "output") { await press("u"); await tile(t); } else if (!next || t.type || next.direction !== t.direction || path[i - 1].direction !== t.direction) await tile(t);
    }
    await tile(path.at(-1));
    return (await belts()).at(-1);
  };
  const plain = (path) => path.map(({ x, y, direction, type }) => ({ x, y, direction, ...type && { type } }));
  const open = async () => {
    await page.waitForSelector("#health[data-state=ok]");
    await page.click("#empty-sample");
    await page.waitForSelector("#submit-row button:enabled");
  };

  await page.goto("http://127.0.0.1:8866/");
  assert.ok(await page.isHidden("#map-tools"));
  await open();
  let ref = await plan(() => page.click("#submit-row button"));
  
  // 1. A fast belt between two compatible district ports.
  const free = routeBelts(ref, map, {}, beltTiers(900)[1]);
  const link = free.rows.find((r) => r.from.startsWith("iron-plate") && r.to.startsWith("electronic-circuit") && r.routes.length);
  await press("b");
  const first = await draw(plain(link.routes[0].path));
  assert.deepEqual([first.id, first.owner, first.tier], ["belt-1", "player", "Fast"]);
  assert.deepEqual(first.path, plain(link.routes[0].path));
  assert.deepEqual([first.from, first.to], [{ site: link.from, kind: "out", item: "iron-plate" }, { site: link.to, kind: "in", item: "iron-plate" }]);
  assert.match(await text("#feedback"), /belt-1 · Connected/);
  assert.match(await text("#editor"), /Manual belt · only you change it[\s\S]*material verified[\s\S]*delivery unverified/);
  await press("Escape");
  await page.click("#focus-plan");
  await shot("manual-district");

  // 5. Automatic routes around it. Its link counts as connected and the belt is the same afterwards.
  const routes = async () => {
    await button("Generate Belt Routes");
    await page.waitForSelector("#belt-comparison table");
    return page.evaluate(() => window.routed[0]);
  };
  const around = await routes(), used = new Set(first.path.map((t) => `${t.x},${t.y}`));
  assert.ok(around.routes.length);
  assert.ok(around.routes.every((r) => r.path.every((t) => !used.has(`${t.x},${t.y}`))));
  assert.equal(around.rows.find((r) => r.from === link.from && r.to === link.to).manual, 900);
  assert.equal(around.totals.connected, free.totals.connected);
  assert.match(await text("#belt-report"), /Includes 900\/min over your belts/);
  assert.deepEqual(await belts(), [first]);
  await shot("manual-routes");

  // 3 and 4. Crossing it on the surface is refused, as is a tunnel that is too long. A legal one passes.
  const scene = (blueprints = []) => {
    const ports = sitePorts({ plan: ref, blueprints, basic: 900, tier: fast });
    return { ports, ground: createGround({ map, sites: ref.placements, blueprints, options: {}, ports }) };
  };
  const { ground } = scene(), at = (x, y, direction, type) => ({ x, y, direction, ...type && { type } });
  const crossing = first.path.flatMap((t, i, all) => {
    if (!i || !all[i + 1] || t.type || all[i - 1].direction !== t.direction || all[i + 1].direction !== t.direction) return [];
    const down = t.direction % 8 === 4, go = (n, type) => (down ? at(t.x, t.y + n, 8, type) : at(t.x + n, t.y, 4, type));
    const path = [go(-4), go(-3), go(-2, "input"), go(2, "output"), go(3), go(4)];
    const roomy = [-9, -8, -7, -6, -5, 5, 6, 7, 8, 9].every((n) => !ground.problem([go(n)], basic, [first]));
    return roomy && !ground.problem(path, basic, [first]) ? [path] : [];
  })[0];
  assert.ok(crossing, "nowhere to cross");
  await tool(true);
  await page.selectOption("#manual-tier", "Basic");
  await tile(crossing[0]);
  await tile(crossing.at(-1));
  assert.match(await text("#feedback"), /Overlaps belt-1.*Nothing was added/);
  await tile(crossing[1]);
  await press("u");
  const far = crossing[1].direction === 8 ? { x: crossing[1].x, y: crossing[1].y + 9 } : { x: crossing[1].x + 9, y: crossing[1].y };
  await tile(far);
  assert.match(await text("#feedback"), /Basic undergrounds span at most 4 tiles/);
  await press("Escape");
  assert.equal((await belts()).length, 1);
  const second = await draw(crossing, "Basic");
  assert.deepEqual(second.path, crossing);
  assert.match(await text("#feedback"), /belt-2 · Disconnected/);
  await press("Escape");

  // 7. Undo and redo of drawing and deletion.
  await press("Control+z");
  assert.deepEqual(await belts(), [first]);
  await press("Control+y");
  assert.deepEqual(await belts(), [first, second]);
  await tile(crossing[0]);
  assert.match(await text("#editor"), /belt-2 · Disconnected/);
  await press("Delete");
  assert.deepEqual(await belts(), [first]);
  await press("Control+z");
  assert.deepEqual(await belts(), [first, second]);
  await press("Control+y");
  await press("Control+z");

  // 2. Place a blueprint. Without a report its belt line is only a neighbor. With a verified port it connects.
  await page.click("#open-library");
  await page.getByText(/^(0 unique · 0|1 unique · 1) originals$/).waitFor();
  await page.click("#lib-paste");
  await page.fill("#lib-input textarea", JSON.stringify(mall));
  await page.click("#lib-input .primary");
  await page.getByText(/1 imported/).waitFor();
  await page.locator("#lib-list button", { hasText: "Gear mall" }).click();
  await page.waitForSelector("#lib-tools:visible");
  const size = { width: 12, height: 6 }, source = scene().ports.find((p) => p.kind === "out" && p.items[0] === "iron-plate" && p.site !== link.from);
  const report = (b, more) => ({ ...b, blockers: [], product: "iron-gear-wheel", installed: "0", operating: "0", inputs: {}, operating_inputs: {}, ports: [{ instance: b.id, kind: "in", medium: "belt",
    items: ["iron-plate"], position: [b.x, b.y + .5], normal: [-1, 0], capacity_per_min: "900", status: "verified", ...more }] });
  const reach = (b) => {
    const grid = occupancy(map, [...ref.placements, b], { manual: { belts: [first, second].map((m) => ({ ...m, underground: manualTiers(900).find((t) => t.name === m.tier).underground })), ends: [] } });
    const lane = source.lane, [dx, dy] = [lane[1].x - lane[0].x, lane[1].y - lane[0].y];
    return findPath({ strip: lane, x: lane[3].x + dx, y: lane[3].y + dy, dir: source.dir }, { strip: [{ x: b.x - 1, y: b.y }], x: b.x - 2, y: b.y, dir: 3 }, grid, { left: 20000, each: 20000 }, fast).path;
  };
  let spot, way;
  for (let d = 12; d < 60 && !way; d += 4) for (const [dx, dy] of [[-d, -d], [-d, d], [0, -d], [0, d], [-d, 0], [d, d], [d, -d]]) {
    const b = { id: "blueprint-1", x: source.contact.x + dx, y: source.contact.y + dy, ...size };
    const wide = { x: b.x - 3, y: b.y - 3, width: b.width + 6, height: b.height + 6 };
    if (way || obstruction(map, wide, { sites: ref.placements, belts: [first, second] })) continue;
    way = reach(b);
    spot = b;
  }
  assert.ok(way, "no room for the blueprint");
  const center = (b) => [b.x + b.width / 2, b.y + b.height / 2];
  await button("Place on map");
  await page.mouse.click(...await screen(...center(spot)));
  let b = (await save()).blueprints[0];
  assert.match(await text("#editor"), /No verified belt ports/);
  const bare = await draw(plain(reach(b)));
  assert.match(await text("#feedback"), /belt-3 · Disconnected/);
  assert.equal(bare.to, null);
  await press("Escape");
  // A new plan may move unlocked districts. The belts stay, and the page names the ones that lost a connection.
  const placed = async () => (await save()).fixed, drawn = (list) => list.map((m) => [m.id, m.tier, m.path]), held = [link.from, link.to, source.site];
  const home = await placed(), mine = drawn(await belts());
  await plan(() => page.click("#submit-row button"));
  const moved = await placed();
  assert.deepEqual(drawn(await belts()), mine);
  assert.notDeepEqual(held.map((id) => moved[id]), held.map((id) => home[id]));
  assert.match(await text("#feedback"), /belt-\d.* lost a connection and stayed in place/);
  await press("Control+z");
  // Locked districts hold, and the plan carries the engine's report this time.
  for (const id of held) {
    const p = ref.placements.find((q) => q.id === id);
    await tile({ x: p.x + Math.floor(p.width / 2), y: p.y + Math.floor(p.height / 2) });
    await button("Lock");
  }
  reports = [report(b)];
  ref = await plan(() => page.click("#submit-row button"));
  for (const id of held) assert.deepEqual((await placed())[id], home[id]);
  assert.ok(sent.at(-1).options.reserved.length > 1, "belts must be reserved for the planner");
  const third = (await belts()).at(-1);
  assert.deepEqual(third.path, bare.path);
  assert.deepEqual(third.to, { site: "blueprint-1", kind: "in", item: "iron-plate" });
  await tile(third.path[Math.floor(third.path.length / 2)]);
  assert.match(await text("#editor"), /belt-3 · Connected[\s\S]*Gear mall \(Iron plate\)[\s\S]*rate at Gear mall is unknown/i);
  await button("Zoom to belt");
  await shot("manual-blueprint");

  // 6. Moving the blueprint leaves the belt where it is and breaks the connection.
  const drag = async (from, to) => {
    await page.mouse.move(...await screen(...from));
    await page.mouse.down();
    await page.mouse.move(...await screen(...to), { steps: 5 });
    await page.mouse.up();
  };
  const grab = center(b), away = [[3, 0], [0, 3], [0, -3], [3, 3]].find(([x, y]) => !obstruction(map, { ...b, x: b.x + x, y: b.y + y }, { sites: ref.placements, belts: [first, second, third] }));
  const start = await screen(...grab), end = await screen(grab[0] + away[0], grab[1] + away[1]);
  await page.mouse.move(...start);
  await page.mouse.down();
  await page.mouse.move(...end, { steps: 5 });
  await page.mouse.up();
  const shifted = (await save()).blueprints[0];
  assert.ok(shifted.x !== b.x || shifted.y !== b.y, await text("#feedback"));
  assert.deepEqual((await belts()).at(-1), third);
  await page.selectOption("#overlay", "manual");
  const list = () => page.locator("#findings select").innerText();
  assert.match(await list(), /Disconnected · belt-3/);
  await page.locator("#findings select").selectOption({ label: "Disconnected · belt-3 · iron-plate · " + source.name + " → open" });
  assert.match(await text("#findings .finding"), /No longer reaches the entry of Gear mall/);
  await button("Zoom to belt");
  await shot("manual-broken");
  await press("Control+z");
  assert.match(await list(), /Connected · belt-3/);

  // 9. Disconnected, connected and capacity-limited belts side by side.
  reports = [{ ...report(b, { capacity_per_min: "450" }), inputs: { "iron-plate": "900" } }];
  ref = await plan(() => page.click("#submit-row button"));
  const states = await list();
  for (const row of [/Connected · belt-1/, /Disconnected · belt-2/, /Insufficient capacity · belt-3/]) assert.match(states, row);
  assert.match(await text("#findings"), /Manual belt issues 2[\s\S]*delivery is unverified/);
  await page.click("#focus-plan");
  await shot("manual-diagnostics");

  // A tier change is the player's. One that a tunnel cannot span is refused.
  await tile(second.path[0]);
  await page.selectOption('[aria-label="Belt tier"]', "Express");
  assert.equal((await belts())[1].tier, "Express");
  await press("Control+z");

  // A drag draws one leg, and the last tile extends.
  const lane = (() => { for (let y = 100; y > -120; y--) for (let x = -170; x < 170; x += 5) {
    const path = Array.from({ length: 12 }, (_, i) => at(x + i, y, 4));
    if (!scene([b]).ground.problem(path, fast, [first, second, third])) return path;
  } })();
  await tool(true);
  const a = await screen(lane[0].x + .5, lane[0].y + .5), z = await screen(lane[7].x + .5, lane[7].y + .5);
  await page.mouse.move(...a);
  await page.mouse.down();
  await page.mouse.move(...z, { steps: 5 });
  await page.mouse.up();
  assert.equal((await belts()).at(-1).path.length, 8);
  await tile(lane[7]);
  await tile(lane[11]);
  await tile(lane[11]);
  assert.deepEqual((await belts()).at(-1).path, lane);
  assert.equal((await belts()).length, 4);
  await press("Escape");
  await button("Reverse");
  assert.deepEqual((await belts()).at(-1).path[0], at(lane[11].x, lane[11].y, 12));
  await press("Control+z");

  // 8. Save, reload and open again.
  const full = await save();
  assert.equal(full.format, "gfoe-planner/0.5");
  await page.reload();
  await open();
  const [response] = await Promise.all([page.waitForResponse((r) => r.url().endsWith("/api/engine/plan") && r.request().method() === "POST"),
    page.setInputFiles("#plan-file", { name: "p.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(full)) })]);
  assert.equal(response.status(), 200);
  await page.waitForSelector("#save:enabled");
  assert.match(await text("#feedback"), /Plan reopened/);
  assert.deepEqual(await save(), full);
  await page.selectOption("#overlay", "manual");
  assert.match(await list(), /Connected · belt-1[\s\S]*Disconnected · belt-2[\s\S]*Insufficient capacity · belt-3/);

  assert.deepEqual(errors, []);
  console.log("Manual belts: drawing, ports, tunnels, routing, moves, undo, diagnostics, save and reopen passed.");
}

(async () => {
  const executablePath = process.env.CHROME_PATH;
  const browser = await chromium.launch(executablePath ? { executablePath } : { channel: "chrome" });
  try { await verify(browser); } finally { await browser.close(); }
})().catch((error) => { console.error(error); process.exitCode = 1; });

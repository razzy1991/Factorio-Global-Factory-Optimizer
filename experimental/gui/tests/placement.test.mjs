import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { occupancy } from "../src/belt-grid.mjs";
import { blueprintAt, footprint, nextId, obstruction, reservedAreas, shortcut, turn, turnLayout, withLayout } from "../src/placement.mjs";

const load = (name) => JSON.parse(readFileSync(new URL(`../fixtures/${name}`, import.meta.url)));
const rect = (x, y, width, height, extra) => ({ x, y, width, height, ...extra });

test("four clockwise turns restore the site, and one each way cancels out", () => {
  for (const [width, height] of [[5, 2], [2, 5], [4, 4], [7, 3]]) {
    const start = rect(-3, 8, width, height, { orientation: 0, name: "Row" });
    let p = start;
    const seen = [];
    for (let i = 0; i < 4; i++) { p = turn(p); seen.push(p.orientation); }
    assert.deepEqual(seen, [90, 180, 270, 0]);
    assert.deepEqual(p, start);
    assert.deepEqual(turn(turn(start), -1), start);
    assert.equal(turn(start, -1).orientation, 270);
    assert.deepEqual([turn(start).width, turn(start).height], [height, width]);
  }
});

test("entities, floor tiles and directions turn clockwise with the blueprint", () => {
  // A splitter at the top left facing north, a belt at the bottom right facing east, in 4 × 3 tiles.
  const layout = {
    entities: [{ name: "splitter", x: 1, y: .5, width: 2, height: 1, direction: 0 },
      { name: "transport-belt", x: 3.5, y: 2.5, width: 1, height: 1, direction: 4 }],
    tiles: [{ name: "concrete", x: .5, y: 2.5, width: 1, height: 1 }],
  };
  const pick = ({ x, y, width, height, direction }) => [x, y, width, height, direction];
  const at = (angle) => turnLayout(layout, 4, 3, angle);
  assert.deepEqual(at(0), layout);
  assert.deepEqual(at(90).entities.map(pick), [[2.5, 1, 1, 2, 4], [.5, 3.5, 1, 1, 8]]);
  assert.deepEqual(at(180).entities.map(pick), [[3, 2.5, 2, 1, 8], [.5, .5, 1, 1, 12]]);
  assert.deepEqual(at(270).entities.map(pick), [[.5, 3, 1, 2, 12], [2.5, .5, 1, 1, 0]]);
  assert.deepEqual([at(90).tiles[0].x, at(90).tiles[0].y], [.5, .5]);
});

test("a fractional envelope grows to whole tiles and keeps entities on the grid", () => {
  const layout = { entities: [{ x: .5, y: .5, width: 1, height: 1, direction: 0 }], tiles: [{ x: 1, y: 1, width: 1, height: 1 }] };
  const shape = footprint({ box: [-2.5, 3, 1.5, 6], confidence: "estimated" }, layout);
  assert.deepEqual([shape.width, shape.height, shape.estimated], [5, 3, true]);
  assert.deepEqual([shape.layout.entities[0].x, shape.layout.entities[0].y, shape.layout.tiles[0].x], [1, .5, 1.5]);
  const exact = footprint({ box: [-2, 3, 2, 6], confidence: "verified" }, layout);
  assert.deepEqual([exact.width, exact.height, exact.estimated], [4, 3, false]);
  assert.deepEqual(exact.layout, layout);
});

const land = (terrain = [], structures = [], resources = []) => ({ resources, structures,
  terrain: [rect(0, 0, 32, 32, { kind: "generated" }), rect(32, 0, 32, 32, { kind: "generated" }), ...terrain] });

test("each kind of obstacle is refused by name", () => {
  const box = rect(10, 10, 4, 4), why = (map, more) => obstruction(map, box, more);
  assert.equal(why(land()), null);
  assert.equal(obstruction(land(), rect(30, 4, 4, 4)), null);      // across two scanned chunks
  assert.match(why(land([rect(13, 13, 1, 1, { kind: "water" })])), /water/i);
  assert.match(why(land([], [], [{ x: 10, y: 13, name: "iron-ore" }])), /ore|resource/i);
  assert.equal(why(land([rect(11, 11, 2, 2, { kind: "tree" }), rect(11, 11, 2, 2, { kind: "rock" })])), null);
  const cliff = land([rect(11, 11, 2, 2, { kind: "cliff" })]);
  assert.match(why(cliff), /cliff/i);
  assert.equal(why(cliff, { options: { allow_cliff_removal: true } }), null);
  assert.match(obstruction(land(), rect(62, 0, 4, 4)), /scanned/i);
  assert.match(why(land(), { sites: [rect(13, 13, 5, 5, { id: "iron-plate-1", status: "placed" })] }), /iron-plate-1/);
  assert.equal(why(land(), { sites: [{ id: "x", status: "unplaced", x: null, y: null, width: null, height: null }] }), null);
  assert.match(why(land(), { blueprints: [rect(8, 8, 3, 3, { id: "blueprint-1", name: "Mall" })] }), /Mall/);
  assert.match(why(land(), { options: { reserved: [rect(8, 8, 3, 3)] } }), /reserved/i);
});

test("structures keep the planner's clearance", () => {
  const box = rect(10, 10, 4, 4);
  const near = (kind, gap, name = "thing") => obstruction(land([], [rect(14 + gap, 10, 1, 1, { kind, name })]), box);
  for (const [kind, margin, name] of [["structures", 1], ["rails", 6], ["enemy_spawners", 8], ["entity_ghosts", 6, "curved-rail"], ["entity_ghosts", 1]]) {
    assert.match(near(kind, margin - 1, name), /clearance/i, kind);
    assert.equal(near(kind, margin, name), null, kind);
  }
  assert.equal(near("reserved", 0), null);
  assert.match(near("reserved", -1), /reserved/i);
});

test("placement and belt routing agree on every sampled rectangle of the synthetic map", () => {
  const map = load("map-result.json");
  const sites = [rect(-20, -20, 30, 20, { id: "a-1", status: "placed" })], reserved = [rect(40, 40, 9, 9)];
  let free = 0, refused = 0;
  for (const allow_cliff_removal of [false, true]) {
    const options = { allow_cliff_removal, reserved }, grid = occupancy(map, sites, options);
    for (let x = -199; x < 196; x += 7) {
      for (let y = -135; y < 132; y += 7) {
        const box = rect(x, y, 6, 5);
        let open = true;
        for (let i = 0; i < 30 && open; i++) open = grid.free({ x: x + i % 6, y: y + Math.floor(i / 6) });
        assert.equal(obstruction(map, box, { sites, options }) === null, open, `${x}, ${y}`);
        if (open) free++; else refused++;
      }
    }
  }
  assert.ok(free > 100 && refused > 100, `${free} free, ${refused} refused`);
});

test("IDs are never shared, hits use whole tiles, and only plain rectangles are reserved", () => {
  const list = [rect(0, 0, 3, 2, { id: "blueprint-1", name: "A", orientation: 90 }), rect(5, 0, 2, 2, { id: "blueprint-4", name: "B" })];
  assert.equal(nextId([]), "blueprint-1");
  assert.equal(nextId(list), "blueprint-5");
  assert.equal(blueprintAt(list, 2.9, 1.9)?.id, "blueprint-1");
  assert.equal(blueprintAt(list, 3, 1), null);
  assert.deepEqual(reservedAreas(list), [rect(0, 0, 3, 2), rect(5, 0, 2, 2)]);
});

test("shortcuts map to actions and stay quiet while typing, in the library and with modifiers", () => {
  const target = (selector) => ({ matches: (query) => query.split(", ").some((q) => q.startsWith(selector)) });
  const press = (key, more) => shortcut({ key, target: {}, ...more });
  assert.equal(press("r"), "clockwise");
  assert.equal(press("R"), "clockwise");                            // Caps Lock
  assert.equal(press("R", { shiftKey: true }), "counterclockwise");
  assert.equal(press("q"), "copy");
  assert.equal(press("Delete"), "delete");
  assert.equal(press("Escape"), "cancel");
  assert.equal(press("x"), null);
  for (const key of ["r", "q", "Delete", "Escape"]) {
    for (const held of ["ctrlKey", "altKey", "metaKey", "repeat"]) assert.equal(press(key, { [held]: true }), null);
    for (const tag of ["input", "select", "textarea"]) assert.equal(press(key, { target: target(tag) }), null);
    assert.equal(shortcut({ key, target: {} }, true), null);
  }
});

test("a placement keeps its rectangle and says why when the library cannot draw it", () => {
  const layout = { entities: [{ name: "pipe", x: .5, y: .5, width: 1, height: 1, direction: 0 }], tiles: [] };
  const p = rect(7, 8, 2, 5, { id: "blueprint-1", orientation: 90 }), shape = { width: 5, height: 2, layout };
  assert.deepEqual([withLayout(p, shape).layout.entities[0].x, withLayout(p, shape).lost], [1.5, undefined]);
  assert.equal(withLayout(p, shape).layout, withLayout(p, shape).layout);      // turned once, not every frame
  for (const [found, text] of [[undefined, /missing/i], [{ lost: "Library unavailable" }, /unavailable/], [{ ...shape, width: 6 }, /size/]]) {
    const out = withLayout(p, found);
    assert.match(out.lost, text);
    assert.equal(out.layout, undefined);
    assert.deepEqual([out.x, out.y, out.width, out.height], [7, 8, 2, 5]);
  }
});

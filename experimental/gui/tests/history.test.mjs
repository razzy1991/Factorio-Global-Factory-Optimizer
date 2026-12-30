import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createHistory } from "../src/history.mjs";
import { fixedSites, positionOf, rotate, same } from "../src/planner.mjs";
import { validatePlan } from "../src/schema.mjs";

const start = JSON.parse(readFileSync(new URL("../fixtures/plan-complete.json", import.meta.url)));
start.placements[0].orientation = 0;
start.placements[0].layout = { status: "schematic", entities: [{ name: "stone-furnace", x: 5, y: 5, direction: 0 }], reserves: [] };
const edit = (state, change) => {
  const plan = structuredClone(state.plan);
  plan.placements[0] = change(plan.placements[0]);
  return { plan, decisions: { locked: [], manual: [plan.placements[0].id], ore: {} } };
};
const move = (p) => ({ ...p, x: p.x + 7, y: p.y - 3 });

test("undo and redo step through a move and a rotation, restoring whole plans", () => {
  const history = createHistory(), states = [{ plan: start, decisions: { locked: [], manual: [], ore: {} } }];
  for (const [label, change] of [["move", move], ["rotate", rotate]]) {
    history.record(label, states.at(-1));
    states.push(edit(states.at(-1), change));
  }
  let now = states[2];
  const step = (kind) => { const { label, state } = history[kind](now); now = state; return label; };
  assert.equal(step("undo"), "rotate");
  assert.deepEqual(now, states[1]);
  assert.equal(step("undo"), "move");
  assert.deepEqual(now, states[0]);
  assert.equal(history.canUndo, false);
  assert.equal(step("redo"), "move");
  assert.equal(step("redo"), "rotate");
  assert.deepEqual(now, states[2]);
  assert.equal(history.canRedo, false);
  // Footprint, orientation and entities still agree in every restored plan.
  for (const { plan } of states) validatePlan(plan);
  const turned = now.plan.placements[0];
  assert.deepEqual([turned.width, turned.height], [start.placements[0].height, start.placements[0].width]);
  assert.deepEqual(fixedSites(now.plan, now.decisions)[turned.id], positionOf(turned));
});

test("a new edit after undo drops the redo branch", () => {
  const history = createHistory();
  history.record("a", 1);
  assert.equal(history.undo(2).state, 1);
  assert.equal(history.canRedo, true);
  history.record("b", 1);
  assert.equal(history.canRedo, false);
  assert.equal(history.undo(3).state, 1);
});

test("history is bounded, empties cleanly and ignores steps past either end", () => {
  const history = createHistory(3);
  for (let i = 0; i < 5; i++) history.record(`edit ${i}`, i);
  assert.deepEqual([history.undo(5).state, history.undo(4).state, history.undo(3).state], [4, 3, 2]);
  assert.equal(history.undo(2), null);
  assert.equal(history.canRedo, true);
  history.clear();
  assert.equal(history.redo(2), null);
  assert.deepEqual([history.canUndo, history.canRedo], [false, false]);
});

test("two rotations return to the recorded position, so neither step is lost", () => {
  const p = start.placements[0];
  assert.ok(!same(positionOf(rotate(p)), positionOf(p)));
  assert.deepEqual(rotate(rotate(p)), p);
});

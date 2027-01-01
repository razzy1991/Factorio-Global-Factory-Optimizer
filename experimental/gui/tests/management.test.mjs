import test from "node:test";
import assert from "node:assert/strict";
import { createHistory } from "../src/history.mjs";
import { addOperation, managementRequest, removalBlock, ownReserved } from "../src/management.mjs";

const plan = { management: { state: { guards: ["built-1", "protected-1"], options: {
  fixed: { "manual-1": {} }, ore: { "iron-plate-2": [1, 2] },
} } } };
const decisions = { locked: ["iron-plate-1"], manual: [], ore: {} };

test("district creation uses a supported catalog product and an exact positive rate", () => {
  const catalog = { products: { "iron-plate": {} } };
  assert.deepEqual(addOperation("iron-plate", "7.5", catalog), { action: "add", product: "iron-plate", rate: "15/2" });
  assert.throws(() => addOperation("plastic-bar", "900", catalog), /supported/);
  for (const rate of ["0", "-3", "1/0", ""]) assert.throws(() => addOperation("iron-plate", rate, catalog), /positive/);
});

test("locked, guarded, fixed and ore-assigned districts explain their removal block", () => {
  assert.match(removalBlock(plan, decisions, "iron-plate-1"), /Unlock/);
  assert.match(removalBlock(plan, decisions, "built-1"), /built/);
  assert.match(removalBlock(plan, decisions, "protected-1"), /protected/);
  assert.match(removalBlock(plan, decisions, "manual-1"), /fixed site/);
  assert.match(removalBlock(plan, decisions, "iron-plate-2"), /ore/);
  assert.equal(removalBlock(plan, decisions, "manual-2"), null);
});

test("undo and redo replay the matching opaque state without the historical operation", () => {
  const history = createHistory(), initial = { plan }, operation = { action: "duplicate", id: "iron-plate-1" };
  const state = { districts: { "manual-1": { explicit: true } } };
  const next = { plan: { management: { state } } };
  history.record("duplicate", initial);
  assert.deepEqual(managementRequest(plan.management.state, operation), { state: plan.management.state, operation });
  assert.deepEqual(managementRequest(history.undo(next).state.plan.management.state), { state: plan.management.state });
  assert.deepEqual(managementRequest(history.redo(initial).state.plan.management.state), { state });
});

test("reservations sent for blueprints never accumulate in the management state", () => {
  const area = (x) => ({ x, y: 0, width: 2, height: 2 });
  const plan = { status: "complete", management: { changed: [], state: { districts: {}, options: { fixed: {}, reserved: [area(1), area(5)] } } } };
  assert.deepEqual(ownReserved(plan, [area(1)]).management.state.options, { fixed: {}, reserved: [area(1)] });
  assert.deepEqual(ownReserved(plan).management.state.options.reserved, []);
  assert.equal(plan.management.state.options.reserved.length, 2);
  assert.deepEqual(ownReserved({ status: "complete" }, []), { status: "complete" });
});

// Undo and redo over whole accepted states, so sites, entities and estimates always move together.
export function createHistory(limit = 30) {
  let past = [], future = [];
  const step = (from, to, current) => {
    const entry = from.pop();
    if (!entry) return null;
    to.push({ label: entry.label, state: current });
    return entry;
  };
  return {
    /** Call once per accepted change, with the state from before it. */
    record(label, before) {
      past.push({ label, state: before });
      past = past.slice(-limit);
      future = [];
    },
    /** Both return {label, state}, or null at the end of the history. */
    undo: (current) => step(past, future, current),
    redo: (current) => step(future, past, current),
    clear() { past = []; future = []; },
    get canUndo() { return past.length > 0; },
    get canRedo() { return future.length > 0; },
  };
}

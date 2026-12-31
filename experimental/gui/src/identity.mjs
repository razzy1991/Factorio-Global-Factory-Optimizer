// Which build this is, and what it is connected to.
export const MILESTONE = "Belt 0.1";     // a test compares this with experimental/gfoe/api.py

export function identityText(health) {
  const { branch = null, commit = null } = health?.app ?? {};
  if (!commit) return { text: `M${MILESTONE}`, title: `Milestone ${MILESTONE}. Git branch and commit unavailable` };
  return {
    text: `M${MILESTONE} · ${commit.slice(0, 7)} · ${branch ?? "detached"}`,
    title: `Milestone ${MILESTONE}, ${branch ? `branch ${branch}` : "no branch"}, commit ${commit}`,
  };
}

const FAILURES = { unreachable: "backend not reachable", cancelled: "backend not responding" };

export function connection({ demo = false, health, error }) {
  if (demo) return { state: "", mode: "Demo mode", text: "backend not used" };
  const bad = (text) => ({ state: "bad", mode: "Connected mode", text });
  if (error) return bad(FAILURES[error.kind] ?? "backend answered incorrectly");
  if (!health.app) return bad("older backend running, restart it");
  if (health.app.milestone !== MILESTONE) return bad(`backend is milestone ${health.app.milestone}, restart it`);
  return { state: "ok", mode: "Connected mode", text: "backend ok" };
}

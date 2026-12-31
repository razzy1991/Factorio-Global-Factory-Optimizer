// Which build this is, and what it is connected to.
export const MILESTONE = "Belt 0.2b";     // a test compares this with experimental/gfoe/api.py

export function identityText(health) {
  const { branch = null, commit = null, game_data: data } = health?.app ?? {};
  const title = data ? `. Plans use exported game data, Factorio ${data.game_version}, SHA-256 ${data.sha256}` : "";
  if (!commit) return { text: `M${MILESTONE}`, title: `Milestone ${MILESTONE}. Git branch and commit unavailable${title}` };
  return {
    text: `M${MILESTONE} · ${commit.slice(0, 7)} · ${branch ?? "detached"}`,
    title: `Milestone ${MILESTONE}, ${branch ? `branch ${branch}` : "no branch"}, commit ${commit}${title}`,
  };
}

const FAILURES = { unreachable: "backend not reachable", cancelled: "backend not responding" };

export function connection({ demo = false, health, error }) {
  if (demo) return { state: "", mode: "Demo mode", text: "backend not used" };
  const bad = (text) => ({ state: "bad", mode: "Connected mode", text });
  if (error) return bad(FAILURES[error.kind] ?? "backend answered incorrectly");
  if (!health.app) return bad("older backend running, restart it");
  if (health.app.milestone !== MILESTONE) return bad(`backend is milestone ${health.app.milestone}, restart it`);
  const data = health.app.game_data;
  return { state: "ok", mode: "Connected mode", text: "backend ok" + (data ? `, Factorio ${data.game_version} game data` : "") };
}

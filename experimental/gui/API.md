# API notes for the GUI

The shared contract is `experimental/gfoe/API.md`, owned by the backend. This file records only what the GUI adds.

| | |
|---|---|
| GUI origin | `http://127.0.0.1:8766` |
| Backend address | `http://127.0.0.1:8765` |
| Contract version | `0.1` |
| Milestone | `MILESTONE` in [src/identity.mjs](src/identity.mjs) and `experimental/gfoe/api.py`. A test keeps them equal |

The backend must answer `OPTIONS`, `GET` and `POST` from the GUI origin, with the `Content-Type` request header allowed. Responses with status 400, 422 and 500 need the same CORS headers as 200, or the browser hides them and the GUI can only report that the backend is unreachable.

The backend address is set once, as `API_BASE` in [src/api.mjs](src/api.mjs). That file is the only one that sends requests to the backend.

Connected mode reads `GET /api/catalog` and posts to `/api/engine/plan`. The inspector reads `GET /api/layout-references` separately. References never enter the request, report or session. HTTP 422 can include null production and districts for unsupported goals. A 400 rejects the proposal and preserves the accepted plan.

**Save plan** downloads `factory-v02.gfoe.json` in `gfoe-planner/0.2` format. It stores the SHA-256 of the UTF-8 export text after BOM removal, the filename, typed form, exact production request, preferences, district recipes and machine identities, positioned rectangles by top left and orientation, manual choices, locks and selected ore anchors. Reopening checks every field and names the first wrong one, checks the map, rebuilds the request and replays positions through the server. Key order does not matter. Only versions 0.1 and 0.2 are recognized. Undo and redo history stays in memory. **Export report** keeps the older `gfoe-gui-export/0.1` reporting format and cannot be reopened as a save.

For 0.1 the map digest still has to match. After consent, restore compatible goals as net, machines, limits, capacities, growth, cliff preference and destinations. The old numbered IDs cannot safely identify repeated engine districts. Show the affected positions, locks and source choices before generating new sites. Cancel keeps the current plan. No file is written during migration.

On edits and 0.2 reopening, all placed districts go in `options.fixed`. Replan holds manual and locked sites, rechecks their identities and locked dimensions and lets automatic sites move. A rejected held site can be explicitly released by ID before trying again. Explicit repositioning releases one site. Each request resends the manual `options.ore` anchors. Only accepted responses replace the plan.

## Hand-drawn belts

**Saves.** A plan with hand-drawn belts is saved as `gfoe-planner/0.5`, which adds `manual_belts`. Without any, the format is unchanged, and 0.1 to 0.4 still open as before. Proposed routes are never saved.

```ts
type ManualBelt = {
  id: string,                              // unique belt-1, belt-2, ...
  owner: "player",
  tier: "Basic"|"Fast"|"Express",
  path: {x:int, y:int, direction:0|4|8|12, type?:"input"|"output"}[], // top-left tiles in order of flow
  from: null|{site:string, kind:"out", item:string|null},             // the port each end last touched
  to: null|{site:string, kind:"in", item:string|null}
}
```

**Plan requests.** Straight runs go to the planner as `options.reserved` rectangles. The engine needs no change.

**Blueprint ports.** The GUI reads `plan.blueprints[]` as specified in [PR #49](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/49). It uses only belt ports that are `verified` and have known items, on unblocked instances whose `blueprint` and `ref` match the placement. Ports follow a blueprint that was moved or turned since the plan.

## Placed blueprints in the plan request

The GUI sends `blueprints` as defined in the [engine contract](../gfoe/API.md#blueprint-production-integration-v01) and expects a report for each one.

- **Generate** and **Replan factory** send every placed blueprint. District edits, and reopening a save, send only those the current plan already reported on. The others go in `options.reserved`, so an edit never changes production by surprise.
- A report belongs to a placement when `id`, `blueprint`, `ref` and `annotation` match. Position and orientation may differ.
- Saves add two optional fields to 0.4 and 0.5: `blueprints[].annotation`, and `counted_blueprints: string[]`, the placement IDs the plan reported on. Without the second, none are counted.

**Saved revision.** Opening the picker reads `GET /api/blueprints/{id}/{ref}/annotations` for the placed copy. The backend returns `{key, usable, product, rate}[]` newest first for the active game data. Unusable rows are disabled. Choosing a row or entering a key updates the same placement field. **Original settings** clears the key. A failed read offers Retry and keeps manual entry available.

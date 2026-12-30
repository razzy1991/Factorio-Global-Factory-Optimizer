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

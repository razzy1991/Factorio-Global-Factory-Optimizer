# API notes for the GUI

The shared contract is `experimental/gfoe/API.md`, owned by the backend. This file records only what the GUI adds.

| | |
|---|---|
| GUI origin | `http://127.0.0.1:8766` |
| Backend address | `http://127.0.0.1:8765` |
| Contract version | `0.1` |

The backend must answer `OPTIONS`, `GET` and `POST` from the GUI origin, with the `Content-Type` request header allowed. Responses with status 400, 422 and 500 need the same CORS headers as 200, or the browser hides them and the GUI can only report that the backend is unreachable.

The backend address is set once, as `API_BASE` in [src/api.mjs](src/api.mjs). That file is the only one that sends requests to the backend.

**Save plan** writes `gfoe-planner/0.1` locally. It stores the SHA-256 of the UTF-8 export text after BOM removal, the filename, typed form, exact production request, preferences, district recipes and machine identities, positioned rectangles by top left and orientation, manual choices, locks and selected ore anchors. Reopening checks the map, rebuilds the request and replays positions through the server. Undo history stays in memory. **Export report** keeps the older `gfoe-gui-export/0.1` reporting format and cannot be reopened as a save.

On edits and reopening, all placed districts go in `options.fixed`. Generate keeps manual and locked sites fixed. A changed production request holds all sites for validation, including a check for recycled district IDs. Explicit repositioning releases one site. Each request resends the manual `options.ore` anchors. Only accepted responses replace the plan.

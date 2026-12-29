# API notes for the GUI

The shared contract is `experimental/gfoe/API.md`, owned by the backend. This file records only what the GUI adds.

| | |
|---|---|
| GUI origin | `http://127.0.0.1:8766` |
| Backend address | `http://127.0.0.1:8765` |
| Contract version | `0.1` |

The backend must answer `OPTIONS`, `GET` and `POST` from the GUI origin, with the `Content-Type` request header allowed. Responses with status 400, 422 and 500 need the same CORS headers as 200, or the browser hides them and the GUI can only report that the backend is unreachable.

The backend address is set once, as `API_BASE` in [src/api.mjs](src/api.mjs). That file is the only one that sends requests to the backend.

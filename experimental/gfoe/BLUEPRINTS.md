# Blueprint Catalog Importer v0.1

For local annotations and explicit production layout selection, see
[Blueprint annotations](intelligence/README.md#blueprint-annotations).
For hand-placed instances see [Blueprint production integration](API.md#blueprint-production-integration-v01).

[Run GFOE](../gui/README.md#run) and open **Blueprint Library** in the workspace header.
The panel uses the local backend even in demo mode. Choose **Import files** for
one or more UTF-8 exchange strings or decoded JSON documents. **Paste string**
also accepts JSON and lets you name the source. Each document should have a
`blueprint` or `blueprint_book` root. The HTTP request and expanded string
limits are each 64 MiB. Books may nest 100 levels deep.

The import report separates added designs, duplicate occurrences, unsupported
entries and failures. Expand a report for the affected book paths and slots.
A bad string or invalid JSON stops that file. Invalid individual blueprints and
planner entries leave their valid siblings available.

Search covers names, descriptions and entity names across all original copies.
Library and book selectors include descendants. Filters use inclusive bounds.
Results show up to 50 distinct designs per page. Pick an original copy in
the details panel before copying or exporting. **Export .txt** writes a
standalone Factorio string. JSON keys, whitespace and compression can change.
The decoded blueprint, including its own version, numbering, coordinates,
icons, configuration and unfamiliar properties, stays intact.

## Private storage

The backend creates `~/.gfoe/blueprints.sqlite3` on first library access.
Use `--blueprint-catalog PATH` at backend startup for an independent library.
The HTTP API accepts file contents and a display name, never a filesystem path
to read. Keep input books, the database and its side files private. The database
is local and unencrypted. Back it up with the service stopped.

SQLite schema version 1 stores each occurrence with compressed original and
preview data. Reimporting the same source, book path, slot and payload refreshes
geometry without adding copies. Changing the payload preserves the previous
copy. Imports append to the library. They don't synchronize deletions.
A different database version is rejected. Catalog entries are independent of
saved plans and the production layout catalog.

## Python read contract

```python
from experimental.gfoe.blueprints import BlueprintCatalog

library = BlueprintCatalog()
report = library.import_text("Starter kit", text)
for row in library.entries():
    if row["source"] == "Starter kit":
        item = library.get(row["id"], row["ref"])
        original = item["original"]["blueprint"]
        local_entities = item["layout"]["entities"]
        exchange_string = library.export(row["id"], row["ref"])
        break
```

- `entries()` returns one summary per original occurrence. Group by `id`
  for unique designs. `ref` identifies a specific source copy, including
  its path, slots, metadata and original payload. `get(id)` and `export(id)`
  default to the earliest copy. `get` returns independent decoded values
  with the summary, `sources` (all matching summaries), `original` and `layout`.
- Summaries include `name`, `description`, `source`, `path` (book labels),
  `slots` (book indexes with array order as fallback), packed `version`,
  `major`, `entity_count`, `tile_count`, `entity_types` and `recipes`.
  Both inventories count occurrences by name. A missing version can inherit
  the enclosing book version. `status` is `ok` or `warning` for the import.
  Read `warnings` before using the geometry. A successful parse carries no
  guarantee that Factorio will accept a blueprint.
- `id` equals `fingerprint`, a SHA-256 digest of canonical content.
  Ignore external provenance, label, description, icons, joint translation
  of entities and tiles, entity order and numbering. Remap legacy connections,
  neighbours, wires, schedule locomotives and rolling stock links.
  Keep versions, recipes, modules, snapping, configuration, relative geometry
  and other properties significant. This is conservative. Tied, overlapping
  entities with identical configuration and differently ordered links may
  remain separate. Store future analysis separately by ID and analysis version.
  Use the reference too for results tied to a particular original.
- `layout(id, ref)` returns only the normalized preview. Entity rows carry
  original entity number as `id`, name, optional recipe, center `x,y`, oriented
  `width,height`, `direction` and `confidence`. Tile rows use centers too.
  The original `box` is [left, top, right, bottom] with exclusive upper bounds,
  including floor tiles. Add left and top to local centers to undo the translation.
  Directions are in sixteenths of a turn clockwise from north. Only the layout
  doubles 1.x directions. Missing or unsupported versions assume 2.x and warn.
- `import_text` returns `encountered` (leaves), `imported`, `added`, `duplicates`,
  `unsupported`, `failed`, `diagnostics`, total `unique`, elapsed `seconds` and
  database `bytes`. Per-import diagnostics are returned to the caller.
  Successful rows retain their warnings across restarts.

## Footprint limits

The backend uses tile dimensions from the selected `--game-data` snapshot
when available, otherwise the common base rectangles in [footprints.py](footprints.py).
Reimport after changing the snapshot to refresh stored dimensions.
Verified means the cardinal tile dimensions are known under these assumptions.
Legacy, diagonal, continuous orientation and custom rail shapes are estimates.
Unknown sizes use a flagged 1×1 square. A single uncertain entity makes the
whole envelope estimated. Gray slashed shapes show basic footprints and pink
ones mark missing dimensions. Hover for a name and dimensions. Pan by dragging,
zoom with the wheel, and use **Fit** to recenter.

These envelopes do not check collision masks, placement rules, wiring,
connections, throughput or operation. The original holds configuration for
subsequent inspection. The engine resolves explicitly supplied placements against this library.

## Verification

Run `python -B -m unittest experimental.gfoe.test_blueprints` at the root and
`node --test` in `experimental/gui`. For the optional graphical check, start
the backend on 8765 with **a new, temporary** `--blueprint-catalog` file and
serve `experimental/gui` on 8766. With Playwright and Chrome installed, run
`node experimental/gui/verify-library.cjs --screenshots` at the root.
It expects an empty database and imports synthetic examples.

[Assembly and duplicate selection](../gui/screenshots/library-assembly.png) ·
[Footprint warnings and filters](../gui/screenshots/library-footprints.png)

# Experimental factory planning architecture

> **Superseded by [GFOE architecture V2](GFOE_ARCHITECTURE_V2.md).** Retained for the experimental replay.

Keep production, placement and logistics calculations separate. Let one planner compare complete proposals and check their shared constraints. The [experiment](GFOE_RESEARCH_REPORT.md) shows why the first district must sometimes move before either district can supply the requested output.

## Data and authority

| Boundary | Owns | Output |
|---|---|---|
| [Replay adapter](experimental/gfoe/extract.py) | Format 2 map, v0.15.2 physical preview, patch membership, Construction v1 ports, catalog dimensions | Snapshot identity, ore stocks, station endpoints, exclusion masks and preparation layers |
| [World and request](experimental/gfoe/model.py) | Immutable snapshot, assumed rates, bounds, demand, frozen banks | Supply offers, rate ceilings and legal local layouts |
| [Coordinator](experimental/gfoe/solve.py) | Placement choices and shared budget | Ranked feasible pair, allocations, machine additions, reservations, rejected pair counts |
| [Independent check](experimental/gfoe/audit.py) | Recomputed balances, locks, budget and distance accounting | Valid proposal or error before output |

The save remains authoritative for existing assets. A preview is a hypothetical fixed overlay. Station endpoints give conditional supply locations. A player can pass a previous JSON proposal with `--prior` to simulate accepting and building it. The proposal carries the dataset with raw map hash, a digest of both fixture files, the request, placements by material and installed assembler counts. No command applies it to a save.

Material and bank index identify an owner and its row within that replay. Existing bodies and their gaps stay fixed. Only that owner may activate its spare. A new bank may occupy free land inside the requested area. An area change never revokes earlier reservations. Lower demand idles installed equipment. The model neither infers spare throughput from observed buildings nor grants demolition rights. Different captures require explicit reconciliation before carrying locks forward.

## One experimental terrain policy

The original checkpoint mask combined removable and protected objects. The new terrain sidecars rebuild the free mask from the same captures. Regeneration checks the original fixture contents. The screen uses the central 512 × 512 tiles, clipped to generated chunks and capture bounds.

- Protect water, deposits, enemy spawners and defenses, structures, ghosts, trains, rails, signals, stops, zones and the proposed station and track envelopes. Use conservative padding and block unknown space.
- Trees and rocks never affect ranks, costs or feasible land. Record intersecting tree cells and rock boxes on newly used ground. Cells indicate possible work because the exporter aggregates trees. Other freely removable scenery outside the recorded blocker layers stays free. Unknown infrastructure stays protected.
- Cliffs block placement by default. `--cliff-explosives` asserts technology and authorizes hypothetical removal. Record intersecting cliff boxes. No terrain is changed.

Use the same exclusions and separate clearance records when requesting smelter fits or railway checks. This prototype screens smelter rows against fixed rail reservations. It does not change the standalone smelter's tree exclusion, reroute the imported network or recalculate its clearance. The stable tools can still disagree with a proposal. Recheck their inputs before treating any site as buildable.

## Coordination and limits

Each rate interval produces two shortlists. A failed pair can release either flexible choice. Repairs visit each pair at most once per interval and keep the best incumbent. Cache terrain candidates only within a single world and cliff policy. Prior plans constrain new layouts before truncation. A time horizon here bounds ore supply. No clock advances during replanning.

For future integration, send the chosen boxes and material interfaces to the existing physical fitters. Return geometry identity, occupied boxes, directed service status, clearance, cost and any failure reason. Recheck the combined plan after any changed fit. Exclude a proved conflict only for the same snapshot and inputs. Preserve an unresolved status on search exhaustion. Keep modern right-hand dual track, measured spacing, station reservations, signals, approval locks and operational checks under railway ownership. The two replays have disconnected components and no verified sustained transport capacity.

The [earlier checkpoint](GFOE_CHECKPOINT.md) records source provenance and implementation discrepancies. It predates the clearance correction and completed comparison.

# Shared map exporter v0.1

[PR #54](https://github.com/razzy1991/Factorio-Global-Factory-Optimizer/pull/54) · Owner: Codex. [Installation, usage and provenance](../../integrations/map-exporter/README.md) · [Factorio 2.1 mod](../../integrations/map-exporter/map-exporter_0.6.0.zip)

GFOE hosts the shared FRO Format 2 exporter. Use the Nauvis toolbar for batched exports. The existing preview importer checks coverage and required protection layers. On a disposable seed 123 save, three headless RCON exports matched FRO 0.5.0 field for field. GFOE normalized the exports and passed three focused tests at `76febcc`. The GUI request and batch logic ran in a temporary Lua harness. Graphical interaction, screenshots, cancellation and mid-job reload still need manual checks. Radius 128 exceeds the GFOE preview limit. Machine settings and recipes are absent upstream.

Next: Harry reviews PR #54 and checks the GUI in Factorio.

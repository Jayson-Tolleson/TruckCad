# GeoParametric3D — Phase 10 CAD Interaction Patch

This is a conservative update to the working Phase 10 baseline.

- Keeps the existing **Shift + left-drag** blue dashed box-selection gesture.
- Adds Selection Manager awareness to the existing box: Part / Face / Edge / Vertex.
- Adds session-local **Ctrl+C / Ctrl+V** for independent part/feature copies in the document DAG.
- Preserves the Phase 10 New Sketch two-stage Commit Operation workflow, Pocket, Extrude, and existing workbenches.

See `docs/PHASE10_COPY_PASTE_SELECTION_MANAGER.md` for behavior, limitations, tests, and deployment commands.

## Pocket topology / cut-edge selection repair

A follow-up repair excludes periodic cylindrical surface seams from Fillet/Chamfer edge resolution, so clicks at circular pocket rim/seam junctions resolve to the real physical rim. It includes regression tests for Pocket -> Fillet -> Chamfer on the same B-Rep. See `docs/POCKET_TOPOLOGY_FILLET_SELECTION_REPAIR.md`.

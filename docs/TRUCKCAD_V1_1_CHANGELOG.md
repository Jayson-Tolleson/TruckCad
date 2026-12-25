# TruckCAD v1.1 change log

- Fixed re-open/import collision ID activation bug in `TruckCADManager.open_archive`.
- Synchronize extracted manifest project ID with the unique destination ID.
- Auto-load the latest completed project's STEP build after archive opening.
- Added `/api/importers/occt/batch` for one-operation multi-file CAD import.
- One undo snapshot and one geometry-stream broadcast per batch.
- Multi-select newly imported part IDs in the assembly tree and fit the full selection.
- Attach TruckCAD source-part records to their selected subsystem or named subassembly.
- Reuse existing HM290 / NP205 subassembly nodes when those subfolder names are selected.
- Create child assembly nodes for new subfolder names.
- Improved non-JSON/API error visibility in TruckCAD project-open requests.

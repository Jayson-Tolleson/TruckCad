# GeoParametric3D — Session / Upload / CSnap Patch

## User-facing changes

- Added `src/client/js/upload_panel.js`: a drag-and-drop file panel with file chooser, status/errors, and Open-vs-Import mode.
- **Open** replaces the current document with the uploaded model; **Import** adds the uploaded model as another part. Formats exposed by the panel match the current importer registry: XBF, STEP/STP, IGES/IGS, STL, OBJ, PLY, OFF, GLB/GLTF, and DAE.
- Wired the Session toolbar's New, Open, Save, Import, Undo, and Redo paths. Keyboard shortcuts Ctrl/Cmd+N, O, S, I, Z and Y use the same actions. The fallback ribbon also has working Session buttons.
- Added server-side full document snapshots for Undo/Redo (limited to 50 operations). Snapshot copying shares imported mesh arrays instead of duplicating the large buffers every time.
- Imported mesh parts now honor the same scale and translation fields as primitive parts.
- Fixed selection-filter commands so they are handled before the generic response/document-refresh path, which previously prevented Face/Edge/Vertex filters from activating.
- CSnap Vertex and Edge filters are exclusive: a miss no longer falls through to whole-part selection. Face picking groups coplanar tessellated triangles; edge picking prioritizes per-face boundary edges rather than triangle diagonals.
- Face/edge/vertex hover and selection use hit geometry from the part that was actually picked. The 2D overlay now highlights those sub-entities; whole-part highlighting remains separate. Fixed overlay canvas scaling after resize.

## Validation performed

- Python syntax compile passed for `src/core/document.py` and `src/server/app.py`.
- JavaScript syntax checks passed for the inline client module and the changed client modules.
- Node raycast checks passed for face grouping, boundary edge pick, vertex pick, exclusive-mode miss, per-part highlight payload, and CSnap-off part mode.
- CADDocument geometry checks passed for the 24-vertex / 36-index startup block, imported-mesh manifest output, imported transform handling, and combined geometry.

A live Quart route/browser integration test could not be run in the patching container because Quart is not installed there. Run it inside the project's `Jay` virtual environment after deploying this archive.

## Topology note

Face and edge picking here is a tessellation-based approximation for imported triangle meshes. Stable B-Rep topology IDs for true STEP faces/edges still require the importer to pass canonical topology mappings through to the client.

## Assembly / startup / on-screen recorder repair

- Corrected joint alignment and driving workflow wiring in the shared Assembly controller and Action Pane.
- Added saved-joint manager with drive and delete operations plus Python command transcripts.
- Prevented successful joint commits from enabling Commit Operation until two fresh viewport datums are selected.
- Full startup readiness now requires toolbar manifest + authoritative REST snapshot + WebSocket open + initial XBF FULL_SYNC frame.
- Preserved valid multi-part selection across document snapshots.
- Added Application Tab (full UI) capture and 3D Viewport-only capture, social aspect ratios, MP4 transcode/fallback handling.
- Updated feature/sketch tests to validate reusable Commit Operation semantics instead of the obsolete terminal “Committed” label.

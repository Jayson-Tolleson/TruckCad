# Phase 10 — Assembly, Startup, On-screen Recorder, and Commit Lifecycle Repair

## Baseline and compatibility

This package is based on `GeoParametric3D-Phase10-Imperial-Surfaces-Electrical`, not the experimental Phase 11 selection-gesture branch. It retains the Phase 10 two-stage New Sketch flow, working Extrude and Pocket paths, the Phase 10 Shift+drag selection manager, Ctrl+C/Ctrl+V, imperial defaults, surface tools, and unified Electrical toolbar.

## Assembly workflow

- Rigid, revolute, slider, cylindrical, planar, ball, and pin-slot joint buttons remain connected to the same `AssemblyOverlayController`.
- The controller is gated on full startup readiness. It cannot begin a joint pick until the toolbar manifest, REST document snapshot, and initial binary geometry sync are all ready.
- Picking Part A and Part B records each selected part, hit origin, hit normal, and subentity information. The server aligns the selected B datum to the selected A datum, applies the requested offset/flip, stores the joint and original datum data, and commits the result as an undoable document transaction.
- The Action Pane and Assembly toolbar use the same joint commit controller.
- The Action Pane includes an Existing Joints manager. It refreshes from the authoritative document, supports primary-axis drive for scalar-drive joint types, and can delete a saved joint. Drive and delete results include a Python reproduction snippet.
- A successful Action Pane joint commit restores the shared `Commit Operation` label but leaves the button disabled until a new pair of viewport datums is selected.

### Joint-drive scope

The current scalar drive helper supports slider and pin-slot translation, and revolute, cylindrical, and ball rotation around the stored primary joint axis. Rigid and planar joints are treated as fixed/no-scalar-drive in this manager. This is not yet a full multi-degree-of-freedom rigid-body constraint solver: moving Part A later does not automatically solve all connected assembly constraints, and ball/planar/cylindrical multi-axis motion remains a future solver expansion.

## Startup connection and readiness

The page no longer considers the application connected just because the WebSocket handshake opened. Full readiness requires all of:

1. A valid toolbar manifest.
2. A successful `/api/session/bootstrap` response containing the authoritative document and geometry manifest.
3. An open geometry WebSocket.
4. A valid initial XBF `FULL_SYNC` frame (`commandId == 0x01`).

The connection badge distinguishes an open socket waiting for geometry from a fully ready CAD session. Server-backed toolbar and assembly commands stay disabled until all prerequisites are satisfied. API and toolbar bootstrap fetches have bounded timeouts and report a useful error. Document refresh also preserves still-valid multi-part selections rather than collapsing them to the active part.

## On-screen MP4 recorder

The recorder offers two sources:

- **Application Tab (full UI):** uses browser tab/screen capture. In the browser picker, select **This Tab** to record the visible GeoParametric3D UI, including ribbon, viewport, and open panels. Browser chrome is not part of the tab capture.
- **3D Viewport only:** records the WebGL viewport plus its sketch/snap/trackball overlays.

Output sizes are 1920×1080 landscape, 1080×1920 portrait, and 1080×1080 square at 24/30/60 FPS for 10/15/30/60-second clips. The compositor preserves the source aspect with letterboxing where needed. Browser capture requires a secure context and an explicit user permission. Audio is disabled in this release.

MP4 output uses native browser MP4 recording when supported. Otherwise the browser records WebM and the Quart server transcodes it to H.264 MP4 with FFmpeg. The bootstrap response reports whether FFmpeg is installed. If conversion fails after capture, the recorder saves the actual WebM as a clearly named fallback; it never labels WebM as MP4.

## Commit Operation behavior

The Action Pane's generic successful command path remains reusable: results and the Python / Execution Transcript stay visible, and the button returns to `Commit Operation`. The recorder retains its `Start Recording` / `Stop Recording` labels. Multi-stage assembly joint commit also uses `Commit Operation`, but remains disabled until its next two-pick prerequisite is met.

## Verification performed in the build environment

- 82 Python unit tests passed.
- All 12 `scripts/test_*.mjs` frontend/workflow checks passed.
- All 5 inline JavaScript blocks in `src/client/index.html` passed `node --check`.
- JavaScript module syntax checks passed.
- `python -m compileall -q src` passed.
- `scripts/verify_distribution.py` passed.
- FFmpeg executable is present in the build container.

## Verification not performed

Quart is not installed in the build container, so the Quart HTTP route, live WebSocket handshake, live MP4 transcode endpoint, and actual browser screen-share prompt could not be exercised here. The user's deployed VM/browser must verify those runtime paths after installation. The VM must have FFmpeg installed if its browser only records WebM and MP4 export is required.

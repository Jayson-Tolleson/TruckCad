# GUI Unification Phase 11 — Marquee Selection and Feature Clipboard

Phase 11 adds a double-click-drag viewport marquee and internal CAD feature copy/paste while preserving the Phase 10 New Sketch two-stage Commit Operation flow and the verified Extrude/Pocket operations.

## Viewport drag-box interaction

The viewport uses a blue dashed rectangle. It does not replace ordinary camera navigation:

- **Fast double-click-drag:** click once, release, then press again at nearly the same screen location within 360 ms and 7 px; keep the second press held and drag to draw the marquee.
- **Double-click, then drag:** a normal double-click arms the marquee for up to 1.4 seconds; start the next drag within 14 px of the double-click location.
- **Ordinary left-drag:** continues to orbit the camera.
- **Alt+Click:** keeps the explicit orbit-pivot action.

The active selection filter is used for each marquee. The `1`, `2`, `3`, and `4` keys select Part, Face, Edge, and Vertex filters respectively (subject to the application's selection-filter toggle).

Selection direction follows common CAD conventions:

- **Left to right:** window selection; every projected vertex/edge endpoint of the selected entity must be inside the rectangle.
- **Right to left:** crossing selection; actual projected triangles or edge segments must intersect the rectangle. It does not select an object solely because its loose bounding box overlaps an empty region inside that box.

For Part/Face crossing selection, the controller uses triangle/rectangle intersection. For Edge crossing selection, it uses segment/rectangle clipping. Vertex selection uses projected vertex positions. The blue dashed overlay is drawn by the existing lightweight 2D viewport overlay; no additional WebGL scene is created.

Large meshes use compact typed arrays for cached projected vertex coordinates. Marquee bounds are accumulated iteratively rather than spreading potentially hundreds of thousands of points into `Math.min`/`Math.max`.

## Ctrl+C / Ctrl+V feature clipboard

The shortcuts use an internal application clipboard, not the operating-system text clipboard:

- **Ctrl+C / Cmd+C:** snapshot the selected model part/result IDs from the Feature History / DAG.
- **Ctrl+V / Cmd+V:** call the existing `EDIT_DUPLICATE` command with those IDs, create independent document parts, append `FEATURE_COPY` history nodes, and select/expand the new DAG result(s).
- Repeated paste steps the duplicate group by another 50 mm along X each time.
- If one or more Draft Objects are selected, the current clipboard behavior duplicates their parent sketch part as a group; it does not yet duplicate a Draft child entity independently.
- Text fields, selects, textareas, contenteditable regions, and active sketch drawing keep their normal keyboard behavior.

The document-level duplicate operation copies parameters and mesh buffers by value, remaps the copied feature history to new IDs, and creates a fresh topology root. If an exact OCP B-Rep cache is present, the server attempts a real translated B-Rep copy. If that cached shape copy cannot be made, it reports a warning rather than aliasing the source B-Rep handle; the independent document mesh/DAG copy is still created.

## Preserved workflows

- New Sketch remains two-stage: first **Commit Operation** activates the support/ghost plane; second **Commit Operation** hardens the sketch and hides a dedicated support plane.
- Provisional Draft Objects continue appearing in the DAG while drawing. Commit hardens them; Cancel rolls them back.
- Extrude remains the verified sketch-to-solid workflow.
- Pocket remains a verified sketch-driven B-Rep Boolean cut. Phase 11 does not change its executor.
- Existing Fillet and Chamfer B-Rep executors are retained.

## Verification

Run from the project root:

```bash
python -m unittest discover -s tests -p 'test_*.py' -v
node scripts/test_contextual_pane_host.mjs
node scripts/test_feature_command_workflow.mjs
node scripts/test_frontend_workbenches.mjs
node scripts/test_sketch_commit_action_pane.mjs
node scripts/test_sketch_dag_pocket.mjs
node scripts/test_sketch_live_dag_lifecycle.mjs
node scripts/test_sketch_plane_workflow.mjs
node scripts/test_marquee_selection.mjs
python scripts/verify_distribution.py
```

JavaScript source syntax can be checked with:

```bash
find src/client/js -name '*.js' -print0 | xargs -0 -n1 node --check
```

## Deployment boundary

Build-container tests cover document duplication, OCP B-Rep copy/translation, and viewport marquee geometry. The build container does not include the application's Quart web runtime and is not the user's live browser/VM. After installing, verify the actual HTTP command path and perform the UI gestures on the deployed VM.

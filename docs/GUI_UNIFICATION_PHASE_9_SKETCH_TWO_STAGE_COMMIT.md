# GUI Unification — Phase 10: Commit Operation Creates the Ghost Plane First

## Correct two-click interaction

The New Sketch command opens the support-plane chooser. The plane selection itself only configures the support. The user then presses the Action Pane's **Commit Operation** button twice across the sketch lifecycle:

1. **First Commit Operation:** create/activate the ghost support plane, align the viewport, and enter sketch drawing mode. The button remains enabled and keeps its original label.
2. Draw circles, rectangles, lines, arcs, polygons, etc. Draft objects continue synchronizing provisionally to the DAG.
3. **Second Commit Operation:** await `__gp3dCommitSketchSession()`, harden the provisional DAG nodes, hide a dedicated datum plane, refresh the document, and exit sketch mode.

The support-plane dropdown no longer activates the plane immediately on `change`; it configures the first commit action. This makes the first Commit Operation a real, awaited action instead of a disabled button.

For Custom Plane, the first click starts the planar-face picker; after a face is picked, the same button is available for the final sketch commit.

## Implementation

- Initial New Sketch form leaves Commit Operation enabled.
- `SKETCH_NEW` Action Pane handler checks whether a sketch session exists.
- Without a session, it calls `__gp3dActivateSketchPlane(formData)` and returns `status: continue`, preserving the button label and allowing the second click.
- With a session, it calls `__gp3dCommitSketchSession()` and awaits the server commit.
- Plane dropdown changes no longer start drawing mode.
- Commit and cancel retain the existing provisional DAG semantics.

## Verification

Run from project root:

```bash
python3 scripts/verify_distribution.py
for f in scripts/test_*.mjs; do node "$f" || exit 1; done
python3 -m compileall -q src tests scripts
python3 -m unittest discover -s tests -v
```

The VM/browser path still requires end-to-end verification against the live Quart service.

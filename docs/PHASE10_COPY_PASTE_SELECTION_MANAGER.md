# Phase 10 Interaction Additions: Feature Clipboard and Selection Manager Marquee

## Baseline and scope

This release is based on the working **Phase 10** project copy. It does not include the Phase 11 double-click-drag gesture or its broader viewport input changes. The existing Shift + left-drag rubber-band gesture and blue dashed overlay remain the activation mechanism.

The working Pocket command, Extrude workflow, New Sketch two-stage flow, live Draft Object DAG lifecycle, and existing workbenches are retained from Phase 10.

## Shift + drag with Selection Manager awareness

The existing gesture remains:

1. Hold Shift.
2. Press the left mouse button in the main viewport.
3. Drag the existing blue dashed selection rectangle.
4. Release to evaluate the box.

Selection behavior is now routed according to `InputController.currentFilter`:

| Active filter | Window selection (left to right) | Crossing selection (right to left) |
|---|---|---|
| Part | Existing Phase 10 part/AABB selection | Existing Phase 10 part/AABB crossing behavior |
| Face | Select coplanar face groups whose projected vertices are fully inside | Select face groups whose projected triangles intersect the box |
| Edge | Select boundary edges whose projected endpoints are both inside | Select projected boundary-edge segments intersecting the box |
| Vertex | Select projected mesh vertices inside the box | Select projected mesh vertices inside the box |

Face and edge groups use the same `InputController` topology grouping and sub-index conventions as click picking. Results are sent through `setSelectedEntities`, which calls the regular selection callback and keeps Action Pane selection, active part, and `/api/selection/state` in sync.

Crossing tests use bounded segment intersection (including collinear cases) so a segment lying on an infinite extension of a marquee boundary but outside its finite span is not selected accidentally.

### Selection representation notes

The viewport is selecting from the current tessellated render geometry. Face groups and boundary edges are those available to the existing mesh-based picker; they are not a new OpenCASCADE topology reconstruction pass. The active filter is honored, and selected entities use the same selection event contract as the existing click picker.

## Ctrl+C / Ctrl+V feature duplication

The keyboard clipboard is session-local and scoped to the open CAD document:

- **Ctrl+C / Cmd+C:** copies the currently selected part(s), or the parent sketch when one or more Draft Objects are selected.
- **Ctrl+V / Cmd+V:** calls the existing `EDIT_DUPLICATE` toolbar command to create new independent document parts.
- The new part has new part ID, topology entity UIDs, cloned feature-history IDs, and a terminal `FEATURE_COPY` DAG node.
- Mesh buffers and feature metadata are independently copied. Existing cached OpenCASCADE B-Reps are translated into a separate shape for the copy.
- The new copy is offset in X by 50 mm for the first paste, 100 mm for the second, etc.; source objects are not moved.
- The new copy/copies are selected and shown in the Feature History & DAG.
- Ctrl+V will not paste a stale clipboard into a different document. Key-repeat is ignored to avoid accidental duplicate bursts.
- Text inputs, selects, textareas, and content-editable controls retain their normal browser clipboard behavior.

Selecting a Draft Object currently copies its parent sketch as a group; this release does not duplicate a single primitive within a sketch into a separate sketch document.

## Server transaction behavior

`CADDocument.duplicate_part()` deep-copies the source part, creates fresh topology IDs, remaps copied feature dependencies and evaluated topology IDs, appends a `FEATURE_COPY` node, inserts the new part, selects its root solid topology, and advances the document sequence.

`EDIT_DUPLICATE` snapshots the document and cached B-Rep map before creating copies. If any source copy fails, the server restores the document/B-Rep snapshot and returns an error without retaining partial copies.

## Regression coverage

- `tests/test_document_duplicate.py`: part/mesh/metadata independence, topology ID remapping, feature DAG cloning, selection, and invalid source/offset validation.
- `scripts/test_clipboard_copy_paste.mjs`: Ctrl+C/V wiring, command dispatch, independent B-Rep transform, document-scoped clipboard, and `FEATURE_COPY` registration.
- `scripts/test_selection_manager_marquee.mjs`: face, edge, vertex window/crossing tests, selection callback propagation, collinear segment false-positive guard, and assertion that the Shift + left-drag activation condition remains intact.
- Existing Phase 10 Python, frontend, sketch lifecycle, Pocket, and feature command tests remain in the suite.

## Deployment

Install into the existing application directory with the included installer. Run as the application account (for example, `jayson_tolleson`) without `sudo`:

```bash
mkdir -p ~/staging/gp3d-phase10-interactions
unzip -q ~/Downloads/GeoParametric3D-Phase10-CtrlCV-SelectionManager.zip \
  -d ~/staging/gp3d-phase10-interactions
cd ~/staging/gp3d-phase10-interactions/GeoParametric3D-Phase10-CopyPaste-SelectionManager
bash scripts/install.sh "$HOME/GeoParametric3D"
```

Then restart the existing service:

```bash
sudo systemctl restart geoparametric3d.service
sudo systemctl status geoparametric3d.service --no-pager
```

This package is based on Phase 10; it is not a replacement for the rolled-back Phase 11 build. Build-environment tests do not substitute for a live browser/Quart verification on the target VM.

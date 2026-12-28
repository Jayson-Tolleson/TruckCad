# GUI Unification Phase 5 — Sketch Commit, Feature Executors, and OCP Compatibility

## Reported symptoms addressed

This release responds to three live-workstation failures:

1. Finished sketch drawings did not reliably produce Draft Objects under the Feature History & DAG, preventing circles and rectangles from being selected for later Extrude or Pocket operations.
2. Loft, Sweep, and Draft Angle could fall through the generic `FEATURE_*` dispatcher and report that no verified B-Rep executor existed.
3. Shell could fail when the deployed OCP binding did not export `TopTools_ListOfShape` from `OCP.TopTools`.

## Sketch input and DAG persistence

### Root cause

The sketch canvas supported both click-drag and two-click entity creation. Its `mouseup` handler committed any pending entity on the first release, even when the pointer had not moved. A normal first click therefore produced a zero-length circle/rectangle instead of leaving the first point pending. The server then correctly rejected the zero-radius/zero-area entity, so no sketch or Draft DAG children were committed.

### Repair

- A click-drag commits on pointer release only when the gesture exceeds the minimum size threshold.
- A stationary first click remains pending as the start point; the next click completes the entity.
- A second point too close to the first is ignored instead of creating a degenerate profile.
- Finish Sketch explicitly warns when an unfinished first point remains instead of silently saving an incomplete shape.
- `commit_sketch_to_document()` is the single persistence path. It normalizes legacy `RECTANGLE` entities to `RECT`, stores sketch UV entities and plane basis, creates the sketch display mesh, registers one `DRAFT_*` FeatureNode per entity, serializes the document and verifies that every expected Draft Object exists before reporting success.
- The commit endpoint restores the complete document snapshot on any failure; no partial sketch or orphan DAG node is retained.
- The Assembly Tree expands the committed sketch so the new Draft Objects are visible immediately after Finish Sketch.
- Extrude now honors independent Draft Object selection. Selecting one or more closed Draft Object children routes Extrude to their parent sketch and sends only those IDs to the server. With no Draft Object child selected, all closed profiles in the sketch remain available as the compatibility behavior. Open line/arc entities are rejected as solid extrusion profiles.
- The Python / Execution Transcript records the exact selected Draft Object IDs and emits a reproducible `extrude_committed_sketch()` command.

Supported persisted profile entities include circles, squares, rectangles, and closed polygons. Lines, arcs and open polylines are preserved as Draft Objects but are not closed solid profiles.

## Loft / Sweep / Draft Angle

### Loft

`FEATURE_LOFT` now reaches `loft_sketch_profiles()` and uses `BRepOffsetAPI_ThruSections` to create a real OpenCASCADE loft. This build requires two or more committed Sketch Parts, with exactly one closed profile in each section sketch. Section order is the current Feature History & DAG selection order.

### Sweep

`FEATURE_SWEEP` now reaches `sweep_sketch_profile()` and uses `BRepOffsetAPI_MakePipeShell` to sweep a closed profile along an open line/polyline guide. The profile must be positioned at the beginning of the guide and oriented normal to its tangent. Non-zero twist is intentionally not enabled in this release and returns a specific validation message rather than falling through to the generic "no verified executor" response.

### Draft Angle

`FEATURE_DRAFT` uses `BRepOffsetAPI_DraftAngle` for a selected planar face and an explicit pull direction. It validates the result and confirms the body changed. Legacy command spellings `FEATURE_DRAFT_ANGLE` and `FEATURE_DRAFTANGLE` are normalized to `FEATURE_DRAFT` before dispatch.

Loft and Sweep now return the created result `part_id` as well as `modified_part_id`, allowing the GUI to select the new result body. Feature command failures restore the pre-operation document/B-Rep snapshot.

## Shell compatibility

`apply_shell()` attempts to use `TopTools_ListOfShape` when the deployed OCP package exports it. If the symbol import raises `ImportError` or `AttributeError`, it uses a B-Rep offset/cut fallback:

1. Offset the solid inward by the requested wall thickness.
2. Subtract the inward offset from the original solid to create the walls.
3. Remove only the selected planar opening cap through the wall thickness.
4. Validate the result and confirm that material was removed.

The fallback intentionally supports planar opening faces only. Curved opening faces are rejected with a clear message instead of exposing the Python import error or generating an approximate shell.

## Verification

The Phase 5 geometry suite adds tests for:

- Full `commit_sketch_to_document()` serialization of per-entity Draft DAG children.
- Individual circle Draft Object selection extrudes only that circle, verified by exact OCC solid volume; selecting an open line is rejected.
- Frontend selection wiring maps selected Draft Object IDs to their parent sketch and backend executor.
- Legacy rectangle-kind normalization.
- Real circle-to-circle loft B-Rep generation.
- Real circular-profile straight sweep along a guide path.
- Explicit rejection of non-zero sweep twist in this build.
- Real planar-face Draft Angle B-Rep change.
- Shell fallback under a simulated `TopTools_ListOfShape` import failure.
- Sketch two-click input preserving the first point and rejecting unfinished shapes.
- Feature dispatch wiring for Loft, Sweep and Draft Angle.
- Selected-Draft-Object-only Extrude routing and volume.

## Known limitations

- Twisted Sweep is not implemented; use 0° twist.
- Draft Angle currently supports planar faces.
- Shell fallback on OCP packages without `TopTools_ListOfShape` supports planar opening faces only.
- Loft currently accepts one closed profile per section sketch. Multi-profile correspondence within a single section is not implemented.
- This build container does not include the application's Quart runtime, so the live ASGI route and deployed VM must still be checked after installation. The OCP geometry functions and source-level client/dispatch tests run locally.

## Install into the existing application

Extract the archive to a staging directory and run as the normal GeoParametric3D application owner (not with `sudo`):

```bash
bash scripts/install.sh "$HOME/GeoParametric3D"
```

The installer backs up the existing source and overlays the release into `~/GeoParametric3D`. It does not rewrite the systemd unit or Nginx configuration.

## Verification commands

```bash
for f in scripts/test_*.mjs; do node "$f" || exit 1; done
python -m unittest discover -s tests -v
python scripts/verify_distribution.py
```

# GeoParametric3D — GUI Unification Phase 3

## Purpose

Phase 3 addresses the broken sketch-to-document workflow reported after Phase 2. It focuses on four things: viewport pick/ray correctness, committing draft entities to the feature DAG, using those profiles for a real Pocket operation, and retaining the Python execution transcript in the Contextual Action Pane.

## Sketch plane and drawing

- Viewport raycasting now unprojects from OpenGL NDC near depth `-1` to far depth `+1`, consistent with the project's perspective matrix. The former zero-depth ray start clipped away part of the visible frustum and could cause face picks and plane intersections to miss.
- Sketch plane screen coordinates use the same `projection × view` matrix and tested `Matrix4.invert()` implementation as viewport raycasting.
- Draft drawing supports Line, Rectangle, Square, Circle, Arc, Polyline and closed Polygon entities in the selected plane's stored UV basis.
- `Save to Document` and `Finish Sketch` both POST `SKETCH_COMMIT`; Finish persists before leaving sketch mode.
- The server stores the sketch entity list and its full plane basis, builds the light display mesh, and registers one `DRAFT_*` feature-DAG child per entity. The DAG stores each entity's parameters, source index, support plane, closed status and profile eligibility.
- The assembly tree presents these nodes as independently selectable Draft Objects. Choosing a normal part clears any stale Draft Object selection so unrelated profiles are not accidentally reused.

Draft Objects are lightweight DAG feature records under the sketch part. The sketch remains the single viewport display object; no redundant heavyweight mesh is created for each 2D entity.

## Sketch-driven Pocket

- Adds a `FEATURE_POCKET` command with target body, profile sketch, depth, through-all and reverse-direction inputs.
- A user may select specific closed Draft Objects in the DAG; with no Draft Objects selected, the command uses all closed profiles in the chosen sketch.
- Supported closed profiles: circle, rectangle, square and closed polygon/polyline. Open lines and arcs are not treated as cutting profiles.
- A transient amber cutter preview is projected from the saved sketch. It is not inserted into the CAD document and does not mutate the target body.
- The preview filters to the selected Draft Objects, and estimates the body's outward normal from its world-space mesh bounds to keep the visual cut direction aligned with the exact B-Rep operation.
- On Commit, `pocket_sketch_profiles()` creates exact OCC cutter solids and performs a Boolean Cut. The server verifies valid output and a real volume decrease before replacing the body mesh/cache. A non-intersecting profile returns an error and leaves the original geometry unchanged.

The exact B-Rep operation uses the body's OCC volume centroid to orient the pocket. The viewport ghost uses a low-cost world-mesh bounding-box center estimate for direction; for highly asymmetric imported shapes, treat the preview direction as indicative until the exact commit result is evaluated.

## Direction ball

The trackball gizmo includes compact positive-axis labels: **X red**, **Y green**, and **Z blue**. Labels are projected with the gizmo camera basis and hide when the corresponding axis points sufficiently behind the sphere.

## Python / Execution Transcript

The Action Pane retains its compact Python transcript block. Operation results can display COMMAND, STDOUT and STDERR sections, with a Copy Python Command action. Script Runner successes and failures remain visible there. Sketch commits now also return a reproducible Python snippet and show Draft Object / closed-profile counts in the Action Pane.

## Tests and verification

Run from the extracted project root:

```bash
python -m unittest discover -s tests -v
node scripts/test_contextual_pane_host.mjs
node scripts/test_frontend_workbenches.mjs
node scripts/test_feature_command_workflow.mjs
node scripts/test_sketch_plane_workflow.mjs
node scripts/test_sketch_dag_pocket.mjs
python scripts/verify_distribution.py
```

The local build workspace currently passes 38 Python tests, the five focused Node source/workbench checks, distribution checks, JavaScript syntax checks, and syntax checking of all inline scripts extracted from `src/client/index.html`.

## Runtime test boundary

The container used to prepare this release does not include Quart, so it cannot run the application's Quart HTTP route through an in-process client. The OCC geometry and sketch/DAG helpers are exercised directly by Python tests; the frontend dispatch/commit wiring is covered by source checks. After installation, verify the actual viewport flow in the existing VM with one planar sketch and one committed pocket before relying on it for production CAD work.

## Installation

Unzip this distribution into a staging directory and run, as the existing application owner and without `sudo`:

```bash
bash scripts/install.sh "$HOME/GeoParametric3D"
```

The installer overlays the source into the existing `~/GeoParametric3D`, creates a timestamped backup, preserves `.venv` and `instance/`, and does not rewrite the existing systemd unit or Nginx configuration.

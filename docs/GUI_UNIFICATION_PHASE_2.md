# GUI Unification — Phase 2: Feature Operations and Sketch Plane Repair

## Scope

Phase 2 builds on the Phase 1 single-owner Contextual Pane Host. It adds four real B-Rep feature operations and repairs the Draft Plane to Sketch drawing path. The existing Extrude path is retained.

## Four feature operations

| Command | Viewport selection | Parameters | Committed operation |
|---|---|---|---|
| Fillet | One or more edges on one body | Radius (mm) | `BRepFilletAPI_MakeFillet` |
| Chamfer | One or more edges on one body | Distance (mm) | `BRepFilletAPI_MakeChamfer` |
| Hole | One face on one body | Diameter, blind depth / through-all | Cylindrical B-Rep cut |
| Shell | One face to remove from one body | Wall thickness (mm) | `BRepOffsetAPI_MakeThickSolid` |

The toolbar action activates the correct viewport selection filter immediately while the Contextual Action Pane opens the command-specific parameters and compact SVG operation guide. Edge picks can be multi-selected; all picks for a single operation must belong to one body.

The server resolves screen-space selection points to the nearest corresponding B-Rep edge or face. It validates the resulting shape before replacing the display mesh. Fillet and chamfer reject unresolved edges and invalid parameter values. Hole additionally checks that the boolean cut actually removes material, corrects an inward-facing picked normal against the body's volume centroid, and distinguishes blind from through-all depth. Shell verifies a valid result and a real decrease in solid volume.

A failed operation returns an error; it does not record a successful feature or replace the source geometry. Successful B-Rep shapes are retained in the in-memory OCC shape cache for subsequent feature operations in the current session.

## Tool Operations visual treatment

The pane now includes small SVG illustrations and selection instructions for the four features. These are lightweight instructional graphics, not a separate WebGL scene.

**Important current limitation:** Fillet, Chamfer, Hole, and Shell are true B-Rep operations when committed, but their parameter forms do not yet provide a live parameter-driven ghost B-Rep preview. The shared transient preview engine remains a follow-on phase. This release does not claim that the static SVG guides are live geometry previews.

## Draft Plane and Sketch repair

- `DATUM_PLANE` now honors XY / XZ / YZ orientation and finite offset values.
- A right-handed `(U, V, N)` basis is stored with the datum plane and reused by the drawing canvas and sketch commit.
- The legacy native plane fallback uses the correct local `-Z` direction for its V axis.
- Activating a sketch plane aligns the camera to its normal so the view is face-on instead of nearly edge-on.
- Screen-to-plane conversion now uses the actual projection-view matrix, inverts it, constructs a near-to-far ray, and intersects the plane. Invalid / parallel rays are rejected instead of being silently converted into `(0, 0)` sketch points.
- Draft UV entities and their support-plane basis are saved together as a parametric sketch. Closed profiles can be extruded in their actual plane orientation.
- The toolbar's sketch drawing command route continues to enter the plane-based draft canvas rather than the older screen-space path.

## Import boundary improvement

`src/server/__init__.py` no longer eagerly imports the Quart application. Geometry code can import `src.server.mesh_utils` in the CadQuery worker or test runtime without needing the web framework. The public `app` and `run_workstation` exports are loaded lazily when requested.

## Validation performed in the build workspace

- 13 focused B-Rep and sketch-plane geometry tests pass under `unittest`.
- Existing Python regression tests are run with `python -m unittest discover -s tests -v`.
- Contextual pane host, workbench, feature-command source, and sketch-plane source checks are run with the supplied Node scripts.
- Distribution structure checks include the new files and wiring.

The build container does not have Quart installed, so the Quart HTTP route could not be exercised with an in-process test client here. The source dispatch path is covered by static workflow checks, and the deployment installer checks the user's existing web runtime before overlaying the release.

## Known limitations / next work

- The feature selection system uses the viewport's tessellated edge / face picks, then resolves those points back to exact B-Rep topology. Mesh-only imported bodies without retained B-Rep topology are deliberately rejected rather than approximated as a box.
- These four feature forms currently commit operations; dynamic geometry ghost previews and preview cancellation are still to be implemented.
- The in-memory OCC cache is session-scoped. Persistence of feature B-Rep history across a process restart needs its own project-serialization work.
- Fillet and chamfer may legitimately fail for a radius / distance incompatible with local geometry. The server reports the failure and leaves the original body unchanged.

# TruckCAD workspace — first integration release

TruckCAD is a native project workspace inside GeoParametric3D. It is not a second viewport and it does not replace the CADDocument. The existing GeoParametric3D viewport remains responsible for rendering, selection and interactive display; TruckCAD owns vehicle project organization, original source files, CadQuery source, generated deliverables, revision history and reconstruction reports.

## Project format

A `.truckcad` file is a ZIP-based project archive with a root `manifest.json`. Schema version 1 contains seven canonical vehicle categories:

- `Tires_Wheels`
- `Suspension`
- `Drivetrain`
- `Chassis`
- `Body`
- `Motor_System`
- `Interior`

Project folder layout:

```text
MyTruck/
├── manifest.json
├── config/{vehicle.yaml,coordinates.yaml,materials.yaml}
├── source_parts/<category>/<subsystem>/   # immutable originals
├── cadquery/<category>/                   # editable parametric source
├── assemblies/                            # assembly definitions
├── generated/{STEP,GLB,optimized,geometry_cache}/
├── revisions/
└── reports/{inspection,reconstruction,validation,BOM}/
```

All engineering lengths are millimetres. Vehicle coordinate datums are explicitly marked provisional until the chassis coordinate system is established.

## Workspace access

A **TruckCAD** button is appended to the GeoParametric3D ribbon after the canonical toolbar has rendered. It opens the TruckCAD workspace overlay without replacing or reinitializing the viewport. The workspace offers:

- New project, open `.truckcad`, and export `.truckcad`.
- Category-aware multi-file intake into the seven vehicle-system folders.
- Source file hash, byte size, extension and unique part ID registration.
- STEP/STP B-rep inspection using CadQuery/OpenCascade.
- Conservative STEP same-domain optimization using the supplied v9.1 `step_optimizer.py` logic.
- An opt-in background build action for the bundled HM290 + NP205 v9.1 CadQuery generator.

## Geometry policy

The authoritative engineering model is a CadQuery/OpenCascade B-rep. A planar patch may be consolidated into one planar face where OCCT can prove common support. Analytic cylinders, cones, spheres, toroidal surfaces, NURBS surfaces and modeled threads must not be replaced by flat approximations merely to lower face counts. Curved faceted patches need a separately validated surface-fitting/reconstruction feature; that feature is not falsely represented as complete in this first release.

The optimization endpoint never edits a source file. It writes a derivative STEP under `generated/optimized/` and a report under `reports/reconstruction/`. The report records before/after topology and geometric invariants. A file's state becomes `OPTIMIZED` only when the OCCT optimizer accepts the candidate.

## Reference drivetrain engine

The full uploaded `hm290_np205_cad_v9_1` package is bundled without changing its internal imports under `src/truckcad/reference_drivetrain/`. The **Build HM290 + NP205** action runs `python -m assemblies.build_full_drivetrain` in an isolated work copy using the dedicated `GeoParametric3D/.venv/bin/python` CadQuery interpreter, then copies the master STEP, individual exported STEP files and BOM into the active TruckCAD project. It does not overwrite the user's source part library or load CadQuery into the web server's `Jay` interpreter.

This is an existing reference generator, not proof that every drivetrain detail is fully production-released. In particular, drain plug threads, sealing details, wall thicknesses, fit tolerances, gear contact and manufacturability still require engineering review and subsequent revisions.

## API endpoints

- `GET /api/truckcad/catalog`
- `GET /api/truckcad/project`
- `POST /api/truckcad/project/create` — JSON `{ "project_name": "GM 4x4 Truck" }`
- `POST /api/truckcad/project/activate` — JSON `{ "project_id": "GM_4x4_Truck" }`
- `POST /api/truckcad/project/open` — multipart `file=<project.truckcad>`
- `GET /api/truckcad/project/export`
- `POST /api/truckcad/parts/upload` — multipart `category`, optional `subcategory`, repeated `files`
- `POST /api/truckcad/parts/<part_id>/inspect`
- `POST /api/truckcad/parts/<part_id>/optimize-step`
- `POST /api/truckcad/build/drivetrain`
- `GET /api/truckcad/jobs/<job_id>`

Project storage defaults to `instance/truckcad_projects/` and can be changed with `GP3D_TRUCKCAD_ROOT`.

## Install / deploy — unified v19 + TruckCAD distribution

Use the single `install.sh` at the root of the distribution. It installs the complete GeoParametric3D source snapshot with TruckCAD already integrated, checks the existing web runtime, creates or repairs the isolated CadQuery worker environment at `GeoParametric3D/.venv`, installs the starter project and reference deliverables, runs the tests, and offers to restart the existing `geoparametric3d.service`.

Runtime separation is intentional:

- Web application: the existing platform interpreter, normally `~/Jay/bin/python` (Quart, Hypercorn and the platform's OCP 8.x).
- Engineering worker: `GeoParametric3D/.venv/bin/python` (CadQuery 2.8.0 and its OCP 7.9.x).

Do not install CadQuery into `Jay/`; doing so could replace the platform's OCP version. The installer does not modify the Nginx configuration or systemd unit. It verifies the existing service path and keeps the application folder named `GeoParametric3D`.

The installer backs up existing source files before overlaying the release and preserves `.venv`, `instance/`, existing TruckCAD project data and backup directories. Run it as the application owner, never with `sudo`.

Do not replace the deployment's viewport files with older `.working-viewport` backups as part of this installation. This release deliberately leaves the v19 viewport implementation alone; the viewport remains the single display surface for TruckCAD geometry.

## Visualization bridge

The TruckCAD workspace can load a registered source/optimized part or a completed drivetrain build directly into the existing GeoParametric3D document. The workspace obtains the stored STEP/mesh file, submits it to the platform's existing `/api/importers/occt` ingestion path, and lets the existing document/WebSocket renderer display it. This keeps the project manager separate from the viewport implementation and avoids creating a competing renderer.

The starter archive delivered with this integration is preloaded with the initial HM290 + NP205 reference build, its 105-entry BOM, the individual STEP outputs that the v9.1 generator exports, and the bundled v9.1 CadQuery source. The full drivetrain STEP is 7,104,657 bytes. An inspection of that STEP reported 172 solids, 2,056 faces, 4,396 edges, 39,284,528.265 mm³ volume and valid B-rep status. GeoParametric3D's current importer processed it into 74,829 display vertices and 234,891 triangle indices.

A separate OCCT optimization trial on this already-clean reference STEP preserved all 172 solids and all reported geometry metrics, but did not reduce the topology; the exported AP242 file was about 1.2% larger. This is expected for a clean B-rep and demonstrates why file-size reduction must be measured, not promised.

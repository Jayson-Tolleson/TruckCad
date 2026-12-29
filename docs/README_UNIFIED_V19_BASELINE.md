# GeoParametric3D + TruckCAD — Unified v19 Distribution

This is one integrated distribution, not a sequence of separate TruckCAD overlays.
It combines the uploaded GeoParametric3D v19 source snapshot, TruckCAD v1.1 GUI/project manager and multi-part intake, plus the v1.2 isolated CadQuery worker bridge.

## Install on the existing GeoParametric3D VM

Run as `jayson_tolleson` (or the normal owner of the application). **Do not run the installer with sudo.**

```bash
unzip TruckCad.zip
cd TruckCad
bash scripts/install.sh
```

The default destination is exactly `~/GeoParametric3D`, preserving the folder name expected by the existing `geoparametric3d.service` and Nginx reverse-proxy configuration.

The installer:

1. Checks the supplied source tree and embedded starter project.
2. Verifies the existing `~/Jay/bin/python` web runtime without installing into or modifying it.
3. Creates or repairs `~/GeoParametric3D/.venv` and installs pinned CadQuery 2.8.0 / Trimesh 5.2.6 there.
4. Installs GeoParametric3D with the TruckCAD toolbar, project manager, seven vehicle categories, project archive handling, multi-file intake, and API routes already integrated.
5. Installs the isolated worker bridge so STEP inspection, STEP optimization, and the reference HM290+NP205 builder execute in `.venv`, not in `Jay`.
6. Installs the GM 4x4 starter project, drivetrain STEP and BOM deliverables.
7. Runs the web application import check, CadQuery worker check, and the TruckCAD automated tests.
8. Detects the existing systemd unit and offers to restart it if it already points to the expected application directory and owner.

It does **not** change Nginx or rewrite the systemd unit. The application continues to use the existing port/reverse proxy. A timestamped pre-install archive is created outside the application directory. The `.venv`, `instance/`, existing project data and user files are preserved; the package is overlaid without deleting unknown files.

## Runtime architecture

- Web server: `~/Jay/bin/python` (the existing GeoParametric3D runtime, including its existing OCP version and Google/WebRTC dependencies).
- Geometry worker: `~/GeoParametric3D/.venv/bin/python` (CadQuery 2.8.0 and its matching OCP 7.9.x runtime).

Do not install CadQuery into `Jay/`. The OCP versions are intentionally kept separate.

## Open the starter truck

After installation, open GeoParametric3D and click **TruckCAD → Open .truckcad**. Choose:

```text
~/GeoParametric3D/projects/TruckCAD_GM_4x4_Starter.truckcad
```

The archive contains the seven vehicle categories and the prebuilt HM290 + NP205 reference drivetrain.

Standalone reference files are under `~/GeoParametric3D/deliverables/`.

## Verification commands

```bash
cd ~/GeoParametric3D
GP3D_WEB_PYTHON="$HOME/Jay/bin/python" ./scripts/check_runtime.sh
./scripts/check_cad_worker.sh
./.venv/bin/python -m unittest discover -s tests -v
```

## Rollback

Use the `GeoParametric3D_pre_TruckCAD_YYYYMMDD_HHMMSS.tar.gz` archive printed by the installer. It is stored in the user's home directory and excludes the separate `.venv` and `instance/` data directories. To restore backed-up source files, stop the service, extract the archive over `~/GeoParametric3D`, then restart the service. Do not delete the `.venv` or `instance/` unless intentionally resetting those data stores.

## Baseline note

The platform source in this distribution is the uploaded `GeoParametric3D_v19.zip` snapshot. It should not be represented as a specific Git commit such as `v19 b4`; that exact commit/archive was not part of the supplied source package. The installer preserves the normal `GeoParametric3D` directory and existing service identity.

## Breadboard and PCB Workbench V1

The Electrical toolbar now includes graphical Breadboard and PCB workspaces,
with a connected-net digital demonstration, local generic footprints, basic
manual routing, Gerber import preview, and starter RS-274X/Excellon export.
See [docs/EWORKBENCH_BREADBOARD_PCB_V1.md](docs/EWORKBENCH_BREADBOARD_PCB_V1.md)
for capability boundaries and verification commands.

## TruckCAD E-Workbench — general electrical engineering foundation

The supplied source now includes an initial general-purpose electrical subsystem:

- Electrical toolbar and contextual action-pane modes for sources, wiring, grounds, parts catalog, multimeter, EV battery packs and DC analysis.
- Project-scoped electrical model saved at `electrical/electrical_model.json` inside the active `.truckcad` project. If no TruckCAD project is active, the standalone session is saved under `instance/electrical_workbench.json`.
- Electrical nodes, component records, wires, circuit IDs and generic wire resistance estimates.
- Linear resistive DC nodal solver using the existing NumPy runtime.
- Simulation-only multimeter interface with DC voltage measurement. Unsupported AC/current/ohms/continuity/frequency/PWM measurements explicitly report unavailable instead of inventing readings.
- Generic LFP, NMC, NCA and LTO prismatic-cell pack calculations, including series/parallel counts, voltage envelope, Ah, nominal kWh, estimated internal resistance and BMS/HVIL state placeholders.
- CadQuery envelope generator for generic prismatic cells/modules at `src/truckcad/electrical/battery_geometry.py`, with a worker-environment script at `scripts/build_prismatic_module.py`.
- Extensible catalog records and schematic symbol definitions under `data/electrical/`.

### API

- `GET /api/electrical/catalog`
- `GET /api/electrical/model`
- `POST /api/electrical/domain`
- `POST /api/electrical/reset`
- `POST /api/electrical/nodes`
- `POST /api/electrical/components`
- `POST /api/electrical/wires`
- `POST /api/electrical/battery-packs`
- `POST /api/electrical/battery-packs/<pack_id>/bms`
- `POST /api/electrical/analyze/dc`
- `POST /api/electrical/measure`

### Current solver boundaries

This is an initial engineering foundation, not a complete certified electrical simulator. The active solver is linear DC nodal analysis for idealized sources with series resistance and passive resistive branches. AC/three-phase, switching transients, nonlinear semiconductor models, PWM, CAN/J1939 traffic, thermal coupling, battery electrochemistry/aging, fault propagation, insulation coordination, arc-flash, and standards compliance are not implemented by this first increment. The UI exposes the broader catalog and identifies unavailable measurement modes honestly.

Prismatic cell dimensions and chemistry defaults are generic placeholders. Replace them with exact manufacturer datasheets before using pack geometry or calculations for design decisions. The battery model does not validate cell venting, propagation barriers, cooling, crash loads, fuse/contactor interrupt ratings, HV interlock design, isolation, creepage/clearance, or regulatory requirements. BMS contactors default open. No live hardware measurement or control is performed.

### Tests

```bash
python -m unittest discover -s tests -v
node --check src/client/js/electrical_workbench.js
```


## GUI Unification Phase 6 — Extrude Commit Lifecycle

The Contextual Action Pane now mounts the Extrude parameter form on activation, routes selected Draft Objects to their parent sketch, awaits Commit Operation, and refreshes the document/Feature History & DAG when the new solid is returned. Commit errors remain visible and retryable. See [docs/GUI_UNIFICATION_PHASE_6_EXTRUDE_COMMIT_LIFECYCLE.md](docs/GUI_UNIFICATION_PHASE_6_EXTRUDE_COMMIT_LIFECYCLE.md) and [README_GUI_UNIFICATION.md](README_GUI_UNIFICATION.md).

## GUI Unification Phase 7 — Live Sketch Draft DAG

This release also adds live document-backed sketch sessions: each completed drawing gesture immediately creates or updates provisional Draft Object nodes in Feature History & DAG. **Commit Sketch** hardens the same node identities, reveals the sketch curves and hides a dedicated support plane. **Cancel / Escape** removes the entire provisional sketch from the document; if the server cannot complete cleanup, the UI stays in sketch mode so Cancel can be retried.

See `README_GUI_UNIFICATION.md` and `docs/GUI_UNIFICATION_PHASE_7_LIVE_SKETCH_DAG_LIFECYCLE.md` for the workflow and verification details.


## GUI Unification Phase 8

The New Sketch Contextual Action Pane now uses a staged commit: first establish a support plane, then the same pane button commits the active sketch session and hardens its live Draft DAG nodes. See `docs/GUI_UNIFICATION_PHASE_8_SKETCH_COMMIT_ACTION_PANE.md`.

## GUI Unification Phase 9

The New Sketch workflow is two-stage: choose a support plane to enter drawing mode, then use the Contextual Action Pane **Commit Operation** button to harden the provisional Draft Object DAG. See `docs/GUI_UNIFICATION_PHASE_9_SKETCH_TWO_STAGE_COMMIT.md`.

## Latest repair: Assembly, startup connectivity, recorder, and commit lifecycle

This Phase 10-based working copy restores the Assembly/Joint command flow, strengthens startup readiness to require the initial XBF geometry sync frame, adds an Action Pane manager for saved joints, and adds full application-tab / viewport-only MP4 recording.

See [`docs/PHASE10_ASSEMBLY_STARTUP_RECORDER_COMMIT_REPAIR.md`](docs/PHASE10_ASSEMBLY_STARTUP_RECORDER_COMMIT_REPAIR.md) for the implementation scope, limitations, and test results.

## Universal Component Library — Phase 1

The Electrical toolbar now includes a **Library** launcher backed by a persistent local component catalog. It supports normalized manufacturer part-number search, manufacturer/category records, visual product-image cards with provenance, registration of datasheet/technical drawing/CAD/footprint/symbol/SPICE asset references, duplicate MPN merging, and explicit supplier connection status.

This increment is a local catalog foundation. Live supplier adapters and interactive 3D preview/viewport insertion are not yet enabled; the UI reports these boundaries honestly. See `README_COMPONENT_LIBRARY_V1.md` and `docs/COMPONENT_LIBRARY_V1.md`.

# GeoParametric3D + TruckCAD vNext

**Unified production candidate · 2026-12-28**

vNext packages the complete GeoParametric3D + TruckCAD unified v19 source baseline with the Phase 10 CAD interaction/assembly work and the full electrical component-library integration. It is a single distribution, not an overlay collection.

## What is included

- Original unified GeoParametric3D + TruckCAD application source and project/vehicle workspace.
- CadQuery 2.8.0 geometry worker isolated from the existing GeoParametric3D web interpreter.
- Electrical Workbench: nodes, sources, wiring, grounds, DC analysis, multimeter, generic battery pack modeling and project-scoped electrical state.
- Breadboard and PCB workspaces, digital counter/LCD example, local footprints, routing, Gerber import/export, Excellon and DRC guard.
- Persistent SQLite component library with manufacturer/MPN normalization, duplicate merging, component cards, asset provenance and datasheet/CAD/footprint/symbol/SPICE references.
- CAD interaction and GUI unification phases, including sketch/Draft Object lifecycle, Pocket, feature geometry operations, selection manager, assembly helpers and unit preferences.
- GM 4x4 starter TruckCAD project, drivetrain STEP and BOM deliverables.

See `README_COMPONENT_LIBRARY_V1.md`, `README_EWORKBENCH_V1.md`, `README_GUI_UNIFICATION.md`, and `docs/` for detailed scope and engineering limitations.

## Important: stage before production activation

The vNext bundle is built from the recorded baseline and passes its source-level, frontend, and 87-test Python regression checks. The final Quart application import and live browser startup must still be verified on the target VM because this build environment does not contain Quart and the currently deployed site has exhibited a browser freeze.

Extract the bundle, then stage it separately. Do not install it over the live application for the first test:

```bash
unzip GeoParametric3D-TruckCAD-vNext.zip
cd GeoParametric3D-TruckCAD-vNext
bash scripts/install_vnext.sh
```

The staging installer defaults to `~/GeoParametric3D-vNext`. It refuses to target `~/GeoParametric3D`, leaves the live service and Nginx untouched, and uses the existing `~/Jay/bin/python` as the web runtime. It creates/uses a separate `.venv` for CadQuery.

### Optional isolated browser preview

After staging succeeds, start the preview server in one terminal:

```bash
cd ~/GeoParametric3D-vNext
bash scripts/run_vnext_preview.sh
```

From the workstation, open an SSH tunnel to the VM:

```bash
ssh -L 5001:127.0.0.1:5001 jayson_tolleson@YOUR_VM_HOST
```

Then browse to `http://127.0.0.1:5001/`. The preview binds to loopback only and does not modify Nginx or systemd.

## Production activation after staging passes

Only after the staged server import, API checks, browser startup and core workflows pass, use the included production overlay installer as the application owner (not root):

```bash
cd /path/to/GeoParametric3D-TruckCAD-vNext
GP3D_WEB_PYTHON="$HOME/Jay/bin/python" bash scripts/install.sh "$HOME/GeoParametric3D"
```

The existing installer creates a timestamped pre-install backup, overlays the full release without deleting unknown/user files, preserves `.venv` and `instance/`, and does not rewrite the systemd unit or Nginx. It only offers a service restart when the existing unit matches the expected destination and owner. Review the printed backup path and checks before accepting a restart.

## Runtime separation

- Web application: the existing `~/Jay/bin/python` runtime; do not install CadQuery/OCP upgrades into it.
- Geometry worker: `~/GeoParametric3D/.venv/bin/python` (or the staged directory's `.venv`), pinned to CadQuery 2.8.0 and Trimesh 5.2.6.

## Verification

```bash
GP3D_WEB_PYTHON="$HOME/Jay/bin/python" ./scripts/check_runtime.sh
./scripts/check_cad_worker.sh
./.venv/bin/python -m unittest discover -s tests -v
node scripts/test_frontend_workbenches.mjs
```

The production candidate's completed checks are recorded in `docs/PRODUCTION_TEST_REPORT.md`.

## Rollback

The production installer prints a `GeoParametric3D_pre_TruckCAD_*.tar.gz` path before overlaying the application. Keep that archive. Restore source files by stopping the service and extracting that archive over `~/GeoParametric3D`; do not delete `.venv` or `instance/`. Staged validation is separate and can be removed without touching the live application.

## Source provenance and limitations

The integration archive records `GeoParametric3D-clean.zip` as its original source baseline and records its SHA-256 in `BASELINE_SOURCE_SHA256.txt`. This release includes every file path from that baseline. The public [TruckCad repository](https://github.com/Jayson-Tolleson/TruckCad) presents the same unified v19 product architecture; no exact Git commit SHA is asserted as the origin of the supplied source snapshot.

Electrical simulation boundaries remain as documented: the included solver is linear resistive DC, the multimeter reports only implemented/solved quantities, and generic cell/part records are not manufacturer certification. Live supplier adapters, full AC/transient simulation, physical USB/serial meter acquisition and certified design checks are not claimed.

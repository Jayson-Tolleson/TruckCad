# GeoParametric3D + TruckCAD — Unified v19 Distribution

This is one integrated distribution, not a sequence of separate TruckCAD overlays.
It combines the uploaded GeoParametric3D v19 source snapshot, TruckCAD v1.1 GUI/project manager and multi-part intake, plus the v1.2 isolated CadQuery worker bridge.

## Install on the existing GeoParametric3D VM

Run as `jayson_tolleson` (or the normal owner of the application). **Do not run the installer with sudo.**

```bash
unzip GeoParametric3D_TruckCAD_OneInstaller_v19_1_2.zip
cd GeoParametric3D_TruckCAD_OneInstaller_v19_1_2
./install.sh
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

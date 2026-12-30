# TruckCAD subsystem

This package provides project management, safe `.truckcad` archive handling, source-part intake, STEP inspection and conservative same-domain STEP optimization. The bundled `reference_drivetrain/` directory contains the HM290 + NP205 CadQuery v9.1 reference generator.

The GeoParametric3D web application imports the TruckCAD routes without importing CadQuery into its own Python process. STEP inspection, optimization and drivetrain construction are delegated to `GeoParametric3D/.venv/bin/python` through `cad_worker.py`. The web app continues to run in the existing platform `Jay` environment.

See `docs/TRUCKCAD_WORKSPACE.md` for the project format and API, and `README_ONE_INSTALLER.md` at the distribution root for the unified install process.

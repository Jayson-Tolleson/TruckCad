# GeoParametric3D + TruckCAD — integrated distribution

This source tree is delivered as one integrated GeoParametric3D v19 + TruckCAD distribution. Do not install the historical v1 and v1.1 overlays separately. Use the single installer at the root of the distribution ZIP.

## Included

- TruckCAD toolbar entry and native workspace overlay in the existing GeoParametric3D UI.
- ZIP-based `.truckcad` project create/open/export.
- Seven vehicle-system categories and assembly hierarchy.
- Multi-file source-part intake with SHA-256 provenance and subsystem membership.
- STEP B-rep inspection and conservative OCCT same-domain optimization.
- CadQuery geometry operations executed in a dedicated worker environment, isolated from the platform's web runtime.
- Bundled HM290 + NP205 reference drivetrain generator and starter project.

## Geometry policy

The authoritative engineering representation is a CadQuery/OpenCascade B-rep. Coplanar faces can be unified where topology and geometry checks permit. Cylinders, cones, threads, NURBS surfaces and other curved geometry are not flattened merely to reduce polygon count. The initial optimizer is conservative and does not claim universal automatic reverse-engineering of arbitrary STEP files.

## Runtime separation

- Web application: the existing `Jay/bin/python` platform environment.
- CadQuery worker: `GeoParametric3D/.venv/bin/python`, pinned to CadQuery 2.8.0.

Do not install CadQuery into the existing `Jay` environment because it carries the platform's existing OCP and other application dependencies.

See `README_ONE_INSTALLER.md` in the distribution root and `docs/TRUCKCAD_WORKSPACE.md` for the integrated setup and use.

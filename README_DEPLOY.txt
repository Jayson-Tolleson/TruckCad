GeoParametric3D + TruckCAD unified v19 distribution

Use the single installer in the distribution root: ./install.sh

The installer overlays the integrated platform/TruckCAD source into ~/GeoParametric3D, backs up existing source files, verifies the existing ~/Jay/bin/python web runtime, and creates/repairs ~/GeoParametric3D/.venv for CadQuery 2.8.0.

Keep the web and geometry environments separate. Do not install CadQuery into ~/Jay because that environment contains the platform OCP and other app dependencies.

The installer does not alter Nginx or the existing geoparametric3d.service unit. It checks the service path and offers to restart it after all validations pass.

See ../README_ONE_INSTALLER.md for the complete installation and rollback procedure.

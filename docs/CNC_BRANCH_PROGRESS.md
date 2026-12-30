# CNC Development Branch — Progress Snapshot

**Base branch:** `main`  
**Base commit inspected:** `b64d967d9b6cda93eea7cc608311d0a83ab1289b`  
**Development branch:** `feat/cnc-program-events-webserial-hobbing`  
**Pull request:** [#1 — CNC operator checkpoints, serial telemetry and hobbing ratio](https://github.com/Jayson-Tolleson/TruckCad/pull/1)  
**State at package preparation:** draft pull request; not merged; automated browser/runtime tests for this increment not run.

## Change set

- Added `program-control.js` for tool-table metadata, M0/M1/M60 and M6 operator event enrichment.
- Added simulator pre-segment checkpoint callback; virtual cycle pauses until acknowledgement.
- Added `webserial-monitor.js` with read-only GRBL status polling via `?`.
- Added `gear-hobbing.js` for explicit-direction generating-ratio calculation.
- Connected the operator, serial and hobbing panels to the CNC workspace.
- Added fourth-axis-enabled validation for A-axis programs.
- Added CSS for the new control panels.

## Do not overstate

- No physical G-code sender or machine-motion controls were introduced.
- The hobbing helper does not generate synchronized four-axis G-code.
- The current geometry selection path still transfers a bounding envelope, not feature-aware B-rep CAM.
- Existing facing CAM and height-field stock removal remain approximate demonstrations.
- The new browser features have not been verified against a live controller or target VM deployment.

## Package relationship

This is a complete root-relative snapshot of the unified application repository at the development branch head. It includes the entire tracked repository, not only the CNC pull request files. Runtime-only folders such as `.venv`, `instance/`, caches, Git history and user-generated files are not contained in the archive and must be preserved on the target VM.

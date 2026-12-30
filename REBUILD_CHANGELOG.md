# GeoParametric3D + TruckCAD rebuild — 2026-12-29

Version: `vNext-2026.12.29.1`  
Baseline: uploaded `GeoParametric3D_Release_20261229_194441.zip`  
Release type: engineering rebuild (source-only; not deployed to the live server)

## Geometry-preserving CAD acquisition

- Removed the catalogue's implicit real-CAD-to-proxy substitution. A proxy can
  only be placed by the explicitly labelled `Place proxy (fallback)` action.
- Added `Import real STEP → Viewport` for registered local STEP assets, with
  license and verification checks plus a server-path allowlist.
- Added an approved-account McMaster API adapter. It resolves exact part numbers,
  enumerates STEP links supplied by McMaster, and downloads the selected link
  through the official API path rather than constructing a URL.
- Routed supplier STEP downloads through the existing OCCT importer and active
  CAD document. The original TopoDS B-rep is retained for native STEP export;
  the viewport mesh is separately tessellated at high detail.
- Added documentation for LCSC/EasyEDA-first integration and McMaster-second
  acquisition, including API and license constraints.
- Preserved the STEP deliverables and engineering source/data in the uploaded
  baseline; removed backups, caches, bytecode, local environment directories,
  runtime state, credentials files, and logs. The uploaded ZIP did not contain
  `projects/TruckCAD_GM_4x4_Starter.truckcad` (although its older manifest
  listed it), so that starter project is not included in this rebuild. Restore it
  from the live project before treating the bundle as a complete TruckCAD
  project-data backup.

## Validation

- `python3 -m py_compile` — changed Python modules pass.
- `node --check src/client/js/component_library_ui.js` — pass.
- `python3 -m pytest -q tests` — **91 passed, 8 subtests passed**.
- One upstream CadQuery `FutureWarning` remains; it does not fail the suite.

## Not yet completed

- No LCSC partner API credentials were supplied, so live LCSC requests have not
  been exercised.
- EasyEDA's documented 3D-model file APIs are currently beta; no unsupported
  production downloader has been fabricated.
- McMaster live API calls have not been exercised. Its integration remains
  fail-closed until its approved API account and written integration/CAD display
  permissions are confirmed.
- This archive has not been deployed to `/home/jayson_tolleson/GeoParametric3D`
  and has not been pushed to GitHub.

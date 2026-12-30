# Supplier CAD acquisition rebuild

## Non-negotiable geometry rule

Real supplier/manufacturer CAD always has priority over a generated proxy.
Catalogue records retain their original part number, supplier identity, source
asset reference, verification state, and license state. If a real CAD reference
exists but its approved downloader is not yet implemented, the card says that
real CAD is indexed / pending and does not offer a proxy. A proxy is available
only as a separate, explicitly labelled fallback when no real CAD reference is
present.

## Supplier order

1. **LCSC + EasyEDA** — the LCSC SHA-256 keyword-search adapter is implemented
   in `src/component_library/lcsc_adapter.py`, gated off until credentials,
   source-IP whitelist, approved base URL, terms review, and internal access
   controls are configured. Retain the returned LCSC and manufacturer part
   identifiers. Resolve an EasyEDA 3D-model reference only where the product or
   library metadata actually supplies it; an LCSC part number alone is not a
   STEP download URL. The EasyEDA production-safe model resolver is a separate
   next increment.
2. **McMaster-Carr** — use the approved Product Information API by exact
   McMaster part number. Present every STEP link returned by the API; never
   synthesize filenames or URL paths. The adapter and viewport route are
   implemented but disabled until the account, integration scope, and CAD
   display/retention permissions are confirmed in writing.

## LCSC / EasyEDA integration boundary

LCSC's official partner API supports keyword/part-number search and product
information. Access requires an application and API credentials; signed
requests use the key, nonce, timestamp, and signature parameters. The public
LCSC API documentation reviewed for this rebuild describes product data, not a
universal STEP download endpoint. Therefore the LCSC adapter must not invent a
CAD URL from an LCSC part number.

EasyEDA Pro documents `ILIB_FootprintItem.model3D` as `{ name, uuid,
libraryUuid }`. Its `LIB_3DModel.get()` and `PCB_ManufactureData.get3DFile()`
interfaces are currently marked beta and explicitly not recommended for
production use. The board-export method can produce STEP or OBJ output for
component models that are already imported in STEP format; it is not a generic,
production-ready individual-part downloader. Keep this path behind a separate
experimental capability flag until EasyEDA publishes a supported production
model-file acquisition API or grants another documented route.

## Geometry and variant preservation

- Keep every real supplier CAD option as a distinct option; do not overwrite
  feature-rich with simplified geometry or vice versa.
- Keep original STEP bytes transient during import, and retain the native
  OpenCASCADE B-rep in the active CAD document for native STEP export.
- Generate viewport tessellation separately. The `threaded` profile uses a
  finer display mesh; it does not alter source topology or manufacture missing
  threads.
- If the selected STEP is a simplified, non-threaded model, the viewport cannot
  restore omitted threads. Show the supplier's exact option labels and let the
  user select another source option if one is actually returned.
- STL/OBJ/GLB/GLTF assets are real 3D geometry but are mesh formats, not the
  same as native STEP B-rep. Retain their original asset provenance and route
  them through an explicit mesh importer rather than pretending they are STEP.
- The local STEP importer accepts only assets with explicit license and
  verification states and a server-local path inside the configured CAD asset
  roots. Arbitrary remote URLs are not fetched by the generic asset route.

## Current implementation status

- [x] Catalogue UI separates real CAD, indexed-but-not-yet-importable CAD, and
      explicitly selected proxy fallback.
- [x] Registered, licensed, verified local STEP assets import through the
      existing OCCT B-rep path.
- [x] McMaster approved-API adapter resolves exact part numbers and enumerates
      API-provided STEP links; disabled by default pending permission.
- [x] McMaster STEP import uses the high-detail/threaded tessellation profile
      and reports whether native B-rep retention succeeded.
- [ ] LCSC partner API credentials and approved account.
- [ ] Production-supported EasyEDA per-model CAD file acquisition route.
- [ ] End-to-end supplier test parts and native STEP round-trip validation.

## Official references

- LCSC API: https://www.lcsc.com/docs/openapi/index.html
- LCSC API onboarding: https://www.lcsc.com/docs/
- EasyEDA footprint 3D reference: https://prodocs.easyeda.com/en/api/reference/pro-api.ilib_footprintitem.model3d.html
- EasyEDA `LIB_3DModel.get`: https://prodocs.easyeda.com/en/api/reference/pro-api.lib_3dmodel.get.html
- EasyEDA `PCB_ManufactureData.get3DFile`: https://prodocs.easyeda.com/en/api/reference/pro-api.pcb_manufacturedata.get3dfile.html
- McMaster Product Information API: https://www.mcmaster.com/help/api
- McMaster terms: https://www.mcmaster.com/termsandconditions

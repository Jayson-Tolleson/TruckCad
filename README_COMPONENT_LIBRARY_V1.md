# Universal Component Library — Phase 1 integration

This package adds the first working component-library layer to the Phase 10 Assembly/Recorder source baseline.

## Included

- Persistent SQLite component records in `instance/component_library/components.sqlite3`.
- Manufacturer + normalized MPN identity and duplicate acquisition merging.
- Search by part number, manufacturer, name, description and category.
- Electrical toolbar **Library** launcher with visual component cards.
- Product photograph URL registration with source provider, license/caching status and verification status.
- Datasheet, technical drawing, STEP, STL, OBJ, GLB/GLTF, footprint, symbol and SPICE asset references.
- Supplier status panel for Mouser, DigiKey, LCSC, McMaster-Carr, Grainger, MISUMI and TraceParts.
- LCSC SHA-256 keyword-search adapter with sandbox-first configuration and live search disabled by default.
- Local record creation and asset provenance APIs.

## Deliberate capability boundaries

This phase is a functioning local catalog and acquisition-metadata foundation with isolated supplier adapters. The LCSC adapter implements the documented SHA-256 keyword-search request, but remains disabled until credentials, source-IP whitelist, approved base URL, API terms, and deployment access controls are configured. The adapter does not download CAD or infer STEP URLs. Provider statuses explicitly distinguish local readiness from adapters that are not connected. Supplier passwords and API secrets are not collected in the browser.

The asset registry stores HTTPS source references and provenance. It does not fetch arbitrary URLs or cache assets unless the rights and supplier terms permit it. The UI can register manufacturer product photographs and engineering asset links, then show their provenance in the component detail panel.

Interactive GLB/GLTF preview, STEP-to-preview generation through the isolated CadQuery worker, and direct CAD viewport insertion are the next geometry increment. Electrical pin maps, PCB footprints, symbols and SPICE models already have places in the shared component record but are not automatically inferred.

## API

- `GET /api/component-library/status`
- `GET /api/component-library/search?q=IMT65R026M2H&category=All%20components&supplier=All%20suppliers`
- `GET /api/component-library/components/<component_id>`
- `POST /api/component-library/acquire`
- `POST /api/component-library/components/<component_id>/assets`

## Local verification

```bash
python -m unittest tests.test_component_library -v
node --check src/client/js/component_library_ui.js
node scripts/test_frontend_workbenches.mjs
```

The original source baseline recorded its existing Python suite results before the LCSC adapter increment. The LCSC adapter has its own mocked unit tests for SHA-256 signing, nested payload conversion, response normalization, whitelist errors, terms gating, and disabled-by-default behavior. Run `python -m unittest tests.test_lcsc_adapter tests.test_component_library -v` for this adapter/library slice. Run the full release verifier and the live Quart application import check using the existing `~/Jay/bin/python` on the GeoParametric3D host.

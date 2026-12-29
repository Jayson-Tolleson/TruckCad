# Universal Component Library — Phase 1 integration

This package adds the first working component-library layer to the Phase 10 Assembly/Recorder source baseline.

## Included

- Persistent SQLite component records in `instance/component_library/components.sqlite3`.
- Manufacturer + normalized MPN identity and duplicate acquisition merging.
- Search by part number, manufacturer, name, description and category.
- Electrical toolbar **Library** launcher with visual component cards.
- Product photograph URL registration with source provider, license/caching status and verification status.
- Datasheet, technical drawing, STEP, STL, OBJ, GLB/GLTF, footprint, symbol and SPICE asset references.
- Supplier status panel for Mouser, DigiKey, LCSC/EasyEDA, McMaster-Carr, Grainger, MISUMI and TraceParts.
- Local record creation and asset provenance APIs.

## Deliberate capability boundaries

This phase is a functioning local catalog and acquisition-metadata foundation. It does not yet claim live supplier catalog access, automatic supplier downloads, or interactive 3D rendering. Provider statuses explicitly distinguish local readiness from adapters that are not connected. Supplier passwords are not collected in the browser.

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

The full source baseline's Python suite was run after this integration: **87 tests passed**. The front-end workbench smoke test passed. The isolated packaging environment used for this build did not include Quart, so the live Quart application import check must be run using the existing `~/Jay/bin/python` on the GeoParametric3D host.

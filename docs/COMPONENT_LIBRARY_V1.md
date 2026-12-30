# GeoParametric3D Universal Component Library — V1 foundation

## Included in this increment

- Additive `/api/component-library` Quart blueprint.
- SQLite-backed local component records and asset provenance under `instance/component_library/`.
- Search by normalized manufacturer part number, name, manufacturer, description and category.
- Supplier capability/status registry for Mouser, DigiKey, LCSC/EasyEDA, McMaster-Carr, Grainger, MISUMI and TraceParts.
- Local record acquisition and asset metadata registration.
- Electrical toolbar `Library` launcher with visual result cards, product-photo provenance, CAD asset status, datasheet status, supplier status and local-record creation.
- No changes to the existing electrical circuit model, Multimeter, PCB, Breadboard, Pocket, assembly or geometry worker behavior.

## API

- `GET /api/component-library/status`
- `GET /api/component-library/search?q=IMT65R026M2H&category=All%20components&supplier=All%20suppliers`
- `GET /api/component-library/components/<component_id>`
- `POST /api/component-library/acquire`
- `POST /api/component-library/components/<component_id>/assets`

## Current capability boundaries

This is the local-catalog foundation, not yet a live supplier integration. The status endpoint explicitly reports that supplier adapters are not enabled. Credentials in environment variables do not imply a live connection. Supplier-specific API authentication, catalog search, permitted image/datasheet/CAD retrieval, and purchasing links are subsequent adapter work.

Asset registration stores source metadata and HTTPS references. It does not fetch arbitrary URLs, bypass supplier access controls, or cache assets without permission. Asset types include photographs, technical drawings, datasheets, STEP/mesh files, footprints, symbols and SPICE models.

The current UI reports indexed 3D assets and their provenance. Interactive GLB/GLTF preview and STEP-to-preview conversion through the isolated CadQuery worker are the next geometry integration increment; this version does not claim those previews are active.

## Storage

SQLite is created lazily at `instance/component_library/components.sqlite3`. The existing `instance/` directory is not part of the source package and is not overwritten by installation.

## Verification

```bash
python -m unittest tests.test_component_library -v
node --check src/client/js/component_library_ui.js
node --check src/client/js/electrical_workbench.js
```

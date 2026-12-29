# McMaster-Carr STEP → GeoParametric3D viewport integration

## Real geometry policy

The catalogue prioritizes actual supplier/manufacturer CAD. The McMaster card
uses the supplier part number and the actual STEP link(s) returned by the
approved Product Information API. It does not construct download URLs or
convert catalogue dimensions into purported real geometry. If no supplier STEP
link is present, the real-CAD action stays unavailable. A proxy is a separate,
explicitly labelled fallback.

## API onboarding and permissions

Request an approved Product Information API account from McMaster-Carr at
eprocurement@mcmaster.com. The API requires the issued client PFX certificate,
certificate password, API username/password, login token, product subscription,
and the API-provided CAD relative path. This adapter performs exact part-number
lookup only; it does not scrape the website or implement fuzzy product search.

McMaster's published terms restrict CAD-model display and retention and limit
API information to internal company use. Do not enable CAD insertion unless the
company has confirmed that the intended GeoParametric3D viewport workflow and
its hosting/access model are covered by written permission from McMaster-Carr.
The flags below are deliberate administrative gates, not a representation that
permission has been granted.

## Server environment (never commit credentials)

```bash
MCMASTER_ENABLED=false
MCMASTER_API_USERNAME=
MCMASTER_API_PASSWORD=
MCMASTER_PFX_PATH=/secure/path/mcmaster-client.pfx
MCMASTER_PFX_PASSWORD=
MCMASTER_API_INTERNAL_USE_AUTHORIZED=false
MCMASTER_API_PRODUCT_INTEGRATION_AUTHORIZED=false
MCMASTER_CAD_DISPLAY_AUTHORIZED=false
```

Only after the approved API account, internal-only deployment, written permission for integration into a custom CAD
product, and written CAD display permission have been confirmed should the relevant flags be enabled.
Keep the application/API response private to the authorized company users.
Never place credentials, API responses, or downloaded STEP files in GitHub.

## Model fidelity and threads

The API's documented product response exposes CAD choices through its `Links`
array. The adapter enumerates only STEP links actually returned by that
response; if multiple labels are supplied, the UI presents those exact choices.
McMaster also documents that some products have feature-rich and simplified
non-threaded models, but its public API example does not document a universal
threaded/simplified selector. The UI must not invent one.

The selected STEP is fetched in memory and passed to the existing OCCT importer
with `mesh_quality=threaded`. OCCT preserves the imported TopoDS B-rep in the
server document for native STEP export; a fine display mesh is generated with
0.0025–0.02 mm linear deflection and 0.12 rad angular deflection. The high-detail
profile changes viewport tessellation only, not source topology. The source file
is not cached by the adapter; the importer creates and deletes a temporary file
while OCCT reads it.

## Registered local STEP assets

Existing catalogue records can also import a real local STEP asset before the
proxy fallback. The asset must be explicitly licensed and verified, have an
absolute `local_path`, and reside beneath one of the approved CAD asset roots.
The default roots are `instance/component_library/assets`, `library`, and
`deliverables` beneath the project. Operators may replace these with a
path-separated `GP3D_CAD_ASSET_ROOTS` allowlist. Remote `source_url` values are
never fetched by this generic route; each supplier must use its own adapter.

## Route

`POST /api/component-library/mcmaster/<part-number>/step` with JSON
`{ "option_id": "<id-returned-by-search>" }`. The server re-resolves the
current product response and validates the option before downloading/importing.
The option id is a short hash of the current API link and is not a guessed URL.

## Important implementation boundary

The repository ZIP is a source package only. It cannot activate a McMaster API
account, grant supplier permissions, or verify that the live hosting environment
is private. After deployment, validate access controls, certificate permissions,
server logs, STEP model quality, threaded feature visibility, and round-trip STEP
export with an approved test part.

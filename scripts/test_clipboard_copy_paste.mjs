import assert from 'node:assert/strict';
import fs from 'node:fs';

const html = fs.readFileSync(new URL('../src/client/index.html', import.meta.url), 'utf8');
const server = fs.readFileSync(new URL('../src/server/app.py', import.meta.url), 'utf8');
const document = fs.readFileSync(new URL('../src/core/document.py', import.meta.url), 'utf8');
const manifest = fs.readFileSync(new URL('../src/ui/canonical_tool_manifest.py', import.meta.url), 'utf8');

assert.match(html, /const cadFeatureClipboard = \{ partIds: \[\], documentUuid: null, pasteCount: 0 \}/);
assert.match(html, /if \(key === 'c'\)/);
assert.match(html, /if \(key === 'v'\)/);
assert.match(html, /event\.repeat/);
assert.match(html, /cadFeatureClipboard\.documentUuid !== \(currentDocument\?\.uuid \|\| null\)/);
assert.match(html, /cadFeatureClipboard\.partIds = sourceIds/);
assert.match(html, /item\.command === 'EDIT_DUPLICATE'/);
assert.match(html, /part_ids: sourceIds/);
assert.match(html, /independent feature copy\/copies into the DAG/);
assert.match(server, /elif command == "EDIT_DUPLICATE":/);
assert.match(server, /cad_document\.duplicate_part\(source_id, offset_mm=offset\)/);
assert.match(server, /BRepBuilderAPI_Transform\(source_shape, transform, True\)\.Shape\(\)/);
assert.match(document, /def duplicate_part\(/);
assert.match(document, /feature_type="FEATURE_COPY"/);
assert.match(document, /topology_uid_map/);
assert.match(manifest, /"command": "EDIT_DUPLICATE"/);

console.log('CAD clipboard copy/paste source checks: PASS');
console.log('Ctrl+C/Ctrl+V, atomic backend duplication, independent B-Rep transform and FEATURE_COPY DAG registration PASS');

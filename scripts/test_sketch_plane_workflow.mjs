import fs from 'node:fs';
import assert from 'node:assert/strict';

const index = fs.readFileSync(new URL('../src/client/index.html', import.meta.url), 'utf8');
const toolbar = fs.readFileSync(new URL('../src/client/js/toolbar_ui.js', import.meta.url), 'utf8');
const actionPane = fs.readFileSync(new URL('../src/client/js/action_pane_ui.js', import.meta.url), 'utf8');
const server = fs.readFileSync(new URL('../src/server/app.py', import.meta.url), 'utf8');

assert.match(toolbar, /'SKETCH_NEW', 'SKETCH_LINE', 'SKETCH_RECTANGLE', 'SKETCH_SQUARE', 'SKETCH_CIRCLE'/);
assert.match(index, /else if \(cmd === 'SKETCH_NEW'\)/);
assert.match(index, /else if \(cmd\.startsWith\('SKETCH_'\)\)/);
assert.match(index, /_setDraftTool\(map\[cmd\] \|\| 'LINE'\)/);
assert.match(index, /selectedPart\.params \|\| \{\}/);
assert.match(index, /stored = p\.sketch_plane \|\| p\.plane_basis/);
assert.match(index, /base\.v = rotate\(\[0, 0, -1\]\)/);
assert.match(index, /inputCtrl\.spherical\.theta = Math\.atan2\(nx, nz\)/);
assert.match(index, /Matrix4\.invert\(inv, pv\)/);
assert.doesNotMatch(index, /const a00=m\[0\]/);
assert.match(index, /const uv = _screenToPlaneUV\(/);
assert.match(index, /if \(!uv\) return;/);
assert.match(server, /datum_plane_definition\(/);
assert.match(server, /"sketch_plane": plane_basis/);
assert.match(server, /new_part\.rotation_deg = list\(plane_basis\["rotation_deg"\]\)/);
assert.match(server, /command == "SKETCH_COMMIT"/);
assert.match(server, /commit_sketch_to_document\(/);
assert.match(server, /draft_object_ids=draft_object_ids/);
assert.match(server, /draft_object_count=len\(draft_object_ids\)/);
assert.match(server, /if params\.get\("draft_uv"\)/);
assert.match(actionPane, /_buildFeatureGuide\(tool\)/);

console.log('Sketch plane workflow source checks: PASS');

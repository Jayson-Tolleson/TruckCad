import assert from 'node:assert/strict';
import fs from 'node:fs';

const read = (path) => fs.readFileSync(new URL(path, import.meta.url), 'utf8');
const html = read('../src/client/index.html');
const app = read('../src/server/app.py');
const ops = read('../src/core/sketch_ops.py');
const tree = read('../src/client/js/assembly_tree.js');

assert.match(html, /function _queueSketchDraftDagSync\(/);
assert.match(html, /command:\s*'SKETCH_DRAFT_SYNC'/);
assert.match(html, /function _sketchGeometryChanged\(\)\s*\{[\s\S]*?_queueSketchDraftDagSync\(\)/);
assert.match(html, /command:\s*'SKETCH_COMMIT'/);
assert.match(html, /session_id:\s*draftState\.sessionId/);
assert.match(html, /parent_plane_id:\s*draftState\.supportPlanePartId/);
assert.match(html, /command:\s*'SKETCH_DRAFT_CANCEL'/);
assert.match(html, /Sketch remains active; retry Cancel/);

assert.match(app, /elif command == "SKETCH_DRAFT_SYNC":/);
assert.match(app, /elif command == "SKETCH_DRAFT_CANCEL":/);
assert.match(app, /finalize_sketch_session\(/);
assert.match(ops, /def sync_sketch_session_to_document\(/);
assert.match(ops, /def finalize_sketch_session\(/);
assert.match(ops, /def cancel_sketch_session\(/);
assert.match(ops, /"provisional": bool\(provisional\)/);
assert.match(ops, /node\.parameters\["provisional"\] = False/);
assert.match(ops, /support\.visible = False/);
assert.match(tree, /DRAFT_PREVIEW/);
assert.match(tree, /SKETCH_SESSION/);

console.log('Live Sketch → provisional Draft DAG → Commit harden / Cancel cleanup: PASS');

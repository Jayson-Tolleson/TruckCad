import assert from 'node:assert/strict';
import fs from 'node:fs';

const read = (path) => fs.readFileSync(new URL(path, import.meta.url), 'utf8');
const index = read('../src/client/index.html');
const pane = read('../src/client/js/action_pane_ui.js');
const server = read('../src/server/app.py');

// Two explicit clicks on the same Commit Operation button:
// 1) create/activate the ghost support plane;
// 2) harden the live Draft Object DAG after drawing.
assert.match(index, /label: 'New Sketch Plane'/);
assert.match(index, /actionPane\.setCommitButtonEnabled\?\.\(true\)/);
assert.match(index, /Choose a support plane, then click Commit Operation to create the ghost plane/);
assert.doesNotMatch(index, /planeSelect\.addEventListener\('change', activateChosenPlane\)/);

const executeStart = index.indexOf("if (cmd === 'SKETCH_NEW') {");
const executeEnd = index.indexOf("\n        if (['FEATURE_FILLET'", executeStart);
const executeBlock = index.slice(executeStart, executeEnd);
assert.ok(executeBlock, 'Action Pane SKETCH_NEW two-stage handler exists');
assert.match(executeBlock, /__gp3dHasActiveSketchSession/);
assert.match(executeBlock, /__gp3dActivateSketchPlane\(planeConfig\)/);
assert.match(executeBlock, /status: 'continue', buttonLabel: 'Commit Operation'/);
assert.match(executeBlock, /__gp3dCommitSketchSession\(\)/);
assert.ok(executeBlock.indexOf('__gp3dActivateSketchPlane(planeConfig)') < executeBlock.indexOf('__gp3dCommitSketchSession()'),
  'first commit must activate the plane before the second commit hardens the sketch');
assert.doesNotMatch(executeBlock, /setCommitButtonLabel/);
assert.doesNotMatch(index, /setCommitButtonLabel\?\.\('Commit Sketch'\)/);

// Pane click awaits the callback and recognizes a continue-stage without
// marking the button finally committed or changing its label.
assert.match(pane, /await Promise\.resolve\(this\.onExecute\(payload\)\)/);
assert.match(pane, /result\.status === 'continue'/);
assert.match(pane, /commitBtn\.textContent = String\(result\.buttonLabel \|\| 'Commit Operation'\)/);
assert.match(pane, /this\.resetCommitButton\(\)/, 'successful sketch commit returns the shared button to its reusable state');
assert.match(pane, /commitBtn\.textContent = 'Committing…'/);

// Second click reaches authoritative sketch harden endpoint; Cancel still
// invokes server rollback through the existing cancel controller.
assert.match(index, /command: 'SKETCH_COMMIT'/);
assert.match(index, /return \{ \.\.\.result, status: 'success' \}/);
assert.match(index, /window\.__gp3dCommitSketchSession = _saveDraftSketch/);
assert.match(server, /elif command == "SKETCH_COMMIT":/);
assert.match(server, /finalize_sketch_session\(/);

console.log('New Sketch → Commit Operation creates ghost plane → Commit Operation hardens DAG: PASS');

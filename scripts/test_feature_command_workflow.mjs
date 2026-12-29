import fs from 'node:fs';
import assert from 'node:assert/strict';

const index = fs.readFileSync(new URL('../src/client/index.html', import.meta.url), 'utf8');
const pane = fs.readFileSync(new URL('../src/client/js/action_pane_ui.js', import.meta.url), 'utf8');
const server = fs.readFileSync(new URL('../src/server/app.py', import.meta.url), 'utf8');
const operations = fs.readFileSync(new URL('../src/core/feature_ops.py', import.meta.url), 'utf8');
const toolbar = fs.readFileSync(new URL('../src/client/js/toolbar_ui.js', import.meta.url), 'utf8');

for (const command of ['FEATURE_EXTRUDE', 'FEATURE_FILLET', 'FEATURE_CHAMFER', 'FEATURE_HOLE', 'FEATURE_SHELL', 'FEATURE_DRAFT', 'FEATURE_LOFT', 'FEATURE_SWEEP', 'FEATURE_RULED_SURFACE']) {
  assert.ok(index.includes(command), `${command} must be wired in the CAD GUI`);
  assert.ok(server.includes(command), `${command} must have a server execution branch`);
}
assert.match(index, /const featurePickModes = \{[^}]*FEATURE_RULED_SURFACE: 'edge'[^}]*\}/);
for (const mode of ["FEATURE_FILLET: 'edge'", "FEATURE_CHAMFER: 'edge'", "FEATURE_HOLE: 'face'", "FEATURE_SHELL: 'face'", "FEATURE_DRAFT: 'face'"]) assert.ok(index.includes(mode), `${mode} selection filter must remain registered`);
assert.match(index, /inputCtrl\.setFilter\(mode\)/);
assert.match(index, /Select one or more edges in the viewport before committing/);
assert.match(index, /Select a face in the viewport before committing/);
assert.match(index, /partIds\.length !== 1/);
assert.match(index, /data\.brep_committed \? 'Yes' : 'No'/);
assert.match(pane, /FEATURE_FILLET:/);
assert.match(pane, /FEATURE_CHAMFER:/);
assert.match(pane, /FEATURE_HOLE:/);
assert.match(pane, /FEATURE_SHELL:/);
assert.match(pane, /FEATURE_DRAFT:/);
assert.match(server, /if command == \"FEATURE_LOFT\" and params.get\(\"edge_points\"\)/);
assert.match(server, /elif command == \"FEATURE_RULED_SURFACE\":/);
assert.match(server, /FEATURE_DRAFT_ANGLE.*FEATURE_DRAFT/);
assert.match(server, /elif command == \"FEATURE_SWEEP\":/);
assert.match(server, /apply_draft_angle\(/);
assert.match(server, /part_id=feature_target\.part_id/);
assert.match(pane, /depthInput\.disabled = !!throughAll\.checked/);
assert.match(operations, /def surface_from_selected_edges\(/);
for (const operation of ['def apply_fillet(', 'def apply_chamfer(', 'def apply_hole(', 'def apply_shell(', 'def apply_draft_angle(']) {
  assert.ok(operations.includes(operation), `${operation} must be implemented`);
}
assert.match(operations, /The drill did not intersect the selected body/);
assert.match(server, /brep_committed=feature_shape is not None/);

// Extrude must have the same complete action-pane lifecycle as the other
// parametric features: activation mounts the form, commit reaches the API,
// failures remain visible/retryable, and success refreshes the authoritative DAG.
assert.match(index, /if \(cmd === 'FEATURE_EXTRUDE' && data === null\)/);
assert.match(index, /getSelectedDraftObjects\?\.\(\) \|\| \[\]/);
assert.match(index, /cmd === 'FEATURE_EXTRUDE' && data && \(data\.status === 'error' \|\| data\.error\)/);
assert.match(index, /cmd === 'FEATURE_EXTRUDE' && data && data\.document/);
assert.match(index, /syncRenderRegistryFromDoc\(data\.document, data\.parts_geometry\)/);
assert.match(index, /Extrude feature committed to the document and DAG/);
assert.match(index, /return response;/);
assert.match(pane, /const result = await Promise\.resolve\(this\.onExecute\(payload\)\)/);
assert.match(pane, /commitBtn\.textContent = 'Committing…'/);
assert.match(pane, /this\.resetCommitButton\(\)/);
assert.match(pane, /commitBtn\.textContent = 'Commit Operation'/);
assert.doesNotMatch(pane, /commitBtn\.textContent = 'Committed'/, 'Commit Operation must remain reusable after a successful feature');
assert.match(pane, /commitBtn\.disabled = !!result\.disabled/, 'multi-stage commands can keep Commit Operation disabled until prerequisites return');
assert.match(pane, /commitBtn\.disabled = false/);
assert.match(server, /extrude_committed_sketch\(part, raw_dist, selected_draft_ids\)/);
assert.match(server, /feature_target\.feature_dag\.add_feature\(FeatureNode\(/);
assert.match(toolbar, /async executeAction\(tool, overrideParams = \{\}\)/);

console.log('Feature command workflow source checks: PASS');

import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const read = (path) => readFile(new URL(`../${path}`, import.meta.url), 'utf8');
const paneHost = await read('src/client/js/contextual_pane_host.js');
const toolbar = await read('src/client/js/toolbar_ui.js');
const index = await read('src/client/index.html');
const actionPane = await read('src/client/js/action_pane_ui.js');
const electrical = await read('src/client/js/electrical_workbench.js');
const units = await read('src/client/js/unit_preferences.js');
const manifest = await read('src/ui/canonical_tool_manifest.py');
const featureOps = await read('src/core/feature_ops.py');
const server = await read('src/server/app.py');

// Tool Operations owns a fixed header and a bounded flex scroll surface.
assert.match(paneHost, /\.cp-host-bar\{flex:0 0 auto;\}/);
assert.match(paneHost, /\.cp-host-surface\{[^}]*flex:1 1 auto;[^}]*min-height:0;[^}]*overflow-y:auto/);
assert.match(paneHost, /#action-pane-container\.cp-host\{[^}]*overflow:hidden/);

// Electrical/Wiring/PCB commands consolidate into a single ribbon group,
// including if future manifests distribute those command groups across rows.
assert.match(toolbar, /new Set\(\['electrical', 'wiring & electrical', 'pcb'\]\)/);
assert.match(toolbar, /primary\.appendChild\(button\)/);
assert.match(electrical, /data-ew-merged/);
assert.match(electrical, /\['cpu','PCB Lab','pcb'\]/);
assert.match(manifest, /"label": "Wire"[\s\S]*?"command": "WIRE_CREATE"[\s\S]*?"route_style"/);

// Assembly overlay controls use the same canonical tool button structure.
const assemblyStart = index.indexOf('id="gp3d-assembly-bar"');
assert.notEqual(assemblyStart, -1, 'assembly toolbar must exist');
const assemblyEnd = index.indexOf('<!-- Slide-out edge tabs', assemblyStart);
const assemblyMarkup = index.slice(assemblyStart, assemblyEnd);
const assemblyButtons = [...assemblyMarkup.matchAll(/<button[^>]*>/g)].map(([button]) => button);
assert.ok(assemblyButtons.length >= 9, 'assembly toolbar should retain its joint and mode buttons');
assert.ok(assemblyButtons.every((button) => /class="tool-btn gp3d-assy-button"/.test(button)), 'assembly buttons use the same tool-btn skin');
assert.match(assemblyMarkup, /<i data-lucide=/);
assert.match(assemblyMarkup, /<span class="tool-text">/);
assert.match(index, /if \(window\.lucide\?\.createIcons\) window\.lucide\.createIcons\(\{ root: assyBar \}\)/);

// Inch is the first-run preference; all stored/model dimensions remain mm.
assert.match(units, /DEFAULT_LINEAR_UNIT = 'in'/);
assert.match(units, /return unit === 'in' \? 25\.4/);
assert.match(actionPane, /displayToMillimeters/);
assert.match(manifest, /"key": "unit", "label": "Default Units", "type": "select", "options": \["in", "mm"\], "default": "in"/);

// Ruled surfaces, closed rings, and edge-based loft all have a real executor.
assert.match(manifest, /"command": "FEATURE_RULED_SURFACE"/);
assert.match(index, /FEATURE_RULED_SURFACE: 'edge'/);
assert.match(index, /EDGE LOFT · Select one closed edge ring, or two\/three compatible section edges/);
assert.match(actionPane, /FEATURE_RULED_SURFACE:/);
assert.match(featureOps, /def surface_from_selected_edges\(/);
assert.match(featureOps, /def _make_ordered_closed_wire\(/);
assert.match(server, /elif command == "FEATURE_RULED_SURFACE":/);
assert.match(server, /if command == "FEATURE_LOFT" and params\.get\("edge_points"\)/);

console.log('Requested UI polish checks: PASS');
console.log('Contextual Tool Operations scroll, unified Electrical toolbar, Assembly styling, inch defaults, edge Loft and Ruled Surface: PASS');

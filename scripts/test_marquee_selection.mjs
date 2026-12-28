import assert from 'node:assert/strict';
import { InputController } from '../src/client/js/input_controller.js';
import fs from 'node:fs';

const html = fs.readFileSync(new URL('../src/client/index.html', import.meta.url), 'utf8');
const server = fs.readFileSync(new URL('../src/server/app.py', import.meta.url), 'utf8');
const doc = fs.readFileSync(new URL('../src/core/document.py', import.meta.url), 'utf8');

function makeController(filter = 'part') {
  const controller = Object.create(InputController.prototype);
  controller.canvas = { width: 100, height: 100, getBoundingClientRect: () => ({ left: 0, top: 0, width: 100, height: 100 }) };
  controller.viewMatrix = new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  controller.projMatrix = new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  controller.currentFilter = filter;
  controller.csnapEnabled = true;
  controller.faceGroupCache = new Map();
  controller.selectedEntities = [];
  controller.onSelectionChange = (items) => { controller.lastCallbackSelection = items; };
  const stride = 8;
  const rows = [
    [-0.5, -0.5, 0], [0.5, -0.5, 0], [0.5, 0.5, 0], [-0.5, 0.5, 0],
  ];
  const positions = new Float32Array(rows.flatMap(([x, y, z]) => [x, y, z, 0, 0, 1, 0, 0]));
  const indices = new Uint32Array([0, 1, 2, 0, 2, 3]);
  controller.renderPartsMap = new Map([['part_test', { visible: true, positions, indices }]]);
  return controller;
}

const rect = { left: 20, top: 20, right: 80, bottom: 80 };
for (const [filter, expectedType, expectedCount] of [
  ['part', 'part', 1], ['face', 'face', 1], ['edge', 'edge', 4], ['vertex', 'vertex', 4],
]) {
  const controller = makeController(filter);
  const selected = controller.selectInScreenRect(rect, { crossing: false });
  assert.equal(selected.length, expectedCount, `${filter} window selection count`);
  assert.ok(selected.every((item) => item.type === expectedType));
  assert.equal(controller.lastCallbackSelection, selected);
}

const crossingController = makeController('part');
const crossing = crossingController.selectInScreenRect(
  { left: 45, top: 45, right: 55, bottom: 55 }, { crossing: true },
);
assert.equal(crossing.length, 1, 'right-to-left crossing selects intersecting part');
const windowController = makeController('part');
const windowSelection = windowController.selectInScreenRect(
  { left: 45, top: 45, right: 55, bottom: 55 }, { crossing: false },
);
assert.equal(windowSelection.length, 0, 'left-to-right window requires full containment');

// Crossing selection must intersect actual triangles, not merely the large
// projected bounding box around two disconnected islands of a mesh.
const disconnected = makeController('part');
const islandVertices = [
  [-0.6, -0.6, 0], [-0.2, -0.6, 0], [-0.6, -0.2, 0],
  [0.2, 0.2, 0], [0.6, 0.2, 0], [0.6, 0.6, 0],
];
disconnected.renderPartsMap.set('part_test', {
  visible: true,
  positions: new Float32Array(islandVertices.flatMap(([x, y, z]) => [x, y, z, 0, 0, 1, 0, 0])),
  indices: new Uint32Array([0, 1, 2, 3, 4, 5]),
});
const gapCrossing = disconnected.selectInScreenRect(
  { left: 48, top: 48, right: 52, bottom: 52 }, { crossing: true },
);
assert.equal(gapCrossing.length, 0, 'crossing selection does not select an empty gap inside a loose part bounding box');

// A rectangle completely inside one projected triangle still intersects it,
// even though no triangle vertex or edge crosses the rectangle.
const enclosedByTriangle = makeController('part');
const interiorCrossing = enclosedByTriangle.selectInScreenRect(
  { left: 40, top: 40, right: 44, bottom: 44 }, { crossing: true },
);
assert.equal(interiorCrossing.length, 1, 'crossing selection detects a marquee wholly inside a triangle');

const manyPoints = Array.from({ length: 120000 }, (_, i) => ({ x: i % 400, y: Math.floor(i / 400) % 300 }));
const largeBounds = makeController('part')._marqueeBounds(manyPoints);
assert.equal(largeBounds.left, 0, 'large mesh bounds compute without spread-argument limits');
assert.equal(largeBounds.right, 399);
assert.equal(largeBounds.bottom, 299);

assert.match(html, /BOX_DOUBLE_CLICK_MS/);
assert.match(html, /Fast Double-Click \+ Drag/);
assert.match(html, /BOX_ARMED_MS/);
assert.match(html, /inputCtrl\.selectInScreenRect\(rect, \{ crossing: isCrossing \}\)/);
assert.match(html, /key === 'c'/);
assert.match(html, /key === 'v'/);
assert.match(server, /cad_document\.duplicate_part\(/);
assert.match(doc, /def duplicate_part\(/);
console.log('Marquee selection and feature clipboard tests: PASS');

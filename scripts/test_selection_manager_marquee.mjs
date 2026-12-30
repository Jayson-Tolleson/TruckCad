import assert from 'node:assert/strict';
import fs from 'node:fs';

// InputController is browser-native; provide only the event surface needed by
// its constructor so the geometry selection logic can be regression-tested in Node.
globalThis.window = { addEventListener() {} };
const source = fs.readFileSync(new URL('../src/client/js/input_controller.js', import.meta.url), 'utf8');
const { InputController } = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);

const canvas = {
  width: 100,
  height: 100,
  addEventListener() {},
  getBoundingClientRect: () => ({ left: 0, top: 0, width: 100, height: 100 }),
};
const camera = {
  position: { set() {} },
  lookAt() {},
};
let lastSelection = null;
const controller = new InputController(canvas, camera, {
  onSelectionChange: (items, hit, state) => { lastSelection = { items, hit, state }; },
});
const identity = new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
controller.setMatrices(identity, identity);
const stride = 8;
const vertices = new Float32Array([
  -0.5, -0.5, 0, 0, 0, 1, 0, 0,
   0.5, -0.5, 0, 0, 0, 1, 1, 0,
   0.5,  0.5, 0, 0, 0, 1, 1, 1,
  -0.5,  0.5, 0, 0, 0, 1, 0, 1,
]);
const indices = new Uint32Array([0, 1, 2, 0, 2, 3]);
controller.setRenderParts(new Map([['body_A', { visible: true, positions: vertices, indices }]]));

const fullWindow = { minX: 20, minY: 20, maxX: 80, maxY: 80 };
const centerCrossing = { minX: 49, minY: 49, maxX: 51, maxY: 51 };

controller.setFilter('face');
const wholeFace = controller.getMarqueeSelection(fullWindow, false, 100, 100);
assert.equal(wholeFace.length, 1, 'window drag should select one fully enclosed face');
assert.equal(wholeFace[0].type, 'face');
assert.equal(wholeFace[0].entityId, 'body_A');
const crossedFace = controller.getMarqueeSelection(centerCrossing, true, 100, 100);
assert.equal(crossedFace.length, 1, 'crossing drag should select a face even when no face vertex lies inside the tiny box');

controller.setFilter('edge');
const allEdges = controller.getMarqueeSelection(fullWindow, false, 100, 100);
assert.equal(allEdges.length, 4, 'window drag should select the four outer boundary edges, not the internal triangulation diagonal');
assert.ok(allEdges.every((item) => item.type === 'edge'));
const noCenterEdge = controller.getMarqueeSelection(centerCrossing, true, 100, 100);
assert.equal(noCenterEdge.length, 0, 'crossing drag through the face interior should not select its boundary edges');

controller.setFilter('vertex');
const allVertices = controller.getMarqueeSelection(fullWindow, false, 100, 100);
assert.equal(allVertices.length, 4, 'window drag should select the four mesh vertices');
assert.ok(allVertices.every((item) => item.type === 'vertex'));
assert.equal(controller.getMarqueeSelection(centerCrossing, true, 100, 100).length, 0);

// Collinear but spatially disjoint edges must not count as crossing the box.
// The candidate edge lies on the marquee's top boundary line, but entirely to
// its right; this guards against false positives from a zero-orientation-only
// segment intersection test.
const farEdgeVertices = new Float32Array([
  0.6, 0.02, 0, 0, 0, 1, 0, 0,
  0.8, 0.02, 0, 0, 0, 1, 1, 0,
  0.7, 0.40, 0, 0, 0, 1, 0.5, 1,
]);
controller.setRenderParts(new Map([['far_edge', { visible: true, positions: farEdgeVertices, indices: new Uint32Array([0, 1, 2]) }]]));
controller.setFilter('edge');
assert.equal(controller.getMarqueeSelection(centerCrossing, true, 100, 100).length, 0,
  'a collinear edge outside the marquee must not be falsely selected');

// If a mesh has no grouped boundary metadata, edge marquee falls back to the
// same unique triangle edges used by click selection.
controller.setRenderParts(new Map([['body_A', { visible: true, positions: vertices, indices }]]));
controller._getFaceTopology = () => ({ groups: [{ face_id: 0, triangle_indices: [0], boundary_edges: [], normal: [0, 0, 1] }] });
const triangleEdges = controller.getMarqueeSelection(fullWindow, false, 100, 100);
assert.equal(triangleEdges.length, 5, 'edge marquee should fall back to unique triangle edges when boundary metadata is unavailable');

controller.setRenderParts(new Map([['body_A', { visible: true, positions: vertices, indices }]]));
controller.setSelectedEntities(allVertices);
assert.equal(lastSelection.items.length, 4, 'marquee selection must flow through the normal selection callback');
assert.equal(lastSelection.hit.type, 'vertex');
assert.equal(lastSelection.state.sub_entity.type, 'VERTEX');
assert.equal(lastSelection.state.multi_select, true);

// Source-level contract: Shift+left-drag remains the only box-activation gesture.
const html = fs.readFileSync(new URL('../src/client/index.html', import.meta.url), 'utf8');
assert.match(html, /if \(draftState\.active \|\| !e\.shiftKey \|\| e\.button !== 0\) return/);
assert.match(html, /inputCtrl\.getMarqueeSelection\(/);
assert.match(html, /inputCtrl\.setSelectedEntities\(subEntities\)/);

console.log('Selection Manager marquee tests: PASS');
console.log('Shift+drag gesture preserved; PART/FACE/EDGE/VERTEX routing and window/crossing geometry selection PASS');

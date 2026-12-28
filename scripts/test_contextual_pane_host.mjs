import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

class FakeElement {
  constructor(tag = 'div') {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.dataset = {};
    this.attributes = {};
    this.className = '';
    this.classList = { add: (...names) => { this._classes = new Set([...(this._classes || []), ...names]); } };
    this.textContent = '';
    this.style = {};
    this.title = '';
  }
  append(...nodes) { for (const node of nodes) this.appendChild(node); }
  appendChild(node) { this.children.push(node); node.parentElement = this; return node; }
  replaceChildren(...nodes) { this.children = []; for (const node of nodes) this.appendChild(node); }
  replaceChildrenSafe(...nodes) { this.replaceChildren(...nodes); }
  setAttribute(key, value) { this.attributes[key] = String(value); }
  removeAttribute(key) { delete this.attributes[key]; }
  dispatchEvent(event) { this.lastEvent = event; return true; }
  get firstElementChild() { return this.children[0] || null; }
  get isConnected() { return true; }
}

const container = new FakeElement('div');
const head = new FakeElement('head');
globalThis.document = {
  getElementById: (id) => id === 'action-pane-container' ? container : null,
  createElement: (tag) => new FakeElement(tag),
  head,
};
globalThis.CustomEvent = class CustomEvent { constructor(type, init = {}) { this.type = type; this.detail = init.detail; } };

const source = await readFile(new URL('../src/client/js/contextual_pane_host.js', import.meta.url), 'utf8');
const { ContextualPaneHost } = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);
const host = new ContextualPaneHost('action-pane-container');
const cad = host.acquire('cad', { title: 'CAD / MODELING' });
const electrical = host.acquire('electrical', { title: 'ELECTRICAL WORKBENCH' });

cad.element.textContent = 'CAD tool content';
electrical.element.textContent = 'Multimeter content';
cad.activate({ subtitle: 'Extrude', stateLabel: 'Selection' });
assert.equal(host.activeOwner, 'cad');
assert.equal(host.surface.firstElementChild, cad.element);
assert.equal(host.getSnapshot().visibleOwner, 'cad');

electrical.activate({ subtitle: 'Digital multimeter' });
assert.equal(host.activeOwner, 'electrical');
assert.equal(host.surface.firstElementChild, electrical.element);
assert.equal(host.getSnapshot().visibleOwner, 'electrical');
assert.equal(cad.element.textContent, 'CAD tool content', 'inactive CAD surface retains its content');
assert.equal(electrical.element.textContent, 'Multimeter content');

electrical.setStatus('Measurement ready', 'success');
assert.equal(host.state.textContent, 'Measurement ready');
assert.equal(host.state.dataset.level, 'success');

cad.activate({ subtitle: 'Fillet' });
assert.equal(host.getSnapshot().owners.length, 2);
assert.equal(host.getSnapshot().visibleOwner, 'cad');
assert.equal(host.deactivate('cad'), true);
assert.equal(host.activeOwner, null);
assert.equal(host.surface.firstElementChild, host.empty);

console.log('Contextual Pane Host tests: PASS');

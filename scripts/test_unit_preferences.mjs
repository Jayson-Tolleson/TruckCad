import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import { pathToFileURL } from 'node:url';
import path from 'node:path';

const moduleUrl = pathToFileURL(path.resolve('src/client/js/unit_preferences.js')).href;
const source = fs.readFileSync(new URL(moduleUrl), 'utf8');
const storage = new Map();
const listeners = new Map();
const context = {
  exports: {},
  localStorage: { getItem: (k) => storage.get(k) ?? null, setItem: (k, v) => storage.set(k, String(v)) },
  window: { dispatchEvent: (event) => listeners.set(event.type, event.detail) },
  CustomEvent: class { constructor(type, init) { this.type = type; this.detail = init.detail; } },
};
const transformed = source.replace(/export function /g, 'function ').replace(/export const /g, 'const ') +
  '\nexports.getLinearUnit=getLinearUnit;exports.setLinearUnit=setLinearUnit;exports.millimetersToDisplay=millimetersToDisplay;exports.displayToMillimeters=displayToMillimeters;';
vm.runInNewContext(transformed, context);
const units = context.exports;
assert.equal(units.getLinearUnit(), 'in', 'inch must be the default when no preference is stored');
assert.equal(units.millimetersToDisplay(25.4, 'in'), 1);
assert.equal(units.displayToMillimeters(1, 'in'), 25.4);
assert.equal(units.setLinearUnit('in'), 'in');
assert.equal(JSON.parse(storage.get('gp3d_unit_preferences_v1')).linearUnit, 'in');
assert.equal(listeners.get('gp3d:units-changed').linearUnit, 'in');
console.log('Unit preference tests passed.');

import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import { dirname, resolve } from 'node:path';

const root = resolve(dirname(new URL(import.meta.url).pathname), '..');
const loadModule = async (relative) => {
  const source = await readFile(resolve(root, relative), 'utf8');
  return import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);
};

const { BreadboardLab } = await loadModule('src/client/js/breadboard_lab.js');
const { PCBWorkbench } = await loadModule('src/client/js/pcb_workbench.js');

// Counter demo: the button's two contacts, rail wires, counter pins and LCD
// data bus are represented as real connected breadboard nodes.
const bench = new BreadboardLab();
bench._makeDemo();
let lcd = bench.state.components.find((c) => c.kind === 'lcd');
bench._simulate();
assert.equal(lcd.displayValue, 0, 'unclocked counter should display zero');
const clockButton = bench.state.components.find((c) => c.kind === 'button');
bench._pulseButton(clockButton);
bench._simulate();
assert.equal(bench.state.counter, 1, 'valid clock pulse increments counter');
assert.equal(lcd.displayValue, 1, 'LCD should read the connected counter bus');
for (let i = 0; i < 15; i += 1) bench._pulseButton(clockButton);
bench._simulate();
assert.equal(bench.state.counter, 0, '4-bit counter wraps after sixteen pulses');
assert.equal(lcd.displayValue, 0, 'LCD follows counter rollover');

// Gate truth table and LED state are calculated from connected nets.
const logic = new BreadboardLab();
const pins = logic._dipPins(2, 14);
logic.state = {
  counter: 0,
  components: [
    { id: 'u1', kind: 'chip', type: '74HC08', pins },
    { id: 'd1', kind: 'led', pins: { 1: 'e20', 2: 'e21' }, ledOn: false },
  ],
  wires: [
    { a: pins[14], b: 'tp1' }, { a: pins[7], b: 'tn1' },
    { a: pins[1], b: 'tp1' }, { a: pins[2], b: 'tp1' },
    { a: pins[3], b: 'e20' }, { a: 'e21', b: 'tn1' },
  ],
};
logic._simulate();
assert.equal(logic.state.components.find((c) => c.kind === 'led').ledOn, true, 'AND output drives LED high');
logic.state.wires = logic.state.wires.filter((w) => !(w.a === pins[2] && w.b === 'tp1'));
logic.state.wires.push({ a: pins[2], b: 'tn1' });
logic._simulate();
assert.equal(logic.state.components.find((c) => c.kind === 'led').ledOn, false, 'AND output goes low for a low input');

// PCB starter: rectangular pads, copper trace and drill output are generated.
const pcb = new PCBWorkbench();
pcb.state.components.push({
  id: 'r1', ref: 'R1', part: 'R_0805', x: 20, y: 20, rotation: 0,
  pads: [{ number: 1, x: 19, y: 20, net: '' }, { number: 2, x: 21, y: 20, net: '' }],
});
pcb.state.traces.push({ id: 't1', a: { x: 19, y: 20 }, b: { x: 21, y: 20 }, width: 0.2, net: 'NET1' });
assert.deepEqual(pcb._drc(), []);
const copper = pcb._makeCopperGerber();
assert.match(copper, /%ADD\d+R,1\.200X1\.400\*%/, 'SMD pad land pattern should export rectangular aperture');
assert.match(copper, /D01\*/, 'track should export as Gerber draw');
assert.match(pcb._makeOutlineGerber(), /Edge_Cuts/);
assert.match(pcb._makeMaskGerber(), /F_Mask/);
assert.match(pcb._makeDrill(), /M30/);
const imported = pcb._parseGerber(copper, 'F_Cu.gbr');
assert.ok(imported.primitives.length >= 3, 'Gerber importer reads pad flashes and trace draw');
pcb.state.components[0].pads[0].x = -1;
assert.ok(pcb._drc().some((x) => x.includes('outside board outline')));
const zip = pcb._zipStore({ 'Gerber/F_Cu.gbr': copper, 'Documents/BOM.csv': pcb._bom() });
const zipBytes = new Uint8Array(await zip.arrayBuffer());
assert.equal(zipBytes[0], 0x50);
assert.equal(zipBytes[1], 0x4b);

console.log('Frontend workbench tests: PASS');
console.log('Breadboard: counter/LCD clocking and 74HC08 LED truth table PASS');
console.log('PCB: Gerber generation/import, Excellon, DRC guard and ZIP bundle PASS');

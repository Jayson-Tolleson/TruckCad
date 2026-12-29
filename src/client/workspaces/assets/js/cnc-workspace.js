import { parseGCode, formatDuration } from './gcode-engine.js';
import { createManufacturingSession } from './session-bridge.js';
import { CncMachineSimulator } from './cnc-simulator.js';
import { downloadText } from './postprocessors.js';
import { generateFacingProgram } from './basic-cam.js';

const $ = id => document.getElementById(id);
const session = createManufacturingSession({ role: 'cnc-simulator' });
const canvas = $('cnc-canvas');
let parsedProgram = null;
let currentPart = null;
let currentSource = 'demo';

const simulator = new CncMachineSimulator(canvas, {
  onProgress: progress => updateProgress(progress)
});

const DEMO_GCODE = `(${`GeoParametric3D`} CNC demonstration — 3 axis facing pass)
G21 G90 G17 G94
G54
T1 M6
S8000 M3
G0 X-55 Y-30 Z18
G1 Z-3 F180
G1 X55 F550
G0 Z18
G0 Y-15
G1 Z-3 F180
G1 X-55 F550
G0 Z18
G0 Y0
G1 Z-3 F180
G1 X55 F550
G0 Z18
G0 Y15
G1 Z-3 F180
G1 X-55 F550
G0 Z18
M5
M30`;

function machineLimits() {
  const x = Math.max(100, Math.min(5000, number('machine-x', 600)));
  const y = Math.max(100, Math.min(5000, number('machine-y', 400)));
  const z = Math.max(100, Math.min(5000, number('machine-z', 300)));
  return {
    x: { min: -x / 2, max: x / 2 },
    y: { min: -y / 2, max: y / 2 },
    z: { min: -z, max: z },
    a: { min: -360000, max: 360000 }
  };
}
function number(id, fallback) {
  const value = Number($(id)?.value);
  return Number.isFinite(value) ? value : fallback;
}
function configFromUi() {
  return {
    travelX: Math.max(100, Math.min(5000, number('machine-x', 600))),
    travelY: Math.max(100, Math.min(5000, number('machine-y', 400))),
    travelZ: Math.max(100, Math.min(5000, number('machine-z', 300))),
    spindleRpm: Math.max(0, Math.min(30000, number('spindle-rpm', 12000))),
    spindlePower: Math.max(0.1, Math.min(30, number('spindle-power', 2.2))),
    fourthAxis: $('fourth-axis')?.checked === true,
    coolant: $('coolant-enabled')?.checked === true,
    chips: $('chips-enabled')?.checked !== false,
    simulationSpeed: number('simulation-speed', 12),
    stockX: Math.max(10, Math.min(4500, number('stock-x', 160))),
    stockY: Math.max(10, Math.min(4500, number('stock-y', 100))),
    stockZ: Math.max(1, Math.min(4500, number('stock-z', 20))),
    stockMaterial: $('stock-material')?.value || '6061-T6 Aluminum',
    workholding: $('workholding')?.value || 'Machine vise',
    tool: selectedTool()
  };
}
function selectedTool() {
  const option = $('tool-type')?.selectedOptions?.[0];
  return {
    number: Number($('tool-number')?.value || option?.dataset.tool || 1),
    name: option?.textContent?.trim() || '6 mm Flat End Mill',
    type: $('tool-type')?.value || 'flat',
    diameter: Math.max(0.2, Math.min(200, number('tool-diameter', 6))),
    includedAngle: number('tool-angle', 90)
  };
}
function setText(id, value) { if ($(id)) $(id).textContent = value; }
function setStatus(text, kind = 'neutral') {
  const el = $('machine-status');
  if (!el) return;
  el.textContent = text;
  el.dataset.state = kind;
}
function updateProgress(progress) {
  if ($('simulation-progress')) $('simulation-progress').value = progress.percent || 0;
  setText('progress-label', `${Math.round(progress.percent || 0)}% • ${Math.floor(progress.current || 0)} / ${progress.total || 0} moves`);
  setText('position-label', `X ${progress.position.x.toFixed(2)}   Y ${progress.position.y.toFixed(2)}   Z ${progress.position.z.toFixed(2)}   A ${progress.position.a.toFixed(1)}°`);
  setText('removed-volume', `${Math.round(progress.removedVolume || 0).toLocaleString()} mm³ (height-field estimate)`);
  setText('active-tool-label', `T${simulator.activeTool?.number || 1} · ${simulator.activeTool?.name || 'Tool'}`);
  if (progress.finished) setStatus('Program complete — simulation only', 'success');
  else if (progress.playing) setStatus('Cycle running — virtual machine', 'running');
  else if (parsedProgram) setStatus('Program loaded — machine idle', 'ready');
}
function updatePartPanel(selection) {
  currentPart = selection?.selected?.[0] || null;
  const box = $('selected-part-card');
  if (!currentPart) {
    setText('selected-part-name', 'No CAD part selected');
    setText('selected-part-meta', 'Select a part in GeoParametric3D to share its identity and bounding envelope.');
    if (box) box.dataset.present = 'false';
    return;
  }
  setText('selected-part-name', currentPart.name || 'Selected CAD part');
  const bounds = currentPart.bounding_box;
  let dimensions = '';
  if (bounds?.min && bounds?.max) {
    const dx = Math.abs(bounds.max[0] - bounds.min[0]);
    const dy = Math.abs(bounds.max[1] - bounds.min[1]);
    const dz = Math.abs(bounds.max[2] - bounds.min[2]);
    dimensions = `${dx.toFixed(1)} × ${dy.toFixed(1)} × ${dz.toFixed(1)} mm`;
  }
  setText('selected-part-meta', [currentPart.material, dimensions, currentPart.id].filter(Boolean).join(' • ') || 'CAD selection received');
  if (box) box.dataset.present = 'true';
}
function analyseProgram(source, { load = true } = {}) {
  const result = parseGCode(source, { limits: machineLimits() });
  parsedProgram = result;
  if (load) simulator.setProgram(result);
  setText('program-moves', result.moveCount.toLocaleString());
  setText('program-cuts', result.cuttingMoveCount.toLocaleString());
  setText('program-time', formatDuration(result.estimatedMinutes));
  setText('program-bounds', `X ${result.bounds.x.min.toFixed(1)}…${result.bounds.x.max.toFixed(1)} | Y ${result.bounds.y.min.toFixed(1)}…${result.bounds.y.max.toFixed(1)} | Z ${result.bounds.z.min.toFixed(1)}…${result.bounds.z.max.toFixed(1)}`);
  const messages = [...result.errors.map(e => `ERROR: ${e}`), ...result.warnings.map(w => `WARN: ${w}`)];
  const list = $('program-diagnostics');
  if (list) list.innerHTML = messages.length
    ? messages.map(message => `<div class="diagnostic ${message.startsWith('ERROR') ? 'error' : 'warning'}">${escapeHtml(message)}</div>`).join('')
    : '<div class="diagnostic ok">No parser warnings or machine travel violations detected.</div>';
  if (result.errors.length) setStatus(`${result.errors.length} travel violation(s) — inspect before simulation`, 'error');
  else setStatus('Program parsed — simulation ready', 'ready');
  return result;
}
function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
}
function updateConfig() {
  const config = configFromUi();
  simulator.updateConfig(config);
  session.send('cnc:machine-config', {
    travelX: config.travelX, travelY: config.travelY, travelZ: config.travelZ,
    spindleRpm: config.spindleRpm, spindlePower: config.spindlePower,
    fourthAxis: config.fourthAxis, coolant: config.coolant,
    stockX: config.stockX, stockY: config.stockY, stockZ: config.stockZ,
    stockMaterial: config.stockMaterial, workholding: config.workholding, tool: config.tool
  });
  if ($('gcode-program')?.value.trim()) analyseProgram($('gcode-program').value, { load: true });
  if (config.stockX > config.travelX || config.stockY > config.travelY || config.stockZ > config.travelZ) {
    setStatus('Stock blank exceeds at least one configured machine travel dimension.', 'warning');
  }
}
function applyPartEnvelope() {
  const box = currentPart?.bounding_box;
  if (!Array.isArray(box?.min) || !Array.isArray(box?.max) || box.min.length < 3 || box.max.length < 3) {
    setStatus('The selected CAD object did not provide a bounding box.', 'warning');
    return;
  }
  $('stock-x').value = Math.max(10, Math.abs(box.max[0] - box.min[0]) + 12).toFixed(1);
  $('stock-y').value = Math.max(10, Math.abs(box.max[1] - box.min[1]) + 12).toFixed(1);
  $('stock-z').value = Math.max(3, Math.abs(box.max[2] - box.min[2]) + 4).toFixed(1);
  updateConfig();
  const cfg = configFromUi();
  if (cfg.stockX > cfg.travelX || cfg.stockY > cfg.travelY || cfg.stockZ > cfg.travelZ) {
    setStatus('CAD stock envelope exceeds the configured machine travel. Increase the machine size before simulating.', 'warning');
  } else {
    setStatus('Stock envelope sized from the CAD part, with machining allowance.', 'success');
  }
}

$('gcode-program').value = DEMO_GCODE;
updateConfig();
analyseProgram(DEMO_GCODE);

$('btn-machine-apply')?.addEventListener('click', updateConfig);
$('btn-view-reset')?.addEventListener('click', () => simulator.webgl?.resetCamera());
$('btn-stock-from-cad')?.addEventListener('click', applyPartEnvelope);
$('btn-sim-play')?.addEventListener('click', () => {
  if (parsedProgram?.errors?.length) {
    setStatus('Simulation blocked by travel-limit errors. Fix the program or machine setup first.', 'error');
    return;
  }
  simulator.play();
});
$('btn-sim-pause')?.addEventListener('click', () => simulator.pause());
$('btn-sim-step')?.addEventListener('click', () => {
  if (parsedProgram?.errors?.length) {
    setStatus('Single-step blocked by machine travel errors. Correct the program or machine setup first.', 'error');
    return;
  }
  simulator.step();
});
$('btn-sim-reset')?.addEventListener('click', () => simulator.reset());
$('btn-program-analyse')?.addEventListener('click', () => analyseProgram($('gcode-program').value));
$('btn-generate-facing')?.addEventListener('click', () => {
  try {
    const generated = generateFacingProgram({
      stockX: number('stock-x', 160), stockY: number('stock-y', 100),
      toolDiameter: number('tool-diameter', 6),
      spindleRpm: number('spindle-rpm', 8000),
      toolNumber: number('tool-number', 1)
    });
    $('gcode-program').value = generated.gcode;
    currentSource = `Generated ${generated.operation} operation`;
    setText('program-source', `${currentSource} • ${generated.rows} raster passes`);
    const result = analyseProgram(generated.gcode);
    setStatus(result.errors.length ? 'Generated facing path exceeds configured machine travel.' : 'Basic 2.5D facing path generated from stock envelope.', result.errors.length ? 'error' : 'success');
  } catch (error) {
    setStatus(error.message || 'Unable to generate facing path.', 'error');
  }
});
$('btn-program-load')?.addEventListener('click', () => {
  const result = analyseProgram($('gcode-program').value);
  if (result.errors.length) setStatus('Loaded for inspection, but simulation is blocked by machine travel violations.', 'error');
});
$('btn-program-download')?.addEventListener('click', () => downloadText('geoparametric3d-program.ngc', $('gcode-program').value, 'text/x-gcode'));
$('btn-open-linuxcnc')?.addEventListener('click', () => window.open(`/cad/workspaces/linuxcnc?session=${encodeURIComponent(session.session)}`, '_blank', 'noopener,noreferrer'));
$('btn-machine-reset-stock')?.addEventListener('click', () => { simulator.reset(); setStatus('Stock reset to the configured raw blank.', 'ready'); });
$('program-file')?.addEventListener('change', async event => {
  const file = event.target.files?.[0];
  if (!file) return;
  $('gcode-program').value = await file.text();
  currentSource = file.name;
  analyseProgram($('gcode-program').value);
  setText('program-source', file.name);
});
$('gcode-program')?.addEventListener('input', () => setText('program-source', 'Edited in CNC workspace'));


for (const id of ['machine-x', 'machine-y', 'machine-z', 'spindle-rpm', 'spindle-power', 'coolant-enabled', 'chips-enabled', 'stock-x', 'stock-y', 'stock-z', 'stock-material', 'tool-type', 'tool-diameter', 'tool-angle', 'simulation-speed']) {
  $(id)?.addEventListener('change', updateConfig);
}
$('workholding')?.addEventListener('change', () => {
  if ($('workholding').value === 'Rotary chuck') $('fourth-axis').checked = true;
  updateConfig();
});
$('fourth-axis')?.addEventListener('change', () => {
  if (!$('fourth-axis').checked && $('workholding').value === 'Rotary chuck') $('workholding').value = 'Machine vise';
  updateConfig();
});

session.subscribe(message => {
  if (!message || message.session !== session.session) return;
  if (message.type === 'cad:selection') updatePartPanel(message.payload);
  if (message.type === 'linuxcnc:gcode' && message.payload?.source) {
    $('gcode-program').value = message.payload.source;
    setText('program-source', `Received from LinuxCNC • ${message.payload.profile || 'G-code'}`);
    analyseProgram($('gcode-program').value);
    setStatus('G-code received from LinuxCNC workspace.', 'success');
  }
});
const latestSelection = session.requestCadSnapshot();
if (latestSelection?.payload) updatePartPanel(latestSelection.payload);
const latestGcode = session.readLatest('linuxcnc:gcode');
if (latestGcode?.payload?.source) {
  $('gcode-program').value = latestGcode.payload.source;
  setText('program-source', `Received from LinuxCNC • ${latestGcode.payload.profile || 'G-code'}`);
  analyseProgram(latestGcode.payload.source);
}
session.send('workspace:ready', { workspace: 'cnc-simulator' });

window.addEventListener('beforeunload', () => {
  simulator.dispose();
  session.close();
});

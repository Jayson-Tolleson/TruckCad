import { parseGCode, formatDuration } from './gcode-engine.js';
import { createManufacturingSession } from './session-bridge.js';
import { postProcessProgram, downloadText } from './postprocessors.js';

const $ = id => document.getElementById(id);
const session = createManufacturingSession({ role: 'linuxcnc-workspace' });
const SAMPLE = `(GeoParametric3D — LinuxCNC sample program)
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
M5
M30`;
let selectedPart = null;
let latestAnalysis = null;

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
}
function setText(id, value) { if ($(id)) $(id).textContent = value; }
function machineLimits() {
  const x = Math.max(100, Number($('limit-x')?.value) || 600);
  const y = Math.max(100, Number($('limit-y')?.value) || 400);
  const z = Math.max(100, Number($('limit-z')?.value) || 300);
  return { x: { min: -x / 2, max: x / 2 }, y: { min: -y / 2, max: y / 2 }, z: { min: -z, max: z }, a: { min: -360000, max: 360000 } };
}
function applyMachineConfig(config) {
  if (!config) return;
  if (Number.isFinite(Number(config.travelX))) $('limit-x').value = Number(config.travelX);
  if (Number.isFinite(Number(config.travelY))) $('limit-y').value = Number(config.travelY);
  if (Number.isFinite(Number(config.travelZ))) $('limit-z').value = Number(config.travelZ);
  setText('machine-sync-status', 'Synced from CNC simulator machine setup');
  analyze();
}
function updateSelection(selection) {
  selectedPart = selection?.selected?.[0] || null;
  setText('cad-part-name', selectedPart?.name || 'No CAD selection received');
  setText('cad-part-meta', selectedPart ? [selectedPart.material, selectedPart.id].filter(Boolean).join(' • ') : 'Select a part in the CAD tab. The bridge shares its identity and bounding box.');
}
function analyze() {
  const result = parseGCode($('linuxcnc-code').value, { limits: machineLimits() });
  latestAnalysis = result;
  setText('stat-moves', result.moveCount.toLocaleString());
  setText('stat-cuts', result.cuttingMoveCount.toLocaleString());
  setText('stat-time', formatDuration(result.estimatedMinutes));
  setText('stat-tool', String(result.tool || 1));
  setText('stat-extents', `X ${result.bounds.x.min.toFixed(1)}…${result.bounds.x.max.toFixed(1)} mm · Y ${result.bounds.y.min.toFixed(1)}…${result.bounds.y.max.toFixed(1)} mm · Z ${result.bounds.z.min.toFixed(1)}…${result.bounds.z.max.toFixed(1)} mm`);
  const diagnostics = [...result.errors.map(item => ({ kind: 'error', text: item })), ...result.warnings.map(item => ({ kind: 'warning', text: item }))];
  $('linuxcnc-diagnostics').innerHTML = diagnostics.length
    ? diagnostics.map(item => `<div class="diagnostic ${item.kind}">${escapeHtml(item.kind.toUpperCase())}: ${escapeHtml(item.text)}</div>`).join('')
    : '<div class="diagnostic ok">No parser warnings or configured travel violations found.</div>';
  const status = $('program-validation');
  status.textContent = result.errors.length ? `${result.errors.length} machine travel violation(s)` : 'Program parsed for offline review';
  status.dataset.state = result.errors.length ? 'error' : 'success';
  return result;
}

$('linuxcnc-code').value = SAMPLE;
$('btn-linuxcnc-analyse')?.addEventListener('click', analyze);
$('btn-linuxcnc-download')?.addEventListener('click', () => {
  const checked = analyze();
  if (checked.errors.length) {
    $('post-warnings').innerHTML = '<div class="diagnostic error">Export blocked: correct configured machine travel violations first.</div>';
    return;
  }
  const result = postProcessProgram($('linuxcnc-code').value, $('post-profile').value, {
    grblRotaryEnabled: $('grbl-rotary-enabled')?.checked === true
  });
  if (result.warnings.length) {
    $('post-warnings').innerHTML = result.warnings.map(warning => `<div class="diagnostic warning">${escapeHtml(warning)}</div>`).join('');
  } else $('post-warnings').innerHTML = '';
  const ext = $('post-profile').value === 'linuxcnc' ? 'ngc' : 'nc';
  downloadText(`geoparametric3d-${$('post-profile').value}.${ext}`, result.output, 'text/x-gcode');
});
$('btn-linuxcnc-send-cnc')?.addEventListener('click', () => {
  const result = analyze();
  if (result.errors.length) {
    $('post-warnings').innerHTML = '<div class="diagnostic error">Correct machine travel violations before sending the program to the virtual CNC simulator.</div>';
    return;
  }
  session.send('linuxcnc:gcode', { source: $('linuxcnc-code').value, profile: $('post-profile').value });
  window.open(`/cad/workspaces/cnc?session=${encodeURIComponent(session.session)}`, '_blank', 'noopener,noreferrer');
});
$('btn-linuxcnc-open-cnc')?.addEventListener('click', () => window.open(`/cad/workspaces/cnc?session=${encodeURIComponent(session.session)}`, '_blank', 'noopener,noreferrer'));
$('btn-linuxcnc-load')?.addEventListener('click', () => $('linuxcnc-file')?.click());
$('linuxcnc-file')?.addEventListener('change', async event => {
  const file = event.target.files?.[0];
  if (!file) return;
  $('linuxcnc-code').value = await file.text();
  setText('linuxcnc-filename', file.name);
  analyze();
});
$('btn-linuxcnc-use-sample')?.addEventListener('click', () => { $('linuxcnc-code').value = SAMPLE; setText('linuxcnc-filename', 'Built-in sample'); analyze(); });
for (const id of ['limit-x', 'limit-y', 'limit-z']) $(id)?.addEventListener('change', analyze);

session.subscribe(message => {
  if (!message || message.session !== session.session) return;
  if (message.type === 'cad:selection') updateSelection(message.payload);
  if (message.type === 'cnc:machine-config') applyMachineConfig(message.payload);
});
const latest = session.requestCadSnapshot();
const latestMachineConfig = session.readLatest('cnc:machine-config');
if (latestMachineConfig?.payload) applyMachineConfig(latestMachineConfig.payload);
if (latest?.payload) updateSelection(latest.payload);
analyze();
session.send('workspace:ready', { workspace: 'linuxcnc' });
window.addEventListener('beforeunload', () => session.close());

/* Same-origin cross-tab bridge shared by CAD, CNC simulator and LinuxCNC workspace. */
export const MANUFACTURING_CHANNEL_PREFIX = 'gp3d-manufacturing-v1';

function safeParse(value) {
  try { return value ? JSON.parse(value) : null; } catch { return null; }
}

export function getWorkspaceSession() {
  const params = new URLSearchParams(window.location.search);
  return params.get('session') || localStorage.getItem('cascadecad-active-uuid') || 'active';
}

export function createManufacturingSession(options = {}) {
  const session = options.session || getWorkspaceSession();
  const channelName = `${MANUFACTURING_CHANNEL_PREFIX}:${session}`;
  const storagePrefix = `gp3d:manufacturing:${session}:`;
  const listeners = new Set();
  const channel = typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel(channelName) : null;

  const deliver = event => {
    for (const listener of listeners) {
      try { listener(event.data); } catch (error) { console.error('[Manufacturing bridge]', error); }
    }
  };
  if (channel) channel.addEventListener('message', deliver);

  function send(type, payload = {}) {
    const message = {
      protocol: 1,
      type,
      session,
      sender: options.role || 'workspace',
      timestamp: Date.now(),
      payload
    };
    if (channel) channel.postMessage(message);
    try {
      const persistable = ['cad:selection', 'cad:document-summary', 'linuxcnc:gcode', 'cnc:machine-config'];
      if (persistable.includes(type)) localStorage.setItem(`${storagePrefix}${type}`, JSON.stringify(message));
    } catch (error) {
      console.warn('[Manufacturing bridge] localStorage persistence skipped:', error?.message || error);
    }
    return message;
  }

  function readLatest(type) {
    try { return safeParse(localStorage.getItem(`${storagePrefix}${type}`)); }
    catch { return null; }
  }

  function subscribe(listener) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  }

  function requestCadSnapshot() {
    send('manufacturing:request-cad-snapshot');
    const selection = readLatest('cad:selection');
    if (selection) deliver({ data: selection });
    return selection;
  }

  function close() {
    if (channel) {
      channel.removeEventListener('message', deliver);
      channel.close();
    }
    listeners.clear();
  }

  return { session, channelName, send, subscribe, readLatest, requestCadSnapshot, close };
}

export function summarizeCadSelection(state) {
  const ids = Array.isArray(state?.selectedIds) ? state.selectedIds : [];
  const objects = Array.isArray(state?.objects) ? state.objects : [];
  const selected = ids.length
    ? objects.filter(object => ids.includes(object.manifest_id ?? object.id ?? object.object_id))
    : [];
  return selected.map(object => ({
    id: object.manifest_id ?? object.id ?? object.object_id ?? null,
    name: object.name || object.label || 'Selected CAD part',
    material: object.material || object.engineering_material || null,
    position: Array.isArray(object.position) ? object.position.slice(0, 3) : [0, 0, 0],
    rotation: Array.isArray(object.rotation) ? object.rotation.slice(0, 3) : [0, 0, 0],
    bounding_box: object.bounding_box || object.bounds || null,
    source_format: object.source_format || object.format || null
  }));
}

export function installCadManufacturingBridge(CADState) {
  if (!CADState?.state || typeof CADState.subscribe !== 'function') {
    throw new Error('CADState with state + subscribe() is required to install the manufacturing bridge.');
  }
  let sessionId = CADState.state.projectId || 'active';
  let bridge = null;
  let unsubscribe = null;
  let lastFingerprint = '';

  const attachSession = nextSession => {
    if (bridge) bridge.close();
    if (unsubscribe) unsubscribe();
    sessionId = nextSession || 'active';
    bridge = createManufacturingSession({ session: sessionId, role: 'cad' });
    unsubscribe = bridge.subscribe(message => {
      if (message?.type === 'manufacturing:request-cad-snapshot') publish(CADState.state);
    });
    window.GP3DManufacturingBridge = bridge;
  };

  const publish = state => {
    const nextSession = state.projectId || 'active';
    if (!bridge || nextSession !== sessionId) {
      attachSession(nextSession);
      lastFingerprint = '';
    }
    const selection = summarizeCadSelection(state);
    const fingerprint = JSON.stringify({ projectId: state.projectId || null, selection });
    if (fingerprint === lastFingerprint) return;
    lastFingerprint = fingerprint;
    bridge.send('cad:selection', {
      projectId: state.projectId || null,
      projectName: state.projectName || 'CAD document',
      canonicalUnit: state.canonical_unit || 'mm',
      selected: selection,
      selectedIds: selection.map(item => item.id).filter(Boolean)
    });
    bridge.send('cad:document-summary', {
      projectId: state.projectId || null,
      projectName: state.projectName || 'CAD document',
      objectCount: Array.isArray(state.objects) ? state.objects.length : 0,
      canonicalUnit: state.canonical_unit || 'mm'
    });
  };

  CADState.subscribe(publish);
  publish(CADState.state);
  return { get bridge() { return bridge; }, publish, close: () => { if (bridge) bridge.close(); if (unsubscribe) unsubscribe(); } };
}

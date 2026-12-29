/* Manufacturing workspace bridge for the live GeoParametric3D document model. */
import { createManufacturingSession } from '/cad/workspaces/assets/js/session-bridge.js';

export function installManufacturingWorkspaces(options = {}) {
  const getSnapshot = typeof options.getSnapshot === 'function' ? options.getSnapshot : () => ({ selected: [] });
  const sessionId = options.session
    || localStorage.getItem('cascadecad-active-uuid')
    || 'active';
  const bridge = createManufacturingSession({ session: sessionId, role: 'cad' });
  let lastFingerprint = '';

  function publish(force = false) {
    let snapshot;
    try { snapshot = getSnapshot() || {}; }
    catch (error) {
      console.warn('[Manufacturing bridge] CAD snapshot failed:', error);
      snapshot = { selected: [] };
    }
    const selected = Array.isArray(snapshot.selected) ? snapshot.selected : [];
    const payload = {
      projectId: snapshot.projectId || null,
      projectName: snapshot.projectName || 'GeoParametric3D Document',
      canonicalUnit: snapshot.canonicalUnit || 'mm',
      selected,
      selectedIds: selected.map(part => part.id).filter(Boolean),
    };
    const fingerprint = JSON.stringify(payload);
    if (!force && fingerprint === lastFingerprint) return payload;
    lastFingerprint = fingerprint;
    bridge.send('cad:selection', payload);
    bridge.send('cad:document-summary', {
      projectId: payload.projectId,
      projectName: payload.projectName,
      objectCount: Number(snapshot.objectCount) || 0,
      canonicalUnit: payload.canonicalUnit,
    });
    return payload;
  }

  bridge.subscribe(message => {
    if (message?.type === 'manufacturing:request-cad-snapshot') publish(true);
  });

  const publishAfterInput = () => queueMicrotask(() => publish());
  window.addEventListener('pointerup', publishAfterInput, { passive: true });
  window.addEventListener('keyup', publishAfterInput);
  window.addEventListener('gp3d:cad-selection-changed', publishAfterInput);
  window.GP3DManufacturingBridge = bridge;
  publish(true);

  return {
    bridge,
    publish,
    close() {
      window.removeEventListener('pointerup', publishAfterInput);
      window.removeEventListener('keyup', publishAfterInput);
      window.removeEventListener('gp3d:cad-selection-changed', publishAfterInput);
      bridge.close();
    },
  };
}

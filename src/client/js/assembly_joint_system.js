/**
 * GeoParametric3D Assembly Overlay & DAG-backed Joint System.
 * The same controller drives the Assembly ribbon controls and the Contextual
 * Action Pane joint workflow. Picks are retained until the server confirms a
 * successful joint commit, so failed operations remain recoverable.
 */

export const JOINT_TYPES = ['rigid', 'revolute', 'slider', 'cylindrical', 'planar', 'ball', 'pin_slot'];

export const JOINT_LABELS = {
  rigid: 'Rigid', revolute: 'Revolute', slider: 'Slider', cylindrical: 'Cylindrical',
  planar: 'Planar', ball: 'Ball', pin_slot: 'Pin-Slot',
};

const ALLOWED_COMMAND_PREFIXES = ['TRANSFORM_', 'VIEW_', 'SHADING_', 'SELECTION_FILTER_', 'ASSEMBLY_', 'JOINT_'];
const ALLOWED_EXACT_COMMANDS = new Set(['SNAP_TOGGLE', 'EDIT_UNDO', 'EDIT_REDO', 'INSPECT_MEASURE', 'INSPECT_ANGLE', 'INSPECT_INTERFERENCE']);
const ALLOWED_CATEGORIES = new Set(['Transform', 'View', 'Selection', 'Assembly', 'Appearance']);
const MM_PER_INCH = 25.4;

export function isCommandAllowedInAssemblyMode(command, category) {
  const cmd = String(command || '').toUpperCase();
  if (ALLOWED_EXACT_COMMANDS.has(cmd)) return true;
  if (ALLOWED_COMMAND_PREFIXES.some((prefix) => cmd.startsWith(prefix))) return true;
  return !!category && ALLOWED_CATEGORIES.has(String(category));
}

const asPoint = (value, fallback = [0, 0, 0]) => {
  if (Array.isArray(value) && value.length >= 3) return value.slice(0, 3).map((v) => Number(v) || 0);
  if (value && typeof value === 'object') return [Number(value.x) || 0, Number(value.y) || 0, Number(value.z) || 0];
  return fallback.slice();
};

export class AssemblyOverlayController {
  constructor({ toolbarEl, ribbonEl, onCommitJoint, onStateChange, onJointTypeSelected, onPickChange, onJointCommitted, documentReady = false } = {}) {
    this.toolbarEl = null;
    this.ribbonEl = ribbonEl || null;
    this.onCommitJoint = onCommitJoint || (async () => ({ status: 'error', error: 'Joint commit handler is unavailable.' }));
    this.onStateChange = onStateChange || (() => {});
    this.onJointTypeSelected = onJointTypeSelected || (() => {});
    this.onPickChange = onPickChange || (() => {});
    this.onJointCommitted = onJointCommitted || (() => {});
    this.documentReady = !!documentReady;

    this.overlayActive = false;
    this.activeJoint = 'rigid';
    this.picks = [];
    this.flip = false;
    this.offset = 0; // canonical millimetres; UI displays inches
    this.moveGhost = null;
    this.committing = false;
    this._boundButtons = new WeakSet();

    this.attachToolbar(toolbarEl || document.getElementById('gp3d-assembly-bar'));
    this.syncUI();
  }

  attachToolbar(toolbarEl) {
    if (!toolbarEl) return false;
    this.toolbarEl = toolbarEl;
    this.bindToolbar();
    this.syncUI();
    return true;
  }

  bindToolbar() {
    if (!this.toolbarEl) return;
    const bind = (selector, handler) => {
      this.toolbarEl.querySelectorAll(selector).forEach((btn) => {
        if (this._boundButtons.has(btn)) return;
        this._boundButtons.add(btn);
        btn.addEventListener('click', handler);
      });
    };

    bind('[data-role="overlay-toggle"]', () => this.setOverlayActive(!this.overlayActive));
    bind('[data-joint]', (event) => {
      const type = event.currentTarget.getAttribute('data-joint');
      this.selectJoint(type);
    });
    bind('[data-role="joint-flip"]', () => {
      this.flip = !this.flip;
      this.syncUI();
      this.emit();
    });
    bind('[data-role="joint-commit"]', async () => {
      const offsetInput = this.toolbarEl.querySelector('[data-role="joint-offset"]');
      if (offsetInput && Number.isFinite(Number(offsetInput.value))) this.offset = Number(offsetInput.value) * MM_PER_INCH;
      const result = await this.commitJoint({ source: 'toolbar' });
      if (!result.ok) this.setStatusMessage(result.error || 'Joint commit failed.');
    });
    bind('[data-role="joint-cancel"]', () => {
      this.picks = [];
      this.syncUI();
      this.emit();
      this.onPickChange(this.getState());
    });

    const offsetInput = this.toolbarEl.querySelector('[data-role="joint-offset"]');
    if (offsetInput && !this._boundButtons.has(offsetInput)) {
      this._boundButtons.add(offsetInput);
      offsetInput.addEventListener('input', (event) => {
        this.offset = (Number(event.target.value) || 0) * MM_PER_INCH;
        this.emit();
      });
    }
  }

  setDocumentReady(ready, message = '') {
    const nextReady = !!ready;
    const changed = nextReady !== this.documentReady;
    this.documentReady = nextReady;
    if (!this.documentReady) {
      this.overlayActive = false;
      this.picks = [];
      document.body.classList.remove('gp3d-assembly-mode');
      if (message) this.setStatusMessage(message);
    }
    this.applyRibbonHighlightState();
    this.syncUI();
    if (changed) this.emit();
    return this.documentReady;
  }

  selectJoint(type) {
    if (!this.documentReady) {
      this.setStatusMessage('Assembly is still connecting to the active CAD document.');
      return false;
    }
    if (!JOINT_TYPES.includes(type)) return false;
    if (!this.overlayActive) this.setOverlayActive(true);
    this.activeJoint = type;
    this.syncUI();
    this.emit();
    this.onJointTypeSelected(type, this.getState());
    return true;
  }

  setOverlayActive(active) {
    if (active && !this.documentReady) {
      this.setStatusMessage('Assembly is not ready yet. Wait for the document connection to complete.');
      return false;
    }
    this.overlayActive = !!active;
    if (!this.overlayActive) this.picks = [];
    document.body.classList.toggle('gp3d-assembly-mode', this.overlayActive);
    this.applyRibbonHighlightState();
    this.syncUI();
    this.emit();
    this.onPickChange(this.getState());
  }

  applyRibbonHighlightState() {
    const root = this.ribbonEl || document.getElementById('top-ribbon');
    if (!root) return;
    root.querySelectorAll('.tool-btn').forEach((btn) => {
      if (!this.overlayActive) {
        btn.classList.remove('is-assembly-allowed', 'is-assembly-dimmed');
        return;
      }
      const allowed = isCommandAllowedInAssemblyMode(btn.dataset.command || btn.id || '', btn.dataset.category || '');
      btn.classList.toggle('is-assembly-allowed', allowed);
      btn.classList.toggle('is-assembly-dimmed', !allowed);
    });
  }

  syncUI() {
    if (!this.toolbarEl) return;
    this.toolbarEl.classList.toggle('is-overlay-active', this.overlayActive);
    const toggleBtn = this.toolbarEl.querySelector('[data-role="overlay-toggle"]');
    if (toggleBtn) {
      toggleBtn.disabled = !this.documentReady;
      toggleBtn.title = this.documentReady ? 'Toggle Assembly Mode' : 'Waiting for the CAD document connection';
      toggleBtn.setAttribute('aria-pressed', String(this.overlayActive));
      toggleBtn.classList.toggle('is-active', this.overlayActive);
    }
    this.toolbarEl.querySelectorAll('[data-joint]').forEach((btn) => {
      btn.disabled = !this.documentReady;
      const type = btn.getAttribute('data-joint');
      const selected = this.overlayActive && type === this.activeJoint;
      btn.setAttribute('aria-pressed', String(selected));
      btn.classList.toggle('is-highlighted', this.overlayActive);
      btn.classList.toggle('is-selected', selected);
    });
    const flipBtn = this.toolbarEl.querySelector('[data-role="joint-flip"]');
    if (flipBtn) {
      flipBtn.classList.toggle('is-selected', this.flip);
      flipBtn.setAttribute('aria-pressed', String(this.flip));
    }
    const controlsEl = this.toolbarEl.querySelector('[data-role="joint-controls"]');
    if (controlsEl) controlsEl.style.display = this.overlayActive ? 'flex' : 'none';
    const commitBtn = this.toolbarEl.querySelector('[data-role="joint-commit"]');
    if (commitBtn) commitBtn.disabled = !this.documentReady || this.picks.length !== 2 || this.committing;
    const offsetInput = this.toolbarEl.querySelector('[data-role="joint-offset"]');
    if (offsetInput && document.activeElement !== offsetInput) offsetInput.value = (this.offset / MM_PER_INCH).toFixed(3);
    const statusEl = this.toolbarEl.querySelector('[data-role="joint-status"]');
    if (statusEl) {
      if (!this.overlayActive) statusEl.textContent = '';
      else if (this.committing) statusEl.textContent = 'Committing joint…';
      else if (this.picks.length === 0) statusEl.textContent = `${JOINT_LABELS[this.activeJoint]}: Pick Part A`;
      else if (this.picks.length === 1) statusEl.textContent = `${JOINT_LABELS[this.activeJoint]}: ${this.picks[0].partName || this.picks[0].partId} → Pick Part B`;
      else statusEl.textContent = `${JOINT_LABELS[this.activeJoint]}: ${this.picks[0].partName || this.picks[0].partId} ↔ ${this.picks[1].partName || this.picks[1].partId} (Ready)`;
    }
  }

  handleViewportPick(datum) {
    if (!this.documentReady || !this.overlayActive || !datum || !datum.partId) return null;
    if (this.picks.length >= 2) this.picks = [datum];
    else if (this.picks.length === 1 && this.picks[0].partId === datum.partId) this.picks[0] = datum;
    else this.picks.push(datum);
    this.syncUI();
    this.emit();
    this.onPickChange(this.getState());
    return { status: this.picks.length === 2 ? 'preview_ready' : 'waiting_second_pick', picks: [...this.picks] };
  }

  async commitJoint(options = {}) {
    if (!this.documentReady) return { ok: false, error: 'The active CAD document has not finished connecting.' };
    if (this.committing) return { ok: false, error: 'A joint commit is already in progress.' };
    if (this.picks.length !== 2) return { ok: false, error: 'Pick two different parts in the viewport before committing this joint.' };
    if (this.picks[0].partId === this.picks[1].partId) return { ok: false, error: 'A joint must connect two different parts.' };
    const payload = {
      joint_type: this.activeJoint,
      datum_a: this.picks[0],
      datum_b: this.picks[1],
      flip: options.flip !== undefined ? !!options.flip : this.flip,
      offset: Number.isFinite(Number(options.offset_mm)) ? Number(options.offset_mm) : this.offset,
    };
    this.committing = true;
    this.syncUI();
    this.emit();
    try {
      const response = await this.onCommitJoint(payload);
      if (!response || response.status === 'error' || response.error) {
        throw new Error(response?.error || 'The server did not confirm the joint commit.');
      }
      const committedPicks = [...this.picks];
      this.picks = [];
      this.committing = false;
      this.syncUI();
      this.emit();
      this.onPickChange(this.getState());
      if (options.source === 'toolbar') {
        this.onJointCommitted({ response, payload, picks: committedPicks });
      }
      return { ok: true, response, payload };
    } catch (error) {
      this.committing = false;
      this.syncUI();
      this.emit();
      return { ok: false, error: String(error?.message || error), payload };
    }
  }

  setStatusMessage(message) {
    const statusEl = this.toolbarEl?.querySelector('[data-role="joint-status"]');
    if (statusEl) statusEl.textContent = String(message || '');
  }

  getState() {
    return {
      overlayActive: this.overlayActive, activeJoint: this.activeJoint, flip: this.flip,
      offset: this.offset, picks: [...this.picks], committing: this.committing,
    };
  }

  setMoveGhost(ghost) { this.moveGhost = ghost; }
  clearMoveGhost() { this.moveGhost = null; }
  emit() { this.onStateChange(this.getState()); }
}

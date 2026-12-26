/**
 * GeoParametric3D Assembly Overlay & DAG-backed Joint System.
 * Handles:
 *  - Master Overlay Mode toggle & smart toolbar highlight/dim states
 *  - 7 Joint types: rigid, revolute, slider, cylindrical, planar, ball, pin_slot
 *  - Dual entity picking normalized into JointDatum
 *  - Ghost preview state before committing Move/Translate or Joint mates
 */

export const JOINT_TYPES = [
  'rigid',
  'revolute',
  'slider',
  'cylindrical',
  'planar',
  'ball',
  'pin_slot',
];

export const JOINT_LABELS = {
  rigid: 'Rigid',
  revolute: 'Revolute',
  slider: 'Slider',
  cylindrical: 'Cylindrical',
  planar: 'Planar',
  ball: 'Ball',
  pin_slot: 'Pin-Slot',
};

const ALLOWED_COMMAND_PREFIXES = [
  'TRANSFORM_',
  'VIEW_',
  'SHADING_',
  'SELECTION_FILTER_',
  'ASSEMBLY_',
  'JOINT_',
  'ANIMATION_',
];

const ALLOWED_EXACT_COMMANDS = new Set([
  'SNAP_TOGGLE',
  'EDIT_UNDO',
  'EDIT_REDO',
  'INSPECT_MEASURE',
  'INSPECT_ANGLE',
  'INSPECT_INTERFERENCE',
]);

const ALLOWED_CATEGORIES = new Set([
  'Transform',
  'View',
  'Selection',
  'Assembly',
  'Animation',
  'Appearance',
]);

export function isCommandAllowedInAssemblyMode(command, category) {
  const cmd = String(command || '').toUpperCase();
  if (ALLOWED_EXACT_COMMANDS.has(cmd)) return true;
  if (ALLOWED_COMMAND_PREFIXES.some((p) => cmd.startsWith(p))) return true;
  if (category && ALLOWED_CATEGORIES.has(String(category))) return true;
  return false;
}

export class AssemblyOverlayController {
  constructor({ toolbarEl, ribbonEl, onCommitJoint, onStateChange } = {}) {
    this.toolbarEl = toolbarEl || null;
    this.ribbonEl = ribbonEl || null;
    this.onCommitJoint = onCommitJoint || (() => {});
    this.onStateChange = onStateChange || (() => {});

    this.overlayActive = false;
    this.activeJoint = 'rigid';
    this.picks = []; // Array of JointDatum { partId, partName, kind, entityId, origin, normal }
    this.flip = false;
    this.offset = 0;

    // Live ghost preview for Move/Translate or pending Joint
    this.moveGhost = null; // { partId, dx, dy, dz } | null

    this.bindToolbar();
    this.syncUI();
  }

  bindToolbar() {
    if (!this.toolbarEl) return;
    const toggleBtn = this.toolbarEl.querySelector('[data-role="overlay-toggle"]');
    if (toggleBtn) {
      toggleBtn.addEventListener('click', () => {
        this.setOverlayActive(!this.overlayActive);
      });
    }

    this.toolbarEl.querySelectorAll('[data-joint]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const type = btn.getAttribute('data-joint');
        if (!type || !JOINT_TYPES.includes(type)) return;
        if (!this.overlayActive) this.setOverlayActive(true);
        this.activeJoint = type;
        this.syncUI();
        this.emit();
      });
    });

    const flipBtn = this.toolbarEl.querySelector('[data-role="joint-flip"]');
    if (flipBtn) {
      flipBtn.addEventListener('click', () => {
        this.flip = !this.flip;
        this.syncUI();
        this.emit();
      });
    }

    const offsetIn = this.toolbarEl.querySelector('[data-role="joint-offset"]');
    if (offsetIn) {
      offsetIn.addEventListener('input', (e) => {
        this.offset = parseFloat(e.target.value) || 0;
        this.emit();
      });
    }

    const commitBtn = this.toolbarEl.querySelector('[data-role="joint-commit"]');
    if (commitBtn) {
      commitBtn.addEventListener('click', () => {
        if (this.picks.length === 2) {
          const [datumA, datumB] = this.picks;
          this.picks = [];
          this.onCommitJoint({
            joint_type: this.activeJoint,
            datum_a: datumA,
            datum_b: datumB,
            flip: this.flip,
            offset: this.offset,
          });
          this.syncUI();
          this.emit();
        }
      });
    }

    const cancelBtn = this.toolbarEl.querySelector('[data-role="joint-cancel"]');
    if (cancelBtn) {
      cancelBtn.addEventListener('click', () => {
        this.picks = [];
        this.syncUI();
        this.emit();
      });
    }
  }

  setOverlayActive(active) {
    this.overlayActive = !!active;
    if (!this.overlayActive) {
      this.picks = [];
    }
    document.body.classList.toggle('gp3d-assembly-mode', this.overlayActive);
    this.applyRibbonHighlightState();
    this.syncUI();
    this.emit();
  }

  applyRibbonHighlightState() {
    const root = this.ribbonEl || document.getElementById('ribbon-container');
    if (!root) return;
    root.querySelectorAll('.tool-btn').forEach((btn) => {
      if (!this.overlayActive) {
        btn.classList.remove('is-assembly-allowed', 'is-assembly-dimmed');
        return;
      }
      const cmd = btn.dataset.command || btn.id || '';
      const cat = btn.dataset.category || '';
      const allowed = isCommandAllowedInAssemblyMode(cmd, cat);
      btn.classList.toggle('is-assembly-allowed', allowed);
      btn.classList.toggle('is-assembly-dimmed', !allowed);
    });
  }

  syncUI() {
    if (!this.toolbarEl) return;
    this.toolbarEl.classList.toggle('is-overlay-active', this.overlayActive);

    const toggleBtn = this.toolbarEl.querySelector('[data-role="overlay-toggle"]');
    if (toggleBtn) {
      toggleBtn.setAttribute('aria-pressed', String(this.overlayActive));
      toggleBtn.classList.toggle('is-active', this.overlayActive);
      toggleBtn.textContent = this.overlayActive ? 'Assembly Mode: ON' : 'Assembly Mode';
    }

    this.toolbarEl.querySelectorAll('[data-joint]').forEach((btn) => {
      const type = btn.getAttribute('data-joint');
      const isSelected = this.overlayActive && type === this.activeJoint;
      btn.setAttribute('aria-pressed', String(isSelected));
      btn.classList.toggle('is-highlighted', this.overlayActive);
      btn.classList.toggle('is-selected', isSelected);
    });

    const flipBtn = this.toolbarEl.querySelector('[data-role="joint-flip"]');
    if (flipBtn) {
      flipBtn.classList.toggle('is-selected', this.flip);
      flipBtn.setAttribute('aria-pressed', String(this.flip));
    }

    const controlsEl = this.toolbarEl.querySelector('[data-role="joint-controls"]');
    if (controlsEl) controlsEl.style.display = this.overlayActive ? 'flex' : 'none';

    const commitBtn = this.toolbarEl.querySelector('[data-role="joint-commit"]');
    if (commitBtn) commitBtn.disabled = this.picks.length !== 2;

    const statusEl = this.toolbarEl.querySelector('[data-role="joint-status"]');
    if (statusEl) {
      if (!this.overlayActive) {
        statusEl.textContent = '';
      } else if (this.picks.length === 0) {
        statusEl.textContent = `${JOINT_LABELS[this.activeJoint]}: Pick Part A`;
      } else if (this.picks.length === 1) {
        statusEl.textContent = `${JOINT_LABELS[this.activeJoint]}: ${this.picks[0].partName || this.picks[0].partId} → Pick Part B`;
      } else {
        statusEl.textContent = `${JOINT_LABELS[this.activeJoint]}: ${this.picks[0].partName || this.picks[0].partId} ↔ ${this.picks[1].partName || this.picks[1].partId} (Preview ready)`;
      }
    }
  }

  handleViewportPick(datum) {
    if (!this.overlayActive || !datum || !datum.partId) return null;
    if (this.picks.length >= 2) {
      this.picks = [datum];
    } else if (this.picks.length === 1 && this.picks[0].partId === datum.partId) {
      // Picking the same part replaces Pick A
      this.picks[0] = datum;
    } else {
      this.picks.push(datum);
    }
    this.syncUI();
    this.emit();
    return { status: this.picks.length === 2 ? 'preview_ready' : 'waiting_second_pick', picks: [...this.picks] };
  }

  setMoveGhost(ghost) {
    this.moveGhost = ghost;
  }

  clearMoveGhost() {
    this.moveGhost = null;
  }

  emit() {
    this.onStateChange({
      overlayActive: this.overlayActive,
      activeJoint: this.activeJoint,
      flip: this.flip,
      offset: this.offset,
      picks: [...this.picks],
    });
  }
}

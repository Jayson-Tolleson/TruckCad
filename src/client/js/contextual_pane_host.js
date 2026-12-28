/**
 * GeoParametric3D Contextual Pane Host
 *
 * Owns the #action-pane-container shell and arbitrates which subsystem's
 * persistent content surface is currently visible. Subsystems may render
 * inside their own leased surface, but must not replace the host container.
 */
export class ContextualPaneHost {
  constructor(container = 'action-pane-container') {
    this.container = typeof container === 'string' ? document.getElementById(container) : container;
    if (!this.container) throw new Error('ContextualPaneHost: action pane container was not found.');

    this.views = new Map();
    this.activeOwner = null;
    this._buildShell();
  }

  _buildShell() {
    this.container.replaceChildren();
    this.container.classList.add('cp-host');

    const style = document.createElement('style');
    style.textContent = `
      #action-pane-container.cp-host{display:flex;flex-direction:column;gap:7px;min-height:70px;}
      .cp-host-bar{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:5px 7px;border:1px solid var(--border-panel);border-radius:5px;background:rgba(255,255,255,.035)}
      .cp-host-heading{display:flex;flex-direction:column;gap:2px;min-width:0}
      .cp-host-kicker{font-size:9px;font-weight:800;letter-spacing:.10em;color:var(--text-muted);text-transform:uppercase}
      .cp-host-context{font-size:11px;font-weight:650;color:var(--text-main);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
      .cp-host-state{flex:0 0 auto;font-size:9px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;border:1px solid var(--border-panel);border-radius:999px;padding:3px 7px;color:var(--text-muted);background:rgba(255,255,255,.035)}
      .cp-host-state[data-level="active"]{color:#7dd3fc;border-color:rgba(56,189,248,.35);background:rgba(56,189,248,.08)}
      .cp-host-state[data-level="success"]{color:#6ee7b7;border-color:rgba(16,185,129,.35);background:rgba(16,185,129,.08)}
      .cp-host-state[data-level="warning"]{color:#fbbf24;border-color:rgba(245,158,11,.35);background:rgba(245,158,11,.08)}
      .cp-host-state[data-level="error"]{color:#fca5a5;border-color:rgba(239,68,68,.35);background:rgba(239,68,68,.08)}
      #action-pane-container.cp-host{display:flex;flex-direction:column;flex:1 1 0;min-width:0;min-height:0;max-height:100%;overflow:hidden;}
      .cp-host-bar{flex:0 0 auto;}
      .cp-host-surface{flex:1 1 auto;min-width:0;min-height:0;max-height:none;overflow-y:auto;overflow-x:hidden;overscroll-behavior:contain;scrollbar-width:thin;scrollbar-color:var(--border-panel) transparent;padding-right:3px;}
      .cp-host-view{min-width:0;min-height:0;}
      .cp-host-surface::-webkit-scrollbar{width:7px;}
      .cp-host-surface::-webkit-scrollbar-thumb{background:var(--border-panel);border-radius:8px;}
      .cp-host-surface::-webkit-scrollbar-track{background:transparent;}
      .cp-host-empty{padding:10px 5px;color:var(--text-muted);font-size:10px;line-height:1.45}
      #right-drawer.gp3d-pane-tall #action-pane-container.cp-host{flex:2 1 0;min-height:min(58vh,560px);max-height:calc(100vh - var(--panel-top) - 160px);}
      #action-pane-container.cp-host-tall{flex:2 1 0;min-height:min(58vh,560px);max-height:calc(100vh - var(--panel-top) - 160px);}
    `;
    document.head.appendChild(style);

    this.bar = document.createElement('div');
    this.bar.className = 'cp-host-bar';
    this.bar.setAttribute('aria-live', 'polite');

    this.heading = document.createElement('div');
    this.heading.className = 'cp-host-heading';
    this.kicker = document.createElement('div');
    this.kicker.className = 'cp-host-kicker';
    this.kicker.textContent = 'Tool Operations';
    this.context = document.createElement('div');
    this.context.className = 'cp-host-context';
    this.context.textContent = 'No active operation';
    this.heading.append(this.kicker, this.context);

    this.state = document.createElement('span');
    this.state.className = 'cp-host-state';
    this.state.dataset.level = 'idle';
    this.state.textContent = 'Idle';
    this.bar.append(this.heading, this.state);

    this.surface = document.createElement('div');
    this.surface.className = 'cp-host-surface';
    this.empty = document.createElement('div');
    this.empty.className = 'cp-host-empty';
    this.empty.textContent = 'Activate a toolbar command to see its operations and controls here.';
    this.surface.appendChild(this.empty);

    this.container.append(this.bar, this.surface);
  }

  acquire(owner, defaults = {}) {
    const key = String(owner || '').trim();
    if (!key) throw new Error('ContextualPaneHost.acquire requires a non-empty owner key.');

    let record = this.views.get(key);
    if (!record) {
      const element = document.createElement('div');
      element.className = 'cp-host-view';
      element.dataset.paneOwner = key;
      record = { owner: key, element, defaults: { ...defaults }, meta: { ...defaults } };
      this.views.set(key, record);
    } else {
      record.defaults = { ...record.defaults, ...defaults };
      record.meta = { ...record.meta, ...defaults };
    }

    return {
      owner: key,
      element: record.element,
      activate: (meta = {}) => this.activate(key, meta),
      deactivate: () => this.deactivate(key),
      setStatus: (message, level = 'active') => this.setStatus(key, message, level),
      isActive: () => this.activeOwner === key,
      release: () => this.release(key),
    };
  }

  activate(owner, meta = {}) {
    const key = String(owner || '');
    const record = this.views.get(key);
    if (!record) throw new Error(`ContextualPaneHost: owner "${key}" has not acquired a view.`);

    record.meta = { ...record.meta, ...meta };
    this.activeOwner = key;
    this.surface.replaceChildren(record.element);

    const title = record.meta.title || record.meta.label || record.defaults.title || record.defaults.label || key;
    const subtitle = record.meta.subtitle || record.meta.commandLabel || '';
    this.context.textContent = subtitle ? `${title} · ${subtitle}` : title;
    this.state.textContent = record.meta.stateLabel || 'Active';
    this.state.dataset.level = record.meta.level || 'active';
    this.container.dataset.activeOwner = key;
    this.container.dispatchEvent(new CustomEvent('gp3d:pane-activated', {
      bubbles: true,
      detail: { owner: key, meta: { ...record.meta } },
    }));
    return record.element;
  }

  setStatus(owner, message, level = 'active') {
    const key = String(owner || '');
    const record = this.views.get(key);
    if (!record) return false;
    record.meta.statusMessage = String(message ?? '');
    record.meta.level = level;
    if (this.activeOwner === key) {
      this.state.textContent = message ? String(message) : (level === 'active' ? 'Active' : level);
      this.state.dataset.level = level;
      this.state.title = String(message ?? '');
    }
    return true;
  }

  deactivate(owner) {
    const key = String(owner || '');
    if (this.activeOwner !== key) return false;
    this.activeOwner = null;
    this.container.removeAttribute('data-active-owner');
    this.surface.replaceChildren(this.empty);
    this.context.textContent = 'No active operation';
    this.state.textContent = 'Idle';
    this.state.dataset.level = 'idle';
    this.state.removeAttribute('title');
    this.container.dispatchEvent(new CustomEvent('gp3d:pane-deactivated', {
      bubbles: true,
      detail: { owner: key },
    }));
    return true;
  }

  release(owner) {
    const key = String(owner || '');
    const record = this.views.get(key);
    if (!record) return false;
    this.deactivate(key);
    record.element.replaceChildren();
    this.views.delete(key);
    return true;
  }

  getSnapshot() {
    return {
      activeOwner: this.activeOwner,
      owners: Array.from(this.views.keys()),
      visibleOwner: this.surface.firstElementChild?.dataset?.paneOwner || null,
    };
  }
}

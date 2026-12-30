/**
 * GeoParametric3D Ribbon Toolbar UI & Unified Command Controller (v1.14).
 * Routes all 100 canonical toolbar buttons uniformly by `tool.behavior`:
 *   - 'action_pane' : Opens/pins the Contextual Action Pane with typed parameter form
 *   - 'toggle'      : Toggles active mode state & posts lightweight status to Action Pane
 *   - 'instant'     : Executes immediately with flash feedback & Action Pane readout
 *   - 'modal'       : Opens dedicated modal/panel while syncing Action Pane status
 *   - 'playback'    : Controls live Animation Timeline with synced playback state
 */

const CLIENT_LOCAL_COMMANDS = new Set([
  'FILE_OPEN', 'FILE_IMPORT', 'FILE_SAVE', 'FILE_EXPORT',
  'SHADING_FLAT_LINES', 'SHADING_SMOOTH', 'SHADING_WIREFRAME',
  'SELECTION_FILTER_PART', 'SELECTION_FILTER_FACE', 'SELECTION_FILTER_EDGE', 'SELECTION_FILTER_VERTEX',
  'SNAP_TOGGLE',
  'VIEW_FIT', 'VIEW_ZOOM_IN', 'VIEW_ZOOM_OUT', 'VIEW_ISOMETRIC', 'VIEW_TOP', 'VIEW_FRONT', 'VIEW_RIGHT',
  'SKETCH_NEW', 'SKETCH_LINE', 'SKETCH_RECTANGLE', 'SKETCH_SQUARE', 'SKETCH_CIRCLE', 'SKETCH_ARC',
  'SKETCH_POLYLINE', 'SKETCH_POLYGON_DRAFT', 'SKETCH_ELLIPSE', 'SKETCH_TRIM', 'SKETCH_OFFSET',
  'SYSTEM_PREFERENCES', 'SYSTEM_HELP', 'COLLAB_SHARE', 'SCRIPT_RUNNER',
  'MESH_SPLIT', 'CNC_GCODE_EXPORT',
  'ASSEMBLY_OVERLAY_TOGGLE',
  'ANIMATION_PLAY', 'ANIMATION_PAUSE', 'ANIMATION_STOP', 'ANIMATION_REWIND', 'ANIMATION_EXPORT_VIDEO',
  'INSPECT_VOLUME', 'INSPECT_MASS',
]);

export class ToolbarUI {
  constructor(options = {}) {
    this.container = options.container || document.getElementById('top-ribbon');
    this.onActionExecuted = options.onActionExecuted || (() => {});
    this.onOpenActionPane = options.onOpenActionPane || (() => {});

    this.basePath = window.location.pathname.endsWith('/')
      ? window.location.pathname.slice(0, -1)
      : window.location.pathname.replace(/\/index\.html$/, '');

    this.apiEndpoint = options.apiEndpoint || `${this.basePath}/api/toolbar`;
    this.executeEndpoint = options.executeEndpoint || `${this.basePath}/api/toolbar/execute`;
    this.layoutEndpoint = options.layoutEndpoint || `${this.basePath}/api/window/layout`;

    this.manifest = null;
    this.activeTheme = 'night_standard';
    this.activeActionBtn = null;

    if (this.container && typeof ResizeObserver !== 'undefined') {
      this.resizeObserver = new ResizeObserver(() => this.updateRibbonHeightCSS());
      this.resizeObserver.observe(this.container);
    }
  }

  sanitizeIcon(iconName) {
    if (!iconName || iconName === 'tool') return 'wrench';
    const iconMap = {
      'file-binary': 'file-code',
      'binary': 'file-digit',
    };
    return iconMap[iconName] || iconName;
  }

  resolveBehavior(tool) {
    if (tool.behavior) return tool.behavior;
    const cmd = tool.command || tool.id || '';
    if (['FILE_OPEN', 'FILE_IMPORT', 'FILE_SAVE', 'SYSTEM_PREFERENCES', 'SYSTEM_HELP', 'COLLAB_SHARE', 'SCRIPT_RUNNER'].includes(cmd)) return 'modal';
    if (cmd.startsWith('ANIMATION_')) return 'playback';
    if (cmd.startsWith('SHADING_') || cmd.startsWith('SELECTION_FILTER_') || cmd === 'SNAP_TOGGLE' || cmd === 'ASSEMBLY_OVERLAY_TOGGLE') return 'toggle';
    if (cmd === 'FILE_NEW' || cmd === 'EDIT_UNDO' || cmd === 'EDIT_REDO' || (cmd.startsWith('VIEW_') && cmd !== 'VIEW_APPEARANCE') || cmd === 'SKETCH_NEW' || cmd === 'SKETCH_TRIM') return 'instant';
    return 'action_pane';
  }

  highlightButton(btn, behavior) {
    if (!btn) return;
    if (behavior === 'action_pane') {
      if (this.activeActionBtn && this.activeActionBtn !== btn) {
        this.activeActionBtn.classList.remove('active-tool');
      }
      this.activeActionBtn = btn;
      btn.classList.add('active-tool');
    } else if (behavior === 'instant' || behavior === 'playback') {
      btn.classList.add('tool-flash');
      setTimeout(() => btn.classList.remove('tool-flash'), 260);
    }
  }

  clearActiveTool() {
    if (this.activeActionBtn) {
      this.activeActionBtn.classList.remove('active-tool');
      this.activeActionBtn = null;
    }
  }

  async init() {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 15000);
    try {
      let res;
      try { res = await fetch(this.apiEndpoint, { signal: controller.signal, cache: 'no-store' }); }
      catch (error) {
        if (error?.name === 'AbortError') throw new Error('Toolbar manifest request timed out after 15 seconds.');
        throw error;
      }
      if (!res.ok) throw new Error(`HTTP ${res.status}`);

      const contentType = res.headers.get('content-type');
      if (!contentType || !contentType.includes('application/json')) {
        const text = await res.text();
        throw new Error(`Expected JSON but received ${contentType}. Preview: ${text.substring(0, 40)}`);
      }

      this.manifest = await res.json();
      if (!this.manifest || !Array.isArray(this.manifest.tools) || !this.manifest.rows) {
        throw new Error('Toolbar manifest is missing its tools or ribbon rows.');
      }
      this.render();
      return true;
    } catch (err) {
      console.warn('[ToolbarUI] Failed to load toolbar manifest, rendering fallback ribbon:', err);
      this.renderFallback();
      this.lastInitError = String(err?.message || err);
      return false;
    } finally {
      clearTimeout(timeout);
      this.updateRibbonHeightCSS();
    }
  }

  render() {
    if (!this.container || !this.manifest) return;
    this.container.innerHTML = '';

    const rows = this.manifest.rows || {};
    const rowKeys = [1, 2, 3];

    const catIcons = {
      'Fasteners': '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#f59e0b" stroke-width="2" style="vertical-align:-2px;margin-right:3px"><polygon points="12 2 20 7 20 17 12 22 4 17 4 7"/><circle cx="12" cy="12" r="4"/></svg>',
      'Electrical': '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" style="vertical-align:-2px;margin-right:3px"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>',
      'Wiring & Electrical': '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" style="vertical-align:-2px;margin-right:3px"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>',
      'PCB': '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#34d399" stroke-width="2" style="vertical-align:-2px;margin-right:3px"><rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M1 9h3M1 15h3M20 9h3M20 15h3"/></svg>',
      'Gears': '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#cbd5e1" stroke-width="2" style="vertical-align:-2px;margin-right:3px"><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M2 12h3M19 12h3M4.9 19.1L7 17M17 7l2.1-2.1"/></svg>',
      'Animation': '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#c084fc" stroke-width="2" style="vertical-align:-2px;margin-right:3px"><polygon points="5 3 19 12 5 21 5 3"/></svg>',
      'Assembly': '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#7dd3fc" stroke-width="2" style="vertical-align:-2px;margin-right:3px"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>',
    };

    rowKeys.forEach((rowNum) => {
      const rowDiv = document.createElement('div');
      rowDiv.className = `ribbon-row ribbon-row-${rowNum}`;
      const tools = rows[rowNum] || [];

      const groupsByCat = new Map();
      tools.forEach((tool) => {
        const cat = tool.category || 'General';
        const behavior = this.resolveBehavior(tool);
        tool.behavior = behavior;

        if (!groupsByCat.has(cat)) {
          const gDiv = document.createElement('div');
          gDiv.className = 'tool-group';
          const label = document.createElement('span');
          label.className = 'group-label';
          label.innerHTML = `${catIcons[cat] || ''}${cat}`;
          gDiv.appendChild(label);
          rowDiv.appendChild(gDiv);
          groupsByCat.set(cat, gDiv);
        }
        const groupDiv = groupsByCat.get(cat);

        const btn = document.createElement('button');
        btn.className = 'tool-btn';
        btn.id = tool.id || `btn-${Math.random().toString(36).substring(2, 7)}`;
        btn.dataset.command = tool.command || tool.id || '';
        btn.dataset.category = cat;
        btn.dataset.behavior = behavior;
        btn.title = `${tool.tooltip || tool.label || ''} ${tool.hotkey ? '(' + tool.hotkey + ')' : ''} [${behavior}]`.trim();

        const icon = this.sanitizeIcon(tool.icon);
        btn.innerHTML = `
          <i data-lucide="${icon}" class="tool-icon"></i>
          <span class="tool-text">${tool.label || tool.name || 'Tool'}</span>
        `;

        btn.addEventListener('click', () => {
          const manufacturingWorkspace = {
            CNC_SIMULATOR: 'cnc',
            CNC_LINUXCNC: 'linuxcnc',
          }[tool.command];
          if (manufacturingWorkspace) {
            this.highlightButton(btn, 'instant');
            const session = window.GP3DManufacturingBridge?.session
              || localStorage.getItem('cascadecad-active-uuid')
              || 'active';
            const workspaceUrl = new URL(`/cad/workspaces/${manufacturingWorkspace}`, window.location.origin);
            workspaceUrl.searchParams.set('session', String(session));
            window.open(workspaceUrl.toString(), '_blank', 'noopener,noreferrer');
            return;
          }
          this.highlightButton(btn, behavior);
          if (behavior === 'action_pane') {
            this.onOpenActionPane(tool);
            this.onActionExecuted(tool, null);
          } else {
            this.executeAction(tool);
          }
        });

        if (groupDiv) groupDiv.appendChild(btn);
      });

      this.container.appendChild(rowDiv);
    });

    // Electrical is one toolbar even when a future manifest spreads PCB or
    // wiring commands across different ribbon rows. Reparent buttons into the
    // first Electrical group instead of rendering duplicate category groups.
    const electricalCategories = new Set(['electrical', 'wiring & electrical', 'pcb']);
    const electricalGroups = Array.from(this.container.querySelectorAll('.tool-group')).filter((group) => {
      const label = group.querySelector('.group-label');
      return electricalCategories.has(String(label?.textContent || '').trim().toLowerCase());
    });
    if (electricalGroups.length) {
      const primary = electricalGroups[0];
      const primaryLabel = primary.querySelector('.group-label');
      if (primaryLabel) primaryLabel.innerHTML = `${catIcons.Electrical || ''}Electrical`;
      for (const extra of electricalGroups.slice(1)) {
        for (const button of Array.from(extra.children).filter((child) => child.classList?.contains('tool-btn'))) {
          button.dataset.category = 'Electrical';
          primary.appendChild(button);
        }
        const row = extra.closest('.ribbon-row');
        extra.remove();
        if (row && !row.querySelector('.tool-group')) row.remove();
      }
      for (const button of Array.from(primary.children).filter((child) => child.classList?.contains('tool-btn'))) {
        button.dataset.category = 'Electrical';
      }
    }

    if (window.lucide && typeof window.lucide.createIcons === 'function') {
      window.lucide.createIcons();
    }
  }

  renderFallback() {
    if (!this.container) return;
    this.container.innerHTML = `
      <div class="ribbon-row ribbon-row-1">
        <div class="tool-group">
          <span class="group-label">Session</span>
          <button class="tool-btn" id="btn-new"><i data-lucide="file-plus" class="tool-icon"></i><span class="tool-text">New</span></button>
          <button class="tool-btn" id="btn-open"><i data-lucide="folder-open" class="tool-icon"></i><span class="tool-text">Open</span></button>
          <button class="tool-btn" id="btn-save"><i data-lucide="save" class="tool-icon"></i><span class="tool-text">Save</span></button>
          <button class="tool-btn" id="btn-import"><i data-lucide="upload" class="tool-icon"></i><span class="tool-text">Import</span></button>
          <button class="tool-btn" id="btn-session-export"><i data-lucide="download" class="tool-icon"></i><span class="tool-text">Export</span></button>
          <button class="tool-btn" id="btn-undo"><i data-lucide="rotate-ccw" class="tool-icon"></i><span class="tool-text">Undo</span></button>
          <button class="tool-btn" id="btn-redo"><i data-lucide="rotate-cw" class="tool-icon"></i><span class="tool-text">Redo</span></button>
        </div>
        <div class="tool-group">
          <span class="group-label">Primitives</span>
          <button class="tool-btn" id="btn-solid-box"><i data-lucide="box" class="tool-icon"></i><span class="tool-text">Box</span></button>
          <button class="tool-btn" id="btn-solid-cylinder"><i data-lucide="circle" class="tool-icon"></i><span class="tool-text">Cylinder</span></button>
        </div>
      </div>
      <div class="ribbon-row ribbon-row-2">
        <div class="tool-group">
          <span class="group-label">View</span>
          <button class="tool-btn" id="btn-view-fit"><i data-lucide="maximize-2" class="tool-icon"></i><span class="tool-text">Zoom Fit</span></button>
          <button class="tool-btn" id="btn-view-zoomin"><i data-lucide="zoom-in" class="tool-icon"></i><span class="tool-text">Zoom In</span></button>
          <button class="tool-btn" id="btn-view-zoomout"><i data-lucide="zoom-out" class="tool-icon"></i><span class="tool-text">Zoom Out</span></button>
          <button class="tool-btn active" id="btn-view-flatlines"><i data-lucide="box" class="tool-icon"></i><span class="tool-text">Flat Lines</span></button>
          <button class="tool-btn" id="btn-view-shaded"><i data-lucide="sun" class="tool-icon"></i><span class="tool-text">Shaded</span></button>
          <button class="tool-btn" id="btn-view-wireframe"><i data-lucide="grid" class="tool-icon"></i><span class="tool-text">Wireframe</span></button>
        </div>
        <div class="tool-group">
          <span class="group-label">Selection</span>
          <button class="tool-btn active" id="btn-sel-part"><i data-lucide="box" class="tool-icon"></i><span class="tool-text">Part</span></button>
          <button class="tool-btn" id="btn-sel-face"><i data-lucide="layout" class="tool-icon"></i><span class="tool-text">Face</span></button>
          <button class="tool-btn" id="btn-sel-edge"><i data-lucide="slash" class="tool-icon"></i><span class="tool-text">Edge</span></button>
          <button class="tool-btn" id="btn-sel-vertex"><i data-lucide="disc" class="tool-icon"></i><span class="tool-text">Vertex</span></button>
        </div>
      </div>
    `;

    const fallbackTools = [
      ['btn-new', 'FILE_NEW', 'New', 'instant'], ['btn-open', 'FILE_OPEN', 'Open', 'modal'],
      ['btn-save', 'FILE_SAVE', 'Save', 'modal'], ['btn-import', 'FILE_IMPORT', 'Import', 'modal'],
      ['btn-session-export', 'FILE_EXPORT', 'Export', 'action_pane'],
      ['btn-undo', 'EDIT_UNDO', 'Undo', 'instant'], ['btn-redo', 'EDIT_REDO', 'Redo', 'instant'],
      ['btn-view-fit', 'VIEW_FIT', 'Zoom Fit', 'instant'],
      ['btn-view-zoomin', 'VIEW_ZOOM_IN', 'Zoom In', 'instant'],
      ['btn-view-zoomout', 'VIEW_ZOOM_OUT', 'Zoom Out', 'instant'],
      ['btn-view-flatlines', 'SHADING_FLAT_LINES', 'Flat Lines', 'toggle'],
      ['btn-view-shaded', 'SHADING_SMOOTH', 'Shaded', 'toggle'],
      ['btn-view-wireframe', 'SHADING_WIREFRAME', 'Wireframe', 'toggle'],
      ['btn-sel-part', 'SELECTION_FILTER_PART', 'Part', 'toggle'],
      ['btn-sel-face', 'SELECTION_FILTER_FACE', 'Face', 'toggle'],
      ['btn-sel-edge', 'SELECTION_FILTER_EDGE', 'Edge', 'toggle'],
      ['btn-sel-vertex', 'SELECTION_FILTER_VERTEX', 'Vertex', 'toggle'],
    ];
    fallbackTools.forEach(([id, command, label, behavior]) => {
      const button = this.container.querySelector(`#${id}`);
      if (button) button.addEventListener('click', () => this.executeAction({ id, command, label, category: 'Session', behavior, schema: [] }));
    });
    if (window.lucide && typeof window.lucide.createIcons === 'function') {
      window.lucide.createIcons();
    }
  }

  async executeAction(tool, overrideParams = {}) {
    const cmd = tool.command || tool.id;
    const isLocal = CLIENT_LOCAL_COMMANDS.has(cmd) || cmd.startsWith('EXPORT_') || cmd.startsWith('SHADING_') || cmd.startsWith('SELECTION_FILTER_') || cmd.startsWith('ANIMATION_');
    if (isLocal) {
      await this.onActionExecuted(tool, overrideParams);
      return overrideParams;
    }

    try {
      const res = await fetch(this.executeEndpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          button_id: tool.id,
          command: cmd,
          params: overrideParams,
        }),
      });

      let data = {};
      if (res.ok) {
        const contentType = res.headers.get('content-type');
        if (contentType && contentType.includes('application/json')) {
          data = await res.json();
        }
      } else {
        try {
          data = await res.json();
        } catch (_) {
          data = { status: 'error', error: `HTTP ${res.status}` };
        }
      }
      await this.onActionExecuted(tool, data);
      return data;
    } catch (err) {
      console.warn(`[ToolbarUI] Execution error for action ${tool.id}:`, err);
      const errorData = { status: 'error', error: String(err.message || err), action: tool.id };
      await this.onActionExecuted(tool, errorData);
      return errorData;
    }
  }

  updateRibbonHeightCSS() {
    if (!this.container) return;
    const h = this.container.offsetHeight || 140;
    document.documentElement.style.setProperty('--ribbon-height', `${h}px`);
  }

  setTheme(themeName) {
    this.activeTheme = themeName;
    document.body.setAttribute('data-theme', themeName);
    fetch(this.layoutEndpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ theme: themeName }),
    }).catch(() => {});
  }
}

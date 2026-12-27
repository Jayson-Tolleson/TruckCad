/**
 * GeoParametric3D Ribbon Toolbar UI & Command Controller.
 * Builds and renders the 3-row 80-tool ribbon deck (Row 1: 29 tools, Row 2: 23 tools, Row 3: 28 tools),
 * coordinates theme matrix switching, triggers dynamic Action Pane dialogue forms for all tools,
 * and dispatches REST commands.
 */

export class ToolbarUI {
  constructor(options = {}) {
    this.container = options.container || document.getElementById('top-ribbon');
    this.onActionExecuted = options.onActionExecuted || (() => {});
    
    this.basePath = window.location.pathname.endsWith('/') 
      ? window.location.pathname.slice(0, -1) 
      : window.location.pathname.replace(/\/index\.html$/, '');

    this.apiEndpoint = options.apiEndpoint || `${this.basePath}/api/toolbar`;
    this.executeEndpoint = options.executeEndpoint || `${this.basePath}/api/toolbar/execute`;
    this.layoutEndpoint = options.layoutEndpoint || `${this.basePath}/api/window/layout`;

    this.manifest = null;
    this.activeTheme = 'night_standard';
    this.assemblyBar = document.getElementById('gp3d-assembly-bar');
    
    if (this.container && typeof ResizeObserver !== 'undefined') {
      this.resizeObserver = new ResizeObserver(() => this.updateRibbonHeightCSS());
      this.resizeObserver.observe(this.container);
    }
  }

  sanitizeIcon(iconName) {
    if (!iconName || iconName === 'tool') return 'wrench';
    const iconMap = {
      'file-binary': 'file-code',
      'binary': 'file-digit'
    };
    return iconMap[iconName] || iconName;
  }

  async init() {
    try {
      const res = await fetch(this.apiEndpoint);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);

      const contentType = res.headers.get('content-type');
      if (!contentType || !contentType.includes('application/json')) {
        const text = await res.text();
        throw new Error(`Expected JSON but received ${contentType}. Preview: ${text.substring(0, 40)}`);
      }

      this.manifest = await res.json();
      this.render();
    } catch (err) {
      console.warn('[ToolbarUI] Failed to load toolbar manifest, rendering fallback ribbon:', err);
      this.renderFallback();
    } finally {
      this.updateRibbonHeightCSS();
    }
  }

  render() {
    if (!this.container || !this.manifest) return;
    this.assemblyBar = this.assemblyBar || document.getElementById('gp3d-assembly-bar');
    if (this.assemblyBar?.parentElement === this.container || this.container.contains(this.assemblyBar)) this.assemblyBar.remove();
    this.container.innerHTML = '';

    const rows = this.manifest.rows || {};
    const rowKeys = [1, 2, 3];

    rowKeys.forEach((rowNum) => {
      const rowDiv = document.createElement('div');
      rowDiv.className = `ribbon-row ribbon-row-${rowNum}`;
      const tools = rows[rowNum] || [];

      const groupsByCat = new Map();
      tools.forEach((tool) => {
        const cat = tool.category || 'General';
        if (!groupsByCat.has(cat)) {
          const gDiv = document.createElement('div');
          gDiv.className = 'tool-group';
          const label = document.createElement('span');
          label.className = 'group-label';
          label.textContent = cat;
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
        btn.title = `${tool.tooltip || tool.label || ''} ${tool.hotkey ? '(' + tool.hotkey + ')' : ''}`;
        
        const icon = this.sanitizeIcon(tool.icon);
        btn.innerHTML = `
          <i data-lucide="${icon}" class="tool-icon"></i>
          <span class="tool-text">${tool.label || tool.name || 'Tool'}</span>
        `;

        btn.addEventListener('click', () => {
          const cmd = tool.command || tool.id;
          const isInteractiveTool = tool.category === 'Primitives' || tool.category === 'Features' || (tool.schema && tool.schema.length > 0);
          const skipForm = (cmd.startsWith('FILE_') && cmd !== 'FILE_EXPORT') || (cmd.startsWith('VIEW_') && cmd !== 'VIEW_APPEARANCE') || cmd.startsWith('SELECTION_FILTER_') || cmd.startsWith('SKETCH_') || cmd === 'SYSTEM_HELP' || cmd === 'SCRIPT_RUNNER';
          if (isInteractiveTool && !skipForm) {
            this.onActionExecuted(tool, null);
          } else {
            this.executeAction(tool);
          }
        });
        if (groupDiv) groupDiv.appendChild(btn);
      });

      this.container.appendChild(rowDiv);
    });

    this._mountAssemblyBar();
    if (window.lucide && typeof window.lucide.createIcons === 'function') {
      window.lucide.createIcons();
    }
  }

  _mountAssemblyBar() {
    const bar = this.assemblyBar || document.getElementById('gp3d-assembly-bar');
    const row = this.container?.querySelector('.ribbon-row-1');
    if (!bar || !row) return;
    row.appendChild(bar);
    bar.style.display = 'flex';
  }

  renderFallback() {
    if (!this.container) return;
    this.assemblyBar = this.assemblyBar || document.getElementById('gp3d-assembly-bar');
    if (this.assemblyBar?.parentElement === this.container || this.container.contains(this.assemblyBar)) this.assemblyBar.remove();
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
    this._mountAssemblyBar();

    const fallbackTools = [
      ['btn-new', 'FILE_NEW', 'New'], ['btn-open', 'FILE_OPEN', 'Open'],
      ['btn-save', 'FILE_SAVE', 'Save'], ['btn-import', 'FILE_IMPORT', 'Import'],
      ['btn-session-export', 'FILE_EXPORT', 'Export'],
      ['btn-undo', 'EDIT_UNDO', 'Undo'], ['btn-redo', 'EDIT_REDO', 'Redo'],
      ['btn-view-fit', 'VIEW_FIT', 'Zoom Fit'],
      ['btn-view-zoomin', 'VIEW_ZOOM_IN', 'Zoom In'],
      ['btn-view-zoomout', 'VIEW_ZOOM_OUT', 'Zoom Out'],
      ['btn-view-flatlines', 'SHADING_FLAT_LINES', 'Flat Lines'],
      ['btn-view-shaded', 'SHADING_SMOOTH', 'Shaded'],
      ['btn-view-wireframe', 'SHADING_WIREFRAME', 'Wireframe'],
      ['btn-sel-part', 'SELECTION_FILTER_PART', 'Part'],
      ['btn-sel-face', 'SELECTION_FILTER_FACE', 'Face'],
      ['btn-sel-edge', 'SELECTION_FILTER_EDGE', 'Edge'],
      ['btn-sel-vertex', 'SELECTION_FILTER_VERTEX', 'Vertex']
    ];
    fallbackTools.forEach(([id, command, label]) => {
      const button = this.container.querySelector(`#${id}`);
      if (button) button.addEventListener('click', () => this.executeAction({ id, command, label, category: 'Session', schema: [] }));
    });
    if (window.lucide && typeof window.lucide.createIcons === 'function') {
      window.lucide.createIcons();
    }
  }

  async executeAction(tool, overrideParams = {}) {
    // Client-owned commands are handled locally. FILE_NEW intentionally goes
    // through the server because it resets the authoritative CAD document.
    const cmd = tool.command || tool.id;
    if (cmd === 'FILE_OPEN' || cmd === 'FILE_IMPORT' || cmd === 'FILE_SAVE' ||
        cmd.startsWith('EXPORT_') || cmd === 'FILE_EXPORT' ||
        cmd.startsWith('SHADING_') ||
        cmd.startsWith('SELECTION_FILTER_') || cmd === 'SNAP_TOGGLE' ||
        cmd.startsWith('VIEW_') || cmd.startsWith('SKETCH_') || cmd === 'SYSTEM_PREFERENCES' || cmd === 'SYSTEM_HELP' || cmd === 'COLLAB_SHARE' || cmd === 'SCRIPT_RUNNER' || cmd === 'MESH_SPLIT') {
      this.onActionExecuted(tool, overrideParams);
      return;
    }

    try {
      const res = await fetch(this.executeEndpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          button_id: tool.id,
          command: tool.command || tool.id,
          params: overrideParams
        })
      });

      let data = {};
      if (res.ok) {
        const contentType = res.headers.get('content-type');
        if (contentType && contentType.includes('application/json')) {
          data = await res.json();
        }
      }
      this.onActionExecuted(tool, data);
    } catch (err) {
      console.warn(`[ToolbarUI] Execution error for action ${tool.id}:`, err);
      this.onActionExecuted(tool, { status: 'fallback', action: tool.id });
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
      body: JSON.stringify({ theme: themeName })
    }).catch(() => {});
  }
}

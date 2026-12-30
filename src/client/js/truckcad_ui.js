/**
 * TruckCAD workspace shell for GeoParametric3D.
 * Project files and authoritative part metadata remain server-side; the existing
 * GeoParametric3D viewport remains the visualization surface.
 */
const VIEWABLE_EXTS = ['.step','.stp','.stl','.obj','.ply','.off','.dae','.glb','.gltf','.iges','.igs'];
const MESH_TO_STEP_EXTS = ['.stl','.obj','.ply','.off','.dae','.glb','.gltf'];
const CAD_TO_STL_EXTS = ['.step','.stp','.igs','.iges'];

export class TruckCADUI {
  constructor(options = {}) {
    this.basePath = options.basePath || '';
    this.endpoint = `${this.basePath}/api/truckcad`;
    this.project = null;
    this.catalog = null;
    this.cadWorker = null;
    this.activeCategory = 'Full_Assembly';
    this.root = null;
    this.pollHandle = null;
    this.timerHandle = null;
    this.activeJobStartedAt = null;
    this.logEntries = [];
    this.logOpen = false;
  }

  async request(path, options = {}) {
    const url = `${this.endpoint}${path}`;
    const response = await fetch(url, {
      ...options,
      headers: { Accept: 'application/json', ...(options.headers || {}) }
    });
    const raw = await response.text();
    let payload = null;
    if (raw) {
      try { payload = JSON.parse(raw); }
      catch (_) { payload = null; }
    }
    if (!response.ok) {
      const detail = payload && (payload.error || payload.message);
      const fallback = raw && !payload ? raw.replace(/\s+/g, ' ').slice(0, 360) : '';
      throw new Error(detail || fallback || `HTTP ${response.status} from ${url}`);
    }
    if (!payload || typeof payload !== 'object') {
      throw new Error(`TruckCAD expected JSON from ${url}, but received an empty or non-JSON response.`);
    }
    return payload;
  }

  mount() {
    if (this.root) return;
    const style = document.createElement('style');
    style.textContent = `
      #truckcad-backdrop{position:fixed;inset:0;z-index:220;background:rgba(0,0,0,.72);backdrop-filter:blur(7px);display:none;padding:clamp(8px,2vw,28px);color:var(--text-main)}
      #truckcad-backdrop.active{display:flex}
      #truckcad-window{width:100%;height:100%;min-height:360px;background:var(--bg-panel);border:1px solid var(--border-panel);border-radius:12px;box-shadow:0 24px 90px #0009;display:flex;flex-direction:column;overflow:hidden}
      .tc-head{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 16px;border-bottom:1px solid var(--border-panel);background:rgba(0,0,0,.16)}
      .tc-brand{display:flex;align-items:center;gap:10px;min-width:0}.tc-brand i{color:var(--accent-color)}.tc-brand strong{font-size:15px}.tc-subtitle{font-size:10px;color:var(--text-muted);margin-top:2px}
      .tc-head-actions,.tc-actions{display:flex;align-items:center;gap:7px;flex-wrap:wrap}
      .tc-btn{border:1px solid var(--border-panel);background:var(--bg-button);color:var(--text-main);border-radius:6px;padding:7px 10px;font-size:11px;cursor:pointer}.tc-btn:hover{background:var(--bg-button-hover)}.tc-btn.primary{background:var(--accent-color);border-color:var(--accent-color);color:white}.tc-btn.danger{border-color:#ef444466;color:#fca5a5}.tc-btn.danger:hover{background:#ef444428;color:#fecaca}.tc-btn:disabled{opacity:.4;cursor:not-allowed}
      .tc-close{font-size:22px;line-height:1;padding:3px 8px}.tc-body{display:grid;grid-template-columns:minmax(175px,235px) minmax(0,1fr);min-height:0;flex:1}
      .tc-side{border-right:1px solid var(--border-panel);padding:12px;overflow:auto;background:rgba(0,0,0,.10)}
      .tc-side-title,.tc-section-title{font-size:10px;text-transform:uppercase;letter-spacing:.08em;color:var(--text-muted);font-weight:700;margin:4px 0 10px}
      .tc-category{width:100%;display:flex;justify-content:space-between;gap:8px;text-align:left;border:1px solid transparent;background:transparent;color:var(--text-main);padding:9px 8px;border-radius:6px;cursor:pointer;font-size:11px;margin:2px 0}.tc-category:hover{background:var(--bg-button)}.tc-category.active{background:rgba(88,166,255,.15);border-color:var(--accent-color)}.tc-category.top-assembly{border-bottom:1px solid var(--border-panel);margin-bottom:8px;padding-bottom:10px;font-weight:600}.tc-count{color:var(--text-muted);font-variant-numeric:tabular-nums}
      .tc-main{min-width:0;display:flex;flex-direction:column;overflow:hidden}.tc-toolbar{padding:12px 16px;border-bottom:1px solid var(--border-panel);display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}.tc-project-name{font-size:15px;font-weight:700}.tc-meta{font-size:10px;color:var(--text-muted);margin-top:3px}.tc-content{padding:14px 16px;overflow:auto;flex:1}
      .tc-cat-actions{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:9px 12px;margin-bottom:12px;border:1px solid var(--border-panel);border-radius:8px;background:rgba(88,166,255,.06)}
      .tc-cat-actions-title{font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:var(--text-muted)}
      .tc-cat-actions-btns{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
      .tc-empty{border:1px dashed var(--border-panel);border-radius:10px;padding:30px 18px;text-align:center;color:var(--text-muted);font-size:12px;max-width:620px;margin:24px auto}.tc-empty strong{display:block;color:var(--text-main);font-size:15px;margin-bottom:8px}
      .tc-card{border:1px solid var(--border-panel);border-radius:9px;padding:12px;margin-bottom:10px;background:rgba(0,0,0,.10)}.tc-card h3{font-size:12px;margin-bottom:6px}.tc-card p{font-size:10px;color:var(--text-muted);line-height:1.5}
      .tc-warn-banner{border:1px solid #f59e0b66;background:#f59e0b18;color:#fde68a;border-radius:8px;padding:10px 12px;margin-bottom:12px;font-size:11px;line-height:1.5}
      .tc-warn-banner code{display:block;margin-top:6px;padding:6px 8px;background:#080c12;border-radius:5px;color:#b7d5ec;font:10px/1.4 monospace;overflow:auto}
      .tc-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-bottom:14px}.tc-metric{background:rgba(0,0,0,.12);border:1px solid var(--border-panel);border-radius:7px;padding:9px}.tc-metric b{font-size:17px;display:block;font-variant-numeric:tabular-nums}.tc-metric span{font-size:9px;color:var(--text-muted)}
      .tc-row{display:grid;grid-template-columns:minmax(130px,1.2fr) minmax(90px,.75fr) minmax(74px,.55fr) auto;align-items:center;gap:10px;padding:10px 8px;border-bottom:1px solid var(--border-panel);font-size:10px}.tc-row.head{color:var(--text-muted);font-weight:700;text-transform:uppercase;font-size:9px}.tc-part-name{min-width:0}.tc-part-name b{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11px}.tc-part-name small{color:var(--text-muted)}.tc-part-actions{display:flex;gap:5px;justify-content:flex-end;flex-wrap:wrap}.tc-mini{padding:5px 7px;font-size:9px}.tc-state{display:inline-block;border:1px solid var(--border-panel);border-radius:99px;padding:3px 6px;font-size:9px;color:var(--text-muted)}.tc-state.good{color:#10b981;border-color:#10b98166}.tc-state.warn{color:#f59e0b;border-color:#f59e0b66}
      .tc-input{background:var(--bg-button);border:1px solid var(--border-panel);color:var(--text-main);border-radius:6px;padding:8px;font-size:11px;min-width:0}.tc-select{max-width:180px}.tc-log{white-space:pre-wrap;overflow:auto;max-height:220px;background:#080c12;color:#b7d5ec;border-radius:7px;padding:10px;font:10px/1.5 monospace}
      .tc-footer{border-top:1px solid var(--border-panel);background:rgba(0,0,0,.22);display:flex;flex-direction:column}
      .tc-status-bar{padding:8px 16px;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
      .tc-status-left{display:flex;align-items:center;gap:8px;min-width:0;flex:1}
      .tc-stage-pill{font-size:9px;font-weight:700;text-transform:uppercase;letter-spacing:.05em;border-radius:4px;padding:2px 6px;border:1px solid var(--border-panel);color:var(--text-muted);white-space:nowrap}
      .tc-stage-pill.running{color:#93c5fd;border-color:#3b82f688;background:#3b82f620}
      .tc-stage-pill.ok{color:#6ee7b7;border-color:#10b98188;background:#10b98120}
      .tc-stage-pill.error{color:#fca5a5;border-color:#ef444488;background:#ef444420}
      .tc-status{font-size:11px;color:var(--text-main);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.tc-status.error{color:#fca5a5}
      .tc-status-right{display:flex;align-items:center;gap:8px;font-size:10px;color:var(--text-muted);font-variant-numeric:tabular-nums;white-space:nowrap}
      .tc-progress-wrap{padding:0 16px 8px;display:flex;align-items:center;gap:10px}
      .tc-progress-wrap[hidden]{display:none}
      .tc-progress-track{flex:1;height:6px;background:rgba(255,255,255,.08);border-radius:99px;overflow:hidden;position:relative}
      .tc-progress-fill{height:100%;width:0%;background:linear-gradient(90deg,#3b82f6,#10b981);border-radius:99px;transition:width .25s ease}
      .tc-progress-fill.error{background:#ef4444}
      .tc-progress-fill.indeterminate{width:35%!important;animation:tc-slide 1.2s ease-in-out infinite}
      @keyframes tc-slide{0%{transform:translateX(-110%)}100%{transform:translateX(320%)}}
      .tc-progress-pct{font-size:10px;color:var(--text-muted);min-width:34px;text-align:right;font-variant-numeric:tabular-nums}
      .tc-console-drawer{border-top:1px solid var(--border-panel);background:#080c12;padding:8px 16px;max-height:190px;overflow:auto}
      .tc-console-drawer[hidden]{display:none}
      .tc-console-pre{margin:0;white-space:pre-wrap;word-break:break-word;font:10px/1.48 monospace;color:#b7d5ec}
      @media(max-width:760px){#truckcad-backdrop{padding:4px}.tc-body{grid-template-columns:116px minmax(0,1fr)}.tc-side{padding:7px}.tc-toolbar{padding:9px}.tc-content{padding:9px}.tc-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.tc-row{grid-template-columns:minmax(0,1fr) auto}.tc-row>*:nth-child(2),.tc-row>*:nth-child(3){display:none}.tc-head-actions .tc-btn{padding:6px}.tc-brand strong{font-size:12px}}
    `;
    document.head.appendChild(style);
    this.root = document.createElement('div');
    this.root.id = 'truckcad-backdrop';
    this.root.innerHTML = `
      <section id="truckcad-window" role="dialog" aria-modal="true" aria-label="TruckCAD vehicle project workspace">
        <header class="tc-head">
          <div class="tc-brand"><i data-lucide="truck"></i><div><strong>TruckCAD</strong><div class="tc-subtitle">Parametric vehicle engineering workspace · CadQuery / OpenCascade</div></div></div>
          <div class="tc-head-actions">
            <button class="tc-btn" data-action="open-project">Open .truckcad</button>
            <button class="tc-btn" data-action="export-project">Export project</button>
            <button class="tc-btn primary" data-action="new-project">New project</button>
            <button class="tc-btn tc-close" data-action="close" aria-label="Close">×</button>
          </div>
        </header>
        <div class="tc-body">
          <aside class="tc-side">
            <div class="tc-side-title">Vehicle systems</div>
            <div id="tc-categories"></div>
            <div class="tc-card" style="margin-top:16px"><h3>Geometry policy</h3><p>Authoritative CAD remains B-rep. Planar regions are consolidated; cylinders and curved surfaces remain analytic. Display meshes are separate from STEP engineering geometry.</p></div>
          </aside>
          <main class="tc-main">
            <div class="tc-toolbar"><div><div class="tc-project-name" id="tc-project-name">No project loaded</div><div class="tc-meta" id="tc-project-meta">Create or open a TruckCAD project to begin.</div></div><div class="tc-actions"><select id="tc-upload-category" class="tc-input tc-select" aria-label="Part category"></select><input id="tc-subcategory" class="tc-input" placeholder="Subfolder (optional)" style="width:145px"><button class="tc-btn primary" data-action="add-parts">Add source parts</button><button class="tc-btn" data-action="build-drivetrain">Build HM290 + NP205</button></div></div>
            <div class="tc-content" id="tc-content"><div class="tc-empty"><strong>Start your vehicle project</strong>Create a project or open an existing .truckcad archive. Then bring your original parts into their vehicle-system folders.</div></div>
            <footer class="tc-footer">
              <div class="tc-status-bar">
                <div class="tc-status-left">
                  <span id="tc-stage-pill" class="tc-stage-pill">READY</span>
                  <div id="tc-status" class="tc-status" role="status">Ready.</div>
                </div>
                <div class="tc-status-right">
                  <span id="tc-elapsed"></span>
                  <span>mm</span>
                  <button type="button" class="tc-btn tc-mini" data-action="toggle-log" id="tc-log-toggle">Log</button>
                  <button type="button" class="tc-btn tc-mini" data-action="copy-log">Copy</button>
                  <button type="button" class="tc-btn tc-mini" data-action="clear-log">Clear</button>
                </div>
              </div>
              <div class="tc-progress-wrap" id="tc-progress-wrap" hidden>
                <div class="tc-progress-track"><div class="tc-progress-fill" id="tc-progress-fill"></div></div>
                <span class="tc-progress-pct" id="tc-progress-pct">0%</span>
              </div>
              <div class="tc-console-drawer" id="tc-console-drawer" hidden>
                <pre class="tc-console-pre" id="tc-console-pre">No activity logged yet.</pre>
              </div>
            </footer>
          </main>
        </div>
        <input id="tc-file-input" type="file" multiple hidden accept=".step,.stp,.stl,.obj,.3mf,.glb,.gltf,.ply,.igs,.iges,.brep,.fcstd,.wrl,.vrml,.dae">
        <input id="tc-project-input" type="file" hidden accept=".truckcad,application/zip">
      </section>`;
    document.body.appendChild(this.root);
    this.root.addEventListener('click', (event) => this._onClick(event));
    this.root.addEventListener('change', (event) => this._onChange(event));
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && this.root.classList.contains('active')) this.close();
    });
    this.attachToolbarButton();
    if (window.lucide && typeof window.lucide.createIcons === 'function') window.lucide.createIcons();
  }

  attachToolbarButton() {
    const ribbon = document.getElementById('top-ribbon');
    if (!ribbon || ribbon.querySelector('#btn-truckcad')) return;
    let group = ribbon.querySelector('.ribbon-row-1 .tool-group');
    if (!group) {
      const row = ribbon.querySelector('.ribbon-row-1') || ribbon.firstElementChild;
      if (!row) return;
      group = document.createElement('div');
      group.className = 'tool-group';
      const label = document.createElement('span');
      label.className = 'group-label'; label.textContent = 'Vehicle';
      group.appendChild(label); row.appendChild(group);
    } else {
      const label = document.createElement('span');
      label.className = 'group-label'; label.textContent = 'Vehicle';
      const vehicleGroup = document.createElement('div'); vehicleGroup.className = 'tool-group'; vehicleGroup.appendChild(label);
      ribbon.querySelector('.ribbon-row-1').appendChild(vehicleGroup);
      group = vehicleGroup;
    }
    const button = document.createElement('button');
    button.className = 'tool-btn'; button.id = 'btn-truckcad'; button.type = 'button';
    button.title = 'Open TruckCAD vehicle engineering workspace';
    button.innerHTML = '<i data-lucide="truck" class="tool-icon"></i><span class="tool-text">TruckCAD</span>';
    button.addEventListener('click', () => this.open());
    group.appendChild(button);
    if (window.lucide && typeof window.lucide.createIcons === 'function') window.lucide.createIcons();
  }

  open() {
    if (!this.root) this.mount();
    this.root.classList.add('active');
    this.refresh().catch((error) => this.setStatus(error.message, true));
  }

  close() { this.root?.classList.remove('active'); }

  _timestamp() {
    return new Date().toLocaleTimeString([], { hour12: false });
  }

  _formatElapsed(seconds) {
    const total = Math.max(0, Math.floor(Number(seconds || 0)));
    const m = Math.floor(total / 60);
    const s = total % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  }

  appendLog(message) {
    if (!message) return;
    const line = `[${this._timestamp()}] ${String(message).trim()}`;
    this.logEntries.push(line);
    if (this.logEntries.length > 350) this.logEntries = this.logEntries.slice(-350);
    this._renderLog();
  }

  setServerLogTail(logTail) {
    if (!logTail) return;
    const pre = this.root?.querySelector('#tc-console-pre');
    if (pre) {
      pre.textContent = String(logTail);
      const drawer = this.root?.querySelector('#tc-console-drawer');
      if (drawer && !drawer.hidden) drawer.scrollTop = drawer.scrollHeight;
    }
  }

  _renderLog() {
    const pre = this.root?.querySelector('#tc-console-pre');
    if (!pre) return;
    pre.textContent = this.logEntries.length ? this.logEntries.join('\n') : 'No activity logged yet.';
    const drawer = this.root?.querySelector('#tc-console-drawer');
    if (drawer && !drawer.hidden) drawer.scrollTop = drawer.scrollHeight;
  }

  setLogOpen(open) {
    this.logOpen = !!open;
    const drawer = this.root?.querySelector('#tc-console-drawer');
    const toggle = this.root?.querySelector('#tc-log-toggle');
    if (drawer) {
      drawer.hidden = !this.logOpen;
      if (this.logOpen) drawer.scrollTop = drawer.scrollHeight;
    }
    if (toggle) toggle.textContent = this.logOpen ? 'Hide log' : 'Log';
  }

  _startElapsedTimer() {
    this._stopElapsedTimer();
    this.activeJobStartedAt = Date.now();
    const elapsedEl = this.root?.querySelector('#tc-elapsed');
    if (elapsedEl) elapsedEl.textContent = '00:00';
    this.timerHandle = setInterval(() => {
      if (!this.activeJobStartedAt) return;
      const secs = (Date.now() - this.activeJobStartedAt) / 1000;
      const el = this.root?.querySelector('#tc-elapsed');
      if (el) el.textContent = this._formatElapsed(secs);
    }, 500);
  }

  _stopElapsedTimer(finalSeconds = null) {
    if (this.timerHandle) {
      clearInterval(this.timerHandle);
      this.timerHandle = null;
    }
    const el = this.root?.querySelector('#tc-elapsed');
    if (el && finalSeconds != null) el.textContent = this._formatElapsed(finalSeconds);
    this.activeJobStartedAt = null;
  }

  setProgress(percent, opts = {}) {
    const wrap = this.root?.querySelector('#tc-progress-wrap');
    const fill = this.root?.querySelector('#tc-progress-fill');
    const pctLabel = this.root?.querySelector('#tc-progress-pct');
    if (!wrap || !fill || !pctLabel) return;
    if (opts.hidden) {
      wrap.hidden = true;
      fill.classList.remove('indeterminate', 'error');
      return;
    }
    wrap.hidden = false;
    fill.classList.toggle('indeterminate', !!opts.indeterminate);
    fill.classList.toggle('error', !!opts.error);
    const clamped = Math.max(0, Math.min(100, Math.round(Number(percent || 0))));
    fill.style.width = `${clamped}%`;
    pctLabel.textContent = opts.indeterminate ? '…' : `${clamped}%`;
  }

  setStatus(message, isError = false, opts = {}) {
    const node = this.root?.querySelector('#tc-status');
    const pill = this.root?.querySelector('#tc-stage-pill');
    const stage = opts.stage || (isError ? 'ERROR' : 'INFO');
    if (node) {
      node.textContent = message || '';
      node.title = message || '';
      node.classList.toggle('error', !!isError);
    }
    if (pill) {
      pill.textContent = stage;
      pill.classList.remove('running', 'ok', 'error');
      if (isError) pill.classList.add('error');
      else if (opts.running) pill.classList.add('running');
      else if (stage === 'COMPLETE' || stage === 'DONE' || stage === 'READY') pill.classList.add('ok');
    }
    if (!opts.skipLog && message) this.appendLog(`${stage}: ${message}`);
    if (isError) this.setLogOpen(true);
    if (typeof opts.percent === 'number' || opts.indeterminate) {
      this.setProgress(opts.percent ?? 0, { indeterminate: !!opts.indeterminate, error: !!isError });
    } else if (opts.hideProgress) {
      this.setProgress(0, { hidden: true });
    }
  }

  esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' }[ch]));
  }

  async refresh() {
    const data = await this.request('/catalog');
    this.catalog = data;
    this.project = data.active_project?.project || null;
    this.cadWorker = data.cad_worker || null;
    this._renderCategories(data.categories || []);
    this._renderCategorySelect(data.categories || []);
    this.renderContent(data.active_project || {});
  }

  _renderCategories(categories) {
    const node = this.root.querySelector('#tc-categories');
    const totalParts = (this.project?.parts || []).length;
    const totalBuilds = (this.project?.builds || []).length;
    node.innerHTML = categories.map((cat) => {
      const isTop = cat.id === 'Full_Assembly';
      const count = isTop ? `${totalParts}${totalBuilds ? `+${totalBuilds}` : ''}` : (cat.part_count || 0);
      return `
      <button type="button" class="tc-category ${isTop ? 'top-assembly' : ''} ${this.activeCategory === cat.id ? 'active' : ''}" data-category="${this.esc(cat.id)}">
        <span>${this.esc(cat.label)}</span><span class="tc-count">${this.esc(count)}</span>
      </button>`;
    }).join('');
  }

  _renderCategorySelect(categories) {
    const select = this.root.querySelector('#tc-upload-category');
    const previous = select.value || this.activeCategory;
    select.innerHTML = categories.map((cat) => `<option value="${this.esc(cat.id)}">${this.esc(cat.label)}</option>`).join('');
    select.value = categories.some((cat) => cat.id === previous) ? previous : 'Full_Assembly';
  }

  _latestConversion(part) {
    const gens = Array.isArray(part.generated_files) ? part.generated_files : [];
    return [...gens].reverse().find((item) => item && item.type === 'FORMAT_CONVERSION' && item.file) || null;
  }

  _convertTargetFor(part) {
    const ext = String(part.source_extension || '').toLowerCase();
    if (MESH_TO_STEP_EXTS.includes(ext)) return 'step';
    if (CAD_TO_STL_EXTS.includes(ext)) return 'stl';
    return null;
  }

  _partsForActiveCategory(parts) {
    if (this.activeCategory === 'Full_Assembly') return parts;
    return parts.filter((part) => part.category === this.activeCategory);
  }

  renderContent(snapshot = {}) {
    const project = snapshot.project || this.project;
    const content = this.root.querySelector('#tc-content');
    const name = this.root.querySelector('#tc-project-name');
    const meta = this.root.querySelector('#tc-project-meta');

    const workerBanner = (this.cadWorker && this.cadWorker.ok === false)
      ? `<div class="tc-warn-banner"><strong>CadQuery worker is not ready</strong> — HM290 + NP205 build, STEP inspection, STEP preview fallback, and STEP optimization require <code>cadquery==2.8.0</code> in the isolated <code>.venv</code>.<div>${this.esc(this.cadWorker.error || '')}</div>${this.cadWorker.install_hint ? `<code>${this.esc(this.cadWorker.install_hint)}</code>` : ''}</div>`
      : '';

    if (!project) {
      name.textContent = 'No project loaded';
      meta.textContent = 'Start with a new vehicle project or open a .truckcad archive.';
      content.innerHTML = `${workerBanner}<div class="tc-empty"><strong>TruckCAD is ready for its first project</strong><p style="margin-bottom:14px">Your truck is organized into nine systems starting with Full Assembly. Original STEP/mesh files stay preserved while CadQuery definitions and generated deliverables live alongside them.</p><div style="display:flex;gap:8px;justify-content:center;flex-wrap:wrap"><input class="tc-input" id="tc-new-name" placeholder="Project name (e.g. GM 4x4 Truck)" value="GM 4x4 Truck"><button class="tc-btn primary" data-action="create-project">Create project</button><button class="tc-btn" data-action="open-project">Open .truckcad</button></div></div>`;
      return;
    }
    this.project = project;
    const parts = project.parts || [];
    const isFullAssembly = this.activeCategory === 'Full_Assembly';
    const activeParts = this._partsForActiveCategory(parts);
    const builds = project.builds || [];
    const latestBuild = [...builds].reverse().find((b) => b && b.status === 'COMPLETE' && b.job_id) || null;
    name.textContent = project.project_name || project.project_id;
    meta.textContent = `${parts.length} registered parts · ${builds.length} assembly builds · Project ID ${project.project_id} · Schema ${project.schema_version}`;
    const states = snapshot.state_counts || {};
    const received = states.RECEIVED || 0;
    const inspected = states.INSPECTED || 0;
    const optimized = states.OPTIMIZED || 0;
    const categoryName = (this.catalog?.categories || []).find((c) => c.id === this.activeCategory)?.label || this.activeCategory;

    const viewableCount = activeParts.filter((p) => VIEWABLE_EXTS.includes(String(p.source_extension || '').toLowerCase())).length;
    const stepCount = activeParts.filter((p) => ['.step','.stp'].includes(String(p.source_extension || '').toLowerCase())).length;
    const convertibleCount = activeParts.filter((p) => !!this._convertTargetFor(p)).length;

    const categoryActionsBar = `
      <div class="tc-cat-actions">
        <div class="tc-cat-actions-title">${isFullAssembly ? 'Full Assembly Actions' : `${this.esc(categoryName)} System Actions`} (${activeParts.length} part${activeParts.length === 1 ? '' : 's'})</div>
        <div class="tc-cat-actions-btns">
          ${isFullAssembly && latestBuild ? `<button class="tc-btn tc-mini primary" data-action="view-build" data-job="${this.esc(latestBuild.job_id)}">View Latest Build</button>` : ''}
          ${isFullAssembly ? `<button class="tc-btn tc-mini" data-action="build-drivetrain">Build HM290 + NP205</button>` : ''}
          ${isFullAssembly ? `<button class="tc-btn tc-mini" data-action="export-project">Export .truckcad</button>` : ''}
          <button class="tc-btn tc-mini" data-action="cat-view-all" ${viewableCount ? '' : 'disabled'}>View All (${viewableCount})</button>
          <button class="tc-btn tc-mini" data-action="cat-inspect-all" ${activeParts.length ? '' : 'disabled'}>Inspect All</button>
          <button class="tc-btn tc-mini" data-action="cat-optimize-all" ${stepCount ? '' : 'disabled'}>Optimize All STEP (${stepCount})</button>
          <button class="tc-btn tc-mini" data-action="cat-convert-all" ${convertibleCount ? '' : 'disabled'}>Convert All (${convertibleCount})</button>
          <button class="tc-btn tc-mini" data-action="cat-cadquery-all" ${activeParts.length ? '' : 'disabled'} title="Batch generate parametric CadQuery .py scripts for all parts in this view">CadQuery Recompute All (${activeParts.length})</button>
          <button class="tc-btn tc-mini danger" data-action="cat-delete-all" ${activeParts.length ? '' : 'disabled'}>Delete All</button>
        </div>
      </div>`;

    const list = activeParts.length ? `
      <div class="tc-row head"><span>Component</span><span>Source</span><span>Workflow state</span><span>Actions</span></div>
      ${activeParts.map((part) => {
        const ext = String(part.source_extension || '').toLowerCase();
        const convertTarget = this._convertTargetFor(part);
        const conv = this._latestConversion(part);
        const canView = VIEWABLE_EXTS.includes(ext);
        const convBadge = conv ? ` · +${String(conv.format || '').toUpperCase()}` : '';
        const catTag = isFullAssembly ? ` · ${part.category}` : '';
        return `
        <div class="tc-row">
          <div class="tc-part-name"><b title="${this.esc(part.name)}">${this.esc(part.name)}</b><small>${this.esc(part.part_id)}${this.esc(catTag)} · ${this.esc(part.subcategory || categoryName)}${this.esc(convBadge)}</small></div>
          <div>${this.esc(ext.replace('.', '').toUpperCase())} · ${this._formatBytes(part.source_bytes)}</div>
          <div><span class="tc-state ${part.state === 'INSPECTED' || part.state === 'OPTIMIZED' ? 'good' : 'warn'}">${this.esc(part.state || 'RECEIVED')}</span></div>
          <div class="tc-part-actions">
            ${canView ? `<button class="tc-btn tc-mini" data-action="view-part" data-part="${this.esc(part.part_id)}" data-ext="${this.esc(ext)}" data-variant="best">View</button>` : ''}
            ${conv ? `<button class="tc-btn tc-mini" data-action="view-part" data-part="${this.esc(part.part_id)}" data-ext=".${this.esc(conv.format)}" data-variant="converted" title="View converted ${this.esc(String(conv.format).toUpperCase())} file">View ${this.esc(String(conv.format).toUpperCase())}</button>` : ''}
            <button class="tc-btn tc-mini" data-action="inspect-part" data-part="${this.esc(part.part_id)}">Inspect</button>
            ${['.step','.stp'].includes(ext) ? `<button class="tc-btn tc-mini" data-action="optimize-part" data-part="${this.esc(part.part_id)}">Optimize</button>` : ''}
            ${convertTarget ? `<button class="tc-btn tc-mini" data-action="convert-part" data-part="${this.esc(part.part_id)}" data-target="${this.esc(convertTarget)}">To ${convertTarget.toUpperCase()}</button>` : ''}
            <button class="tc-btn tc-mini" data-action="cadquery-recompute" data-part="${this.esc(part.part_id)}" title="Read mesh & generate parametric CadQuery script">CadQuery Recompute</button>
            ${part.cadquery_source ? `<button class="tc-btn tc-mini" data-action="view-cadquery" data-part="${this.esc(part.part_id)}" title="Show generated CadQuery .py script">View .py</button><button class="tc-btn tc-mini" data-action="run-cadquery-view" data-part="${this.esc(part.part_id)}" title="Auto-run generated .py script and load solid into viewport">CadQuery View</button>` : ''}
            <button class="tc-btn tc-mini danger" data-action="delete-part" data-part="${this.esc(part.part_id)}" data-name="${this.esc(part.name)}">Delete</button>
          </div>
        </div>`;
      }).join('')}` : `<div class="tc-empty"><strong>No ${this.esc(categoryName)} parts yet</strong>Add original STEP, STL, OBJ, GLB or other supported source files. Each file is registered with its hash and original path.</div>`;
    const buildRows = builds.slice(-5).reverse().map((build) => `<div class="tc-row"><div class="tc-part-name"><b>${this.esc(build.type || 'Assembly build')}</b><small>${this.esc(build.job_id || '')}</small></div><div>CadQuery</div><div><span class="tc-state good">${this.esc(build.status || 'COMPLETE')}</span></div><div class="tc-part-actions"><span class="tc-state">${this.esc(build.part_count || 0)} parts</span><button class="tc-btn tc-mini" data-action="view-build" data-job="${this.esc(build.job_id || '')}">View assembly</button><button class="tc-btn tc-mini" data-action="register-build-parts" data-job="${this.esc(build.job_id || '')}">Import Parts</button><button class="tc-btn tc-mini" data-action="download-build" data-job="${this.esc(build.job_id || '')}">Download STEP</button></div></div>`).join('');
    content.innerHTML = `
      ${workerBanner}
      <div class="tc-grid"><div class="tc-metric"><b>${parts.length}</b><span>REGISTERED PARTS</span></div><div class="tc-metric"><b>${received}</b><span>RECEIVED</span></div><div class="tc-metric"><b>${inspected}</b><span>INSPECTED</span></div><div class="tc-metric"><b>${optimized}</b><span>OCCT OPTIMIZED</span></div></div>
      ${categoryActionsBar}
      ${buildRows && isFullAssembly ? `<div class="tc-section-title">Assembly builds · ${builds.length}</div>${buildRows}<div class="tc-section-title" style="margin-top:18px">All registered components · ${activeParts.length}</div>` : `<div class="tc-section-title">${this.esc(categoryName)} · ${activeParts.length} components</div>`}
      ${list}
      ${buildRows && !isFullAssembly ? `<div class="tc-section-title" style="margin-top:20px">Recent assembly builds</div>${buildRows}` : ''}
      <div class="tc-card" style="margin-top:18px"><h3>Reconstruction policy</h3><p>Inspection never modifies the source. STEP optimization performs conservative OpenCascade same-domain unification and rejects candidates that violate solid count, bounding-box, volume or validity invariants. Viewing STEP files automatically falls back to a cached CadQuery STL preview if the web runtime cannot parse a complex STEP directly.</p></div>`;
  }

  _formatBytes(value) {
    const bytes = Number(value || 0);
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }

  _filenameFromResponse(response, fallbackName) {
    const explicit = response.headers.get('X-TruckCAD-Filename');
    if (explicit) return explicit;
    const disp = response.headers.get('Content-Disposition') || '';
    const match = disp.match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i);
    if (match && match[1]) return decodeURIComponent(match[1].trim());
    return fallbackName;
  }

  async _viewPartWithFallback(partId, ext, variant = 'best') {
    const isStepLike = ['.step', '.stp', '.igs', '.iges'].includes(String(ext || '').toLowerCase());
    const primaryPath = `/parts/${encodeURIComponent(partId)}/file?variant=${encodeURIComponent(variant)}`;
    const fallbackPath = isStepLike
      ? `/parts/${encodeURIComponent(partId)}/preview-stl?variant=${encodeURIComponent(variant)}`
      : null;
    return this._importIntoViewport(primaryPath, `${partId}${ext}`, fallbackPath, `${partId}_preview.stl`);
  }

  async _viewBuildWithFallback(jobId) {
    const primaryPath = `/builds/${encodeURIComponent(jobId)}/file`;
    const fallbackPath = `/builds/${encodeURIComponent(jobId)}/preview-stl`;
    return this._importIntoViewport(primaryPath, `Drivetrain_${jobId}.step`, fallbackPath, `Drivetrain_${jobId}_preview.stl`);
  }

  async _onClick(event) {
    const button = event.target.closest('[data-action], [data-category]');
    if (!button) return;
    if (button.dataset.category) {
      this.activeCategory = button.dataset.category;
      this._renderCategories(this.catalog?.categories || []);
      this.renderContent(this.catalog?.active_project || {});
      return;
    }
    const action = button.dataset.action;
    try {
      if (action === 'close') this.close();
      else if (action === 'toggle-log') this.setLogOpen(!this.logOpen);
      else if (action === 'clear-log') {
        this.logEntries = [];
        this._renderLog();
      } else if (action === 'copy-log') {
        const text = this.root?.querySelector('#tc-console-pre')?.textContent || '';
        await navigator.clipboard.writeText(text);
        this.setStatus('Copied activity log to clipboard.', false, { stage: 'COPIED', skipLog: true });
      } else if (action === 'new-project') {
        const name = window.prompt('TruckCAD project name:', 'GM 4x4 Truck');
        if (name === null) return;
        await this.createProject(name);
      } else if (action === 'create-project') {
        const name = this.root.querySelector('#tc-new-name')?.value || 'GM 4x4 Truck';
        await this.createProject(name);
      } else if (action === 'open-project') this.root.querySelector('#tc-project-input').click();
      else if (action === 'export-project') {
        this.setStatus('Packaging .truckcad project archive…', false, { stage: 'EXPORT', running: true, indeterminate: true });
        this._startElapsedTimer();
        const response = await fetch(`${this.endpoint}/project/export`);
        if (!response.ok) throw new Error(`Project export failed: HTTP ${response.status}`);
        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const anchor = document.createElement('a'); anchor.href = url;
        anchor.download = `${(this.project?.project_id || 'TruckCAD_Project')}.truckcad`;
        document.body.appendChild(anchor); anchor.click(); anchor.remove(); URL.revokeObjectURL(url);
        this._stopElapsedTimer();
        this.setStatus(`Exported ${anchor.download} (${this._formatBytes(blob.size)}).`, false, { stage: 'COMPLETE', percent: 100 });
      } else if (action === 'download-build') {
        const jobId = button.dataset.job;
        const response = await fetch(`${this.endpoint}/builds/${encodeURIComponent(jobId)}/file`);
        if (!response.ok) throw new Error(`Assembly download failed: HTTP ${response.status}`);
        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const anchor = document.createElement('a'); anchor.href = url;
        anchor.download = `Drivetrain_${jobId}.step`;
        document.body.appendChild(anchor); anchor.click(); anchor.remove(); URL.revokeObjectURL(url);
        this.setStatus(`Downloaded ${anchor.download} (${this._formatBytes(blob.size)}).`, false, { stage: 'COMPLETE', percent: 100 });
      } else if (action === 'add-parts') {
        if (!this.project) throw new Error('Create or open a project before adding parts.');
        this.root.querySelector('#tc-file-input').click();
      } else if (action === 'view-part') {
        button.disabled = true;
        const partId = button.dataset.part;
        const ext = button.dataset.ext || '.step';
        const variant = button.dataset.variant || 'best';
        this._startElapsedTimer();
        this.setStatus(`Downloading ${partId} (${variant}) for viewport…`, false, { stage: 'VIEW', running: true, percent: 15 });
        const payload = await this._viewPartWithFallback(partId, ext, variant);
        this._stopElapsedTimer();
        this.setStatus(`${partId} loaded into viewport (${payload.vertex_count || 0} verts).`, false, { stage: 'COMPLETE', percent: 100 });
      } else if (action === 'view-build') {
        button.disabled = true;
        this._startElapsedTimer();
        this.setStatus('Loading HM290 + NP205 assembly into viewport…', false, { stage: 'VIEW', running: true, percent: 15 });
        const payload = await this._viewBuildWithFallback(button.dataset.job);
        this._stopElapsedTimer();
        this.setStatus(`HM290 + NP205 assembly loaded (${payload.vertex_count || 0} verts).`, false, { stage: 'COMPLETE', percent: 100 });
      } else if (action === 'inspect-part') {
        button.disabled = true;
        this._startElapsedTimer();
        this.setStatus(`Inspecting ${button.dataset.part}…`, false, { stage: 'INSPECT', running: true, indeterminate: true });
        const data = await this.request(`/parts/${encodeURIComponent(button.dataset.part)}/inspect`, { method: 'POST' });
        this._stopElapsedTimer();
        this.setStatus(`Inspection complete: ${data.inspection.face_count ?? '—'} faces · ${data.inspection.solid_count ?? '—'} solids.`, false, { stage: 'COMPLETE', percent: 100 });
        await this.refresh();
      } else if (action === 'optimize-part') {
        button.disabled = true;
        this._startElapsedTimer();
        this.setStatus(`Conservatively optimizing ${button.dataset.part} (same-domain unification)…`, false, { stage: 'OPTIMIZE', running: true, indeterminate: true });
        const data = await this.request(`/parts/${encodeURIComponent(button.dataset.part)}/optimize-step`, { method: 'POST' });
        this._stopElapsedTimer();
        const reduction = data.optimization.face_reduction ?? 0;
        const ratio = data.optimization.size_ratio;
        this.setStatus(`OCCT optimization complete. Face reduction: ${reduction}; size: ${ratio == null ? 'n/a' : `${(ratio * 100).toFixed(1)}%`}.`, false, { stage: 'COMPLETE', percent: 100 });
        await this.refresh();
      } else if (action === 'convert-part') {
        button.disabled = true;
        const partId = button.dataset.part;
        const target = button.dataset.target;
        this._startElapsedTimer();
        this.setStatus(`Starting conversion of ${partId} → .${target.toUpperCase()}…`, false, { stage: 'CONVERT', running: true, percent: 2 });
        const data = await this.request(`/parts/${encodeURIComponent(partId)}/convert`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ target_format: target })
        });
        this._pollJob(data.job_id, `Convert ${partId} → ${target.toUpperCase()}`);
      } else if (action === 'register-build-parts') {
        button.disabled = true;
        const jobId = button.dataset.job;
        this._startElapsedTimer();
        this.setStatus(`Registering individual STEP parts from build ${jobId}…`, false, { stage: 'IMPORT', running: true, indeterminate: true });
        const data = await this.request(`/builds/${encodeURIComponent(jobId)}/register-parts`, { method: 'POST' });
        this._stopElapsedTimer();
        this.setStatus(`Imported ${data.registered_count} part(s) from ${jobId}${data.skipped_count ? ` (${data.skipped_count} already registered)` : ''}.`, false, { stage: 'COMPLETE', percent: 100 });
        await this.refresh();
      } else if (action === 'cadquery-recompute') {
        button.disabled = true;
        const partId = button.dataset.part;
        this._startElapsedTimer();
        this.setStatus(`Starting CadQuery Recompute for ${partId}…`, false, { stage: 'FITTING', running: true, percent: 5 });
        const data = await this.request(`/parts/${encodeURIComponent(partId)}/to-cadquery`, { method: 'POST' });
        this._pollJob(data.job_id, `CadQuery Recompute (${partId})`);
      } else if (action === 'cat-cadquery-all') {
        const list = this._partsForActiveCategory(this.project?.parts || []);
        const total = list.length;
        if (!total) return;
        this.setProgress(5);
        this.appendLog(`Batch CadQuery Recompute: 0/${total}`);
        let ok = 0;
        for (let i = 0; i < total; i++) {
          const p = list[i];
          this.setProgress(Math.round(((i + 0.5) / total) * 100));
          this.appendLog(`Batch CadQuery Recompute: ${i + 1}/${total} ${p.name}`);
          try {
            await this.request(`/parts/${encodeURIComponent(p.part_id)}/to-cadquery`, { method: 'POST' });
            ok++;
          } catch (err) {
            this.appendLog(`CadQuery recompute skipped ${p.part_id}: ${err.message}`);
          }
        }
        await this.refresh();
        this.setProgress(100);
        this.appendLog(`Batch CadQuery Recompute complete: ${ok}/${total} scripts generated`);
      } else if (action === 'run-cadquery-view') {
        const partId = button.dataset.part;
        this.setProgress(15);
        this.appendLog(`CadQuery View: loading script for ${partId}…`);
        const data = await this.request(`/parts/${encodeURIComponent(partId)}/cadquery`);
        const code = data?.content || data?.script || '';
        const fname = data?.filename || `${partId}.py`;
        if (!code) throw new Error('No generated CadQuery script found for this part.');
        this.setProgress(45);
        this.appendLog(`CadQuery View: executing ${fname} in .venv…`);
        const base = this.basePath || window.GP3D_BASE_PATH || '';
        const resp = await fetch(`${base}/api/script/run`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ code, filename: fname })
        });
        const raw = await resp.text();
        let payload = null;
        try { payload = JSON.parse(raw); } catch (_) { payload = null; }
        if (!resp.ok || !payload) {
          throw new Error((payload && payload.error) ? payload.error : `HTTP ${resp.status}: ${raw.slice(0, 300)}`);
        }
        window.dispatchEvent(new CustomEvent('gp3d:document-imported', { detail: payload }));
        this.setProgress(100);
        this.appendLog(`CadQuery View loaded: ${payload.output_file || fname} (${payload.vertex_count || 0} verts)`);
        if (typeof this.close === 'function') this.close();
      } else if (action === 'view-cadquery') {
        const partId = button.dataset.part;
        const data = await this.request(`/parts/${encodeURIComponent(partId)}/cadquery`);
        this.setServerLogTail(data.content || '');
        this.setLogOpen(true);
        this.setStatus(`Showing ${data.filename} (${partId}) in log drawer — click Copy to copy script.`, false, { stage: 'CADQUERY', percent: 100, skipLog: true });
      } else if (action === 'delete-part') {
        const partId = button.dataset.part;
        const partName = button.dataset.name || partId;
        if (!window.confirm(`Delete "${partName}" (${partId}) and its generated files from this project?`)) return;
        button.disabled = true;
        this.setStatus(`Deleting ${partId}…`, false, { stage: 'DELETE', running: true, indeterminate: true });
        const data = await this.request(`/parts/${encodeURIComponent(partId)}`, { method: 'DELETE' });
        this.setStatus(`Deleted ${partId} (${(data.removed_files || []).length} file(s) removed).`, false, { stage: 'COMPLETE', percent: 100 });
        await this.refresh();
      } else if (action === 'build-drivetrain') {
        if (!this.project) throw new Error('Create or open a project before building the drivetrain.');
        this._startElapsedTimer();
        this.setStatus('Queueing HM290 + NP205 CadQuery build…', false, { stage: 'QUEUED', running: true, percent: 2 });
        const data = await this.request('/build/drivetrain', { method: 'POST' });
        this._pollJob(data.job_id, 'HM290 + NP205 Build');
      } else if (action === 'cat-view-all') {
        await this._batchCategoryAction('view');
      } else if (action === 'cat-inspect-all') {
        await this._batchCategoryAction('inspect');
      } else if (action === 'cat-optimize-all') {
        await this._batchCategoryAction('optimize');
      } else if (action === 'cat-convert-all') {
        await this._batchCategoryAction('convert');
      } else if (action === 'cat-delete-all') {
        await this._batchCategoryAction('delete');
      }
    } catch (error) {
      this._stopElapsedTimer();
      this.setStatus(error.message || String(error), true, { stage: 'FAILED', percent: 100 });
    } finally {
      if (button) button.disabled = false;
    }
  }

  async _batchCategoryAction(kind) {
    const parts = this._partsForActiveCategory(this.project?.parts || []);
    if (!parts.length) return;
    let targets = parts;
    if (kind === 'view') targets = parts.filter((p) => VIEWABLE_EXTS.includes(String(p.source_extension || '').toLowerCase()));
    else if (kind === 'optimize') targets = parts.filter((p) => ['.step','.stp'].includes(String(p.source_extension || '').toLowerCase()));
    else if (kind === 'convert') targets = parts.filter((p) => !!this._convertTargetFor(p));
    if (!targets.length) throw new Error(`No matching parts for batch ${kind}.`);

    const catLabel = (this.catalog?.categories || []).find((c) => c.id === this.activeCategory)?.label || this.activeCategory;
    if (kind === 'delete') {
      if (!window.confirm(`Delete ALL ${targets.length} part(s) in "${catLabel}" and their generated files?`)) return;
    }

    this._startElapsedTimer();
    this.setLogOpen(true);
    let ok = 0;
    let failed = 0;
    for (let i = 0; i < targets.length; i++) {
      const part = targets[i];
      const ext = String(part.source_extension || '').toLowerCase();
      const pct = Math.round(((i) / targets.length) * 100);
      this.setStatus(`[${i + 1}/${targets.length}] ${kind.toUpperCase()} ${part.part_id} (${part.name})…`, false, {
        stage: `BATCH ${kind.toUpperCase()}`, running: true, percent: pct
      });
      try {
        if (kind === 'view') {
          await this._viewPartWithFallback(part.part_id, ext, 'best');
        } else if (kind === 'inspect') {
          await this.request(`/parts/${encodeURIComponent(part.part_id)}/inspect`, { method: 'POST' });
        } else if (kind === 'optimize') {
          await this.request(`/parts/${encodeURIComponent(part.part_id)}/optimize-step`, { method: 'POST' });
        } else if (kind === 'convert') {
          const target = this._convertTargetFor(part);
          const started = await this.request(`/parts/${encodeURIComponent(part.part_id)}/convert`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ target_format: target })
          });
          await this._waitForJob(started.job_id);
        } else if (kind === 'delete') {
          await this.request(`/parts/${encodeURIComponent(part.part_id)}`, { method: 'DELETE' });
        }
        ok++;
      } catch (err) {
        failed++;
        this.appendLog(`ERROR ${part.part_id}: ${err.message || err}`);
      }
    }
    this._stopElapsedTimer();
    await this.refresh();
    this.setStatus(
      `Batch ${kind} finished on ${catLabel}: ${ok} succeeded${failed ? `, ${failed} failed` : ''}.`,
      failed > 0 && ok === 0,
      { stage: failed ? 'PARTIAL' : 'COMPLETE', percent: 100 }
    );
  }

  _waitForJob(jobId) {
    return new Promise((resolve, reject) => {
      const handle = setInterval(async () => {
        try {
          const job = await this.request(`/jobs/${encodeURIComponent(jobId)}`);
          if (job.log_tail) this.setServerLogTail(job.log_tail);
          if (job.stage === 'COMPLETE') {
            clearInterval(handle);
            resolve(job);
          } else if (job.stage === 'FAILED') {
            clearInterval(handle);
            reject(new Error(job.error || job.detail || 'Job failed'));
          }
        } catch (err) {
          clearInterval(handle);
          reject(err);
        }
      }, 1000);
    });
  }

  _uploadWithProgress(path, formData, label) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', `${this.endpoint}${path}`);
      xhr.setRequestHeader('Accept', 'application/json');
      xhr.upload.onprogress = (ev) => {
        if (ev.lengthComputable && ev.total > 0) {
          const pct = Math.round((ev.loaded / ev.total) * 90);
          this.setStatus(`${label}: ${this._formatBytes(ev.loaded)} / ${this._formatBytes(ev.total)}`, false, { stage: 'UPLOAD', running: true, percent: pct, skipLog: true });
        }
      };
      xhr.onload = () => {
        let payload = null;
        try { payload = JSON.parse(xhr.responseText || '{}'); } catch (_) {}
        if (xhr.status >= 200 && xhr.status < 300 && payload) resolve(payload);
        else reject(new Error((payload && (payload.error || payload.message)) || xhr.responseText?.slice(0, 300) || `HTTP ${xhr.status}`));
      };
      xhr.onerror = () => reject(new Error('Network error during upload.'));
      xhr.send(formData);
    });
  }

  async _onChange(event) {
    const target = event.target;
    if (target.id === 'tc-file-input' && target.files?.length) {
      try {
        if (!this.project) throw new Error('Create a project first.');
        const form = new FormData();
        form.append('category', this.root.querySelector('#tc-upload-category').value || this.activeCategory);
        form.append('subcategory', this.root.querySelector('#tc-subcategory').value || '');
        for (const file of target.files) form.append('files', file, file.name);
        this._startElapsedTimer();
        this.setStatus(`Uploading ${target.files.length} source file(s)…`, false, { stage: 'UPLOAD', running: true, percent: 2 });
        const data = await this._uploadWithProgress('/parts/upload', form, `Uploading ${target.files.length} file(s)`);
        this._stopElapsedTimer();
        const imported = data.added?.length || 0;
        const failures = data.errors?.length || 0;
        this.activeCategory = form.get('category');
        this.setStatus(`Registered ${imported} source file(s)${failures ? `; ${failures} rejected` : ''}. Originals preserved.`, failures > 0 && imported === 0, { stage: failures ? 'PARTIAL' : 'COMPLETE', percent: 100 });
        if (failures) {
          for (const err of data.errors) this.appendLog(`REJECTED ${err.filename}: ${err.error}`);
        }
        await this.refresh(); this._renderCategories(this.catalog.categories); this.renderContent(this.catalog.active_project);
      } catch (error) {
        this._stopElapsedTimer();
        this.setStatus(error.message || String(error), true, { stage: 'FAILED', percent: 100 });
      } finally { target.value = ''; }
    } else if (target.id === 'tc-project-input' && target.files?.length) {
      const file = target.files[0];
      try {
        if (!file.name.toLowerCase().endsWith('.truckcad')) {
          throw new Error('Choose a TruckCAD project archive ending in .truckcad.');
        }
        const form = new FormData();
        form.append('file', file, file.name);
        this._startElapsedTimer();
        this.setStatus(`Uploading ${file.name} (${this._formatBytes(file.size)})…`, false, { stage: 'OPEN', running: true, percent: 5 });
        const opened = await this._uploadWithProgress('/project/open', form, `Opening ${file.name}`);
        this.activeCategory = 'Full_Assembly';
        await this.refresh();
        const p = opened.project || this.project || {};
        const builds = Array.isArray(p.builds) ? p.builds : [];
        const partCount = Array.isArray(p.parts) ? p.parts.length : 0;
        const latestBuild = [...builds].reverse().find((item) =>
          item && item.status === 'COMPLETE' && item.main_step && item.job_id
        );
        if (latestBuild) {
          this.setStatus(`Opened ${p.project_name || file.name}. Loading latest assembly into viewport…`, false, { stage: 'VIEW', running: true, percent: 92 });
          try {
            await this._viewBuildWithFallback(latestBuild.job_id);
            this._stopElapsedTimer();
            this.setStatus(`Opened ${p.project_name || file.name} and loaded ${latestBuild.type || 'assembly'} (${partCount} parts).`, false, { stage: 'COMPLETE', percent: 100 });
          } catch (loadError) {
            this._stopElapsedTimer();
            this.setStatus(`Project opened, but assembly preview failed: ${loadError.message}`, true, { stage: 'WARN', percent: 100 });
          }
        } else {
          this._stopElapsedTimer();
          this.setStatus(`Opened ${p.project_name || file.name}: ${partCount} registered parts, no completed build yet.`, false, { stage: 'COMPLETE', percent: 100 });
        }
      } catch (error) {
        this._stopElapsedTimer();
        console.error('[TruckCAD] Project open failed:', error);
        this.setStatus(error.message || String(error), true, { stage: 'FAILED', percent: 100 });
      } finally { target.value = ''; }
    }
  }

  async _importIntoViewport(downloadPath, fallbackName, fallbackPreviewPath = null, fallbackPreviewName = null) {
    const attemptImport = async (path, name) => {
      const downloadResponse = await fetch(`${this.endpoint}${path}`);
      if (!downloadResponse.ok) {
        let message = `Could not read component file (HTTP ${downloadResponse.status})`;
        try { const payload = await downloadResponse.json(); message = payload.error || message; } catch (_) {}
        throw new Error(message);
      }
      const realName = this._filenameFromResponse(downloadResponse, name);
      const blob = await downloadResponse.blob();
      this.setStatus(`Importing ${realName} (${this._formatBytes(blob.size)}) into viewport…`, false, { stage: 'VIEW', running: true, percent: 60, skipLog: true });
      const form = new FormData();
      form.append('file', new File([blob], realName, { type: 'application/octet-stream' }));
      form.append('mode', 'import');
      const importResponse = await fetch(`${this.basePath}/api/importers/occt`, { method: 'POST', body: form });
      const raw = await importResponse.text();
      let payload = null;
      try { payload = JSON.parse(raw); } catch (_) {}
      if (!importResponse.ok) {
        throw new Error((payload && (payload.error || payload.message)) || raw.slice(0, 300) || `Viewport import failed (HTTP ${importResponse.status})`);
      }
      if (!payload) throw new Error('Viewport importer returned a non-JSON response.');
      window.dispatchEvent(new CustomEvent('gp3d:document-imported', { detail: payload }));
      return payload;
    };

    try {
      return await attemptImport(downloadPath, fallbackName);
    } catch (primaryErr) {
      if (!fallbackPreviewPath) throw primaryErr;
      this.appendLog(`STEP direct view failed (${primaryErr.message}); switching to cached STL preview…`);
      this.setStatus('Generating STL preview for STEP file…', false, { stage: 'PREVIEW', running: true, percent: 45, skipLog: true });
      return await attemptImport(fallbackPreviewPath, fallbackPreviewName || 'preview.stl');
    }
  }

  async createProject(name) {
    if (!String(name || '').trim()) throw new Error('Enter a project name.');
    this.setStatus(`Creating project "${name}"…`, false, { stage: 'PROJECT', running: true, indeterminate: true });
    await this.request('/project/create', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project_name: name })
    });
    this.activeCategory = 'Full_Assembly';
    await this.refresh();
    this.setStatus(`Created project "${name}".`, false, { stage: 'READY', percent: 100 });
  }

  _pollJob(jobId, label) {
    if (this.pollHandle) clearInterval(this.pollHandle);
    this.setLogOpen(true);
    this.pollHandle = setInterval(async () => {
      try {
        const job = await this.request(`/jobs/${encodeURIComponent(jobId)}`);
        const pct = Number(job.percent ?? 0);
        const isFailed = job.stage === 'FAILED';
        const isDone = job.stage === 'COMPLETE';
        const message = job.detail || job.error || `${label}…`;
        if (job.log_tail) this.setServerLogTail(job.log_tail);
        this.setStatus(
          isFailed ? (job.error || message) : message,
          isFailed,
          { stage: job.stage || 'RUNNING', running: !isDone && !isFailed, percent: pct, skipLog: true }
        );
        if (isDone || isFailed) {
          clearInterval(this.pollHandle);
          this.pollHandle = null;
          this._stopElapsedTimer(job.elapsed_s);
          if (isDone) await this.refresh();
          else this.setLogOpen(true);
        }
      } catch (error) {
        clearInterval(this.pollHandle);
        this.pollHandle = null;
        this._stopElapsedTimer();
        this.setStatus(error.message, true, { stage: 'FAILED', percent: 100 });
      }
    }, 1200);
  }
}

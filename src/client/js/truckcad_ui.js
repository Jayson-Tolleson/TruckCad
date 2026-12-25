/**
 * TruckCAD workspace shell for GeoParametric3D.
 * Project files and authoritative part metadata remain server-side; the existing
 * GeoParametric3D viewport remains the visualization surface.
 */
export class TruckCADUI {
  constructor(options = {}) {
    this.basePath = options.basePath || '';
    this.endpoint = `${this.basePath}/api/truckcad`;
    this.project = null;
    this.catalog = null;
    this.activeCategory = 'Drivetrain';
    this.statusNode = null;
    this.root = null;
    this.pollHandle = null;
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
      const fallback = raw && !payload ? raw.replace(/\s+/g, ' ').slice(0, 260) : '';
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
      .tc-btn{border:1px solid var(--border-panel);background:var(--bg-button);color:var(--text-main);border-radius:6px;padding:7px 10px;font-size:11px;cursor:pointer}.tc-btn:hover{background:var(--bg-button-hover)}.tc-btn.primary{background:var(--accent-color);border-color:var(--accent-color);color:white}.tc-btn:disabled{opacity:.4;cursor:not-allowed}
      .tc-close{font-size:22px;line-height:1;padding:3px 8px}.tc-body{display:grid;grid-template-columns:minmax(170px,230px) minmax(0,1fr);min-height:0;flex:1}
      .tc-side{border-right:1px solid var(--border-panel);padding:12px;overflow:auto;background:rgba(0,0,0,.10)}
      .tc-side-title,.tc-section-title{font-size:10px;text-transform:uppercase;letter-spacing:.08em;color:var(--text-muted);font-weight:700;margin:4px 0 10px}
      .tc-category{width:100%;display:flex;justify-content:space-between;gap:8px;text-align:left;border:1px solid transparent;background:transparent;color:var(--text-main);padding:9px 8px;border-radius:6px;cursor:pointer;font-size:11px;margin:2px 0}.tc-category:hover{background:var(--bg-button)}.tc-category.active{background:rgba(88,166,255,.15);border-color:var(--accent-color)}.tc-count{color:var(--text-muted);font-variant-numeric:tabular-nums}
      .tc-main{min-width:0;display:flex;flex-direction:column;overflow:hidden}.tc-toolbar{padding:12px 16px;border-bottom:1px solid var(--border-panel);display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}.tc-project-name{font-size:15px;font-weight:700}.tc-meta{font-size:10px;color:var(--text-muted);margin-top:3px}.tc-content{padding:14px 16px;overflow:auto;flex:1}
      .tc-empty{border:1px dashed var(--border-panel);border-radius:10px;padding:30px 18px;text-align:center;color:var(--text-muted);font-size:12px;max-width:620px;margin:32px auto}.tc-empty strong{display:block;color:var(--text-main);font-size:15px;margin-bottom:8px}
      .tc-card{border:1px solid var(--border-panel);border-radius:9px;padding:12px;margin-bottom:10px;background:rgba(0,0,0,.10)}.tc-card h3{font-size:12px;margin-bottom:6px}.tc-card p{font-size:10px;color:var(--text-muted);line-height:1.5}
      .tc-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-bottom:14px}.tc-metric{background:rgba(0,0,0,.12);border:1px solid var(--border-panel);border-radius:7px;padding:9px}.tc-metric b{font-size:17px;display:block;font-variant-numeric:tabular-nums}.tc-metric span{font-size:9px;color:var(--text-muted)}
      .tc-row{display:grid;grid-template-columns:minmax(120px,1.2fr) minmax(90px,.8fr) minmax(74px,.6fr) auto;align-items:center;gap:10px;padding:10px 8px;border-bottom:1px solid var(--border-panel);font-size:10px}.tc-row.head{color:var(--text-muted);font-weight:700;text-transform:uppercase;font-size:9px}.tc-part-name{min-width:0}.tc-part-name b{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11px}.tc-part-name small{color:var(--text-muted)}.tc-part-actions{display:flex;gap:5px;justify-content:flex-end;flex-wrap:wrap}.tc-mini{padding:5px 7px;font-size:9px}.tc-state{display:inline-block;border:1px solid var(--border-panel);border-radius:99px;padding:3px 6px;font-size:9px;color:var(--text-muted)}.tc-state.good{color:#10b981;border-color:#10b98166}.tc-state.warn{color:#f59e0b;border-color:#f59e0b66}
      .tc-status{font-size:10px;color:var(--text-muted);min-height:15px}.tc-status.error{color:#ef4444}.tc-input{background:var(--bg-button);border:1px solid var(--border-panel);color:var(--text-main);border-radius:6px;padding:8px;font-size:11px;min-width:0}.tc-select{max-width:180px}.tc-log{white-space:pre-wrap;overflow:auto;max-height:220px;background:#080c12;color:#b7d5ec;border-radius:7px;padding:10px;font:10px/1.5 monospace}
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
            <footer style="padding:8px 16px;border-top:1px solid var(--border-panel);display:flex;justify-content:space-between;gap:10px;align-items:center"><div id="tc-status" class="tc-status" role="status">Ready.</div><div class="tc-status">Length: mm · Source files preserved</div></footer>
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

  setStatus(message, isError = false) {
    const node = this.root?.querySelector('#tc-status');
    if (!node) return;
    node.textContent = message || '';
    node.classList.toggle('error', !!isError);
  }

  esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' }[ch]));
  }

  async refresh() {
    const data = await this.request('/catalog');
    this.catalog = data;
    this.project = data.active_project?.project || null;
    this._renderCategories(data.categories || []);
    this._renderCategorySelect(data.categories || []);
    this.renderContent(data.active_project || {});
  }

  _renderCategories(categories) {
    const node = this.root.querySelector('#tc-categories');
    node.innerHTML = categories.map((cat) => `
      <button type="button" class="tc-category ${this.activeCategory === cat.id ? 'active' : ''}" data-category="${this.esc(cat.id)}">
        <span>${this.esc(cat.label)}</span><span class="tc-count">${cat.part_count || 0}</span>
      </button>`).join('');
  }

  _renderCategorySelect(categories) {
    const select = this.root.querySelector('#tc-upload-category');
    const previous = select.value || this.activeCategory;
    select.innerHTML = categories.map((cat) => `<option value="${this.esc(cat.id)}">${this.esc(cat.label)}</option>`).join('');
    select.value = categories.some((cat) => cat.id === previous) ? previous : 'Drivetrain';
  }

  renderContent(snapshot = {}) {
    const project = snapshot.project || this.project;
    const content = this.root.querySelector('#tc-content');
    const name = this.root.querySelector('#tc-project-name');
    const meta = this.root.querySelector('#tc-project-meta');
    if (!project) {
      name.textContent = 'No project loaded';
      meta.textContent = 'Start with a new vehicle project or open a .truckcad archive.';
      content.innerHTML = `<div class="tc-empty"><strong>TruckCAD is ready for its first project</strong><p style="margin-bottom:14px">Your truck is organized into seven independent systems. Original STEP/mesh files stay preserved while CadQuery definitions and generated deliverables live alongside them.</p><div style="display:flex;gap:8px;justify-content:center;flex-wrap:wrap"><input class="tc-input" id="tc-new-name" placeholder="Project name (e.g. GM 4x4 Truck)" value="GM 4x4 Truck"><button class="tc-btn primary" data-action="create-project">Create project</button><button class="tc-btn" data-action="open-project">Open .truckcad</button></div></div>`;
      return;
    }
    this.project = project;
    const parts = project.parts || [];
    const activeParts = parts.filter((part) => part.category === this.activeCategory);
    const builds = project.builds || [];
    name.textContent = project.project_name || project.project_id;
    meta.textContent = `${parts.length} registered parts · ${builds.length} assembly builds · Project ID ${project.project_id} · Schema ${project.schema_version}`;
    const states = snapshot.state_counts || {};
    const received = states.RECEIVED || 0;
    const inspected = states.INSPECTED || 0;
    const optimized = states.OPTIMIZED || 0;
    const categoryName = (this.catalog?.categories || []).find((c) => c.id === this.activeCategory)?.label || this.activeCategory;
    const list = activeParts.length ? `
      <div class="tc-row head"><span>Component</span><span>Source</span><span>Workflow state</span><span>Actions</span></div>
      ${activeParts.map((part) => `
        <div class="tc-row">
          <div class="tc-part-name"><b title="${this.esc(part.name)}">${this.esc(part.name)}</b><small>${this.esc(part.part_id)} · ${this.esc(part.subcategory || categoryName)}</small></div>
          <div>${this.esc((part.source_extension || '').replace('.', '').toUpperCase())} · ${this._formatBytes(part.source_bytes)}</div>
          <div><span class="tc-state ${part.state === 'INSPECTED' || part.state === 'OPTIMIZED' ? 'good' : 'warn'}">${this.esc(part.state || 'RECEIVED')}</span></div>
          <div class="tc-part-actions">${['.step','.stp','.stl','.obj','.ply','.off','.dae','.glb','.gltf','.iges','.igs'].includes(part.source_extension) ? `<button class="tc-btn tc-mini" data-action="view-part" data-part="${this.esc(part.part_id)}">View</button>` : ''}<button class="tc-btn tc-mini" data-action="inspect-part" data-part="${this.esc(part.part_id)}">Inspect</button>${['.step','.stp'].includes(part.source_extension) ? `<button class="tc-btn tc-mini" data-action="optimize-part" data-part="${this.esc(part.part_id)}">Optimize</button>` : ''}</div>
        </div>`).join('')}` : `<div class="tc-empty"><strong>No ${this.esc(categoryName)} parts yet</strong>Add original STEP, STL, OBJ, GLB or other supported source files. Each file is registered with its hash and original path.</div>`;
    const buildRows = builds.slice(-3).reverse().map((build) => `<div class="tc-row"><div class="tc-part-name"><b>${this.esc(build.type || 'Assembly build')}</b><small>${this.esc(build.job_id || '')}</small></div><div>CadQuery</div><div><span class="tc-state good">${this.esc(build.status || 'COMPLETE')}</span></div><div class="tc-part-actions"><span class="tc-state">${this.esc(build.part_count || 0)} parts</span><button class="tc-btn tc-mini" data-action="view-build" data-job="${this.esc(build.job_id || '')}">View assembly</button></div></div>`).join('');
    content.innerHTML = `
      <div class="tc-grid"><div class="tc-metric"><b>${parts.length}</b><span>REGISTERED PARTS</span></div><div class="tc-metric"><b>${received}</b><span>RECEIVED</span></div><div class="tc-metric"><b>${inspected}</b><span>INSPECTED</span></div><div class="tc-metric"><b>${optimized}</b><span>OCCT OPTIMIZED</span></div></div>
      <div class="tc-section-title">${this.esc(categoryName)} · ${activeParts.length} components</div>
      ${list}
      ${buildRows ? `<div class="tc-section-title" style="margin-top:20px">Recent assembly builds</div>${buildRows}` : ''}
      <div class="tc-card" style="margin-top:18px"><h3>Reconstruction policy</h3><p>Inspection never modifies the source. STEP optimization performs conservative OpenCascade same-domain unification and rejects candidates that violate solid count, bounding-box, volume or validity invariants. It does not recover a faceted cylinder or invent missing design intent. Parametric CadQuery redraw remains an explicit engineering task and receives its own revision.</p></div>`;
  }

  _formatBytes(value) {
    const bytes = Number(value || 0);
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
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
      else if (action === 'new-project') {
        const name = window.prompt('TruckCAD project name:', 'GM 4x4 Truck');
        if (name === null) return;
        await this.createProject(name);
      } else if (action === 'create-project') {
        const name = this.root.querySelector('#tc-new-name')?.value || 'GM 4x4 Truck';
        await this.createProject(name);
      } else if (action === 'open-project') this.root.querySelector('#tc-project-input').click();
      else if (action === 'export-project') {
        const response = await fetch(`${this.endpoint}/project/export`);
        if (!response.ok) throw new Error(`Project export failed: HTTP ${response.status}`);
        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const anchor = document.createElement('a'); anchor.href = url;
        anchor.download = `${(this.project?.project_id || 'TruckCAD_Project')}.truckcad`;
        document.body.appendChild(anchor); anchor.click(); anchor.remove(); URL.revokeObjectURL(url);
        this.setStatus('TruckCAD project archive exported.');
      } else if (action === 'add-parts') {
        if (!this.project) throw new Error('Create or open a project before adding parts.');
        this.root.querySelector('#tc-file-input').click();
      } else if (action === 'view-part') {
        button.disabled = true;
        this.setStatus(`Loading ${button.dataset.part} into the GeoParametric3D viewport…`);
        await this._importIntoViewport(`/parts/${encodeURIComponent(button.dataset.part)}/file?variant=best`, `${button.dataset.part}.step`);
        this.setStatus(`${button.dataset.part} is now loaded in the GeoParametric3D viewport.`);
      } else if (action === 'view-build') {
        button.disabled = true;
        this.setStatus('Loading the HM290 + NP205 assembly into the GeoParametric3D viewport…');
        await this._importIntoViewport(`/builds/${encodeURIComponent(button.dataset.job)}/file`, `Drivetrain_${button.dataset.job}.step`);
        this.setStatus('HM290 + NP205 assembly loaded in the GeoParametric3D viewport.');
      } else if (action === 'inspect-part') {
        button.disabled = true; this.setStatus(`Inspecting ${button.dataset.part}…`);
        const data = await this.request(`/parts/${encodeURIComponent(button.dataset.part)}/inspect`, { method: 'POST' });
        this.setStatus(`Inspection complete: ${data.inspection.face_count ?? '—'} faces · ${data.inspection.solid_count ?? '—'} solids.`);
        await this.refresh(); this.activeCategory = data.part.category; this._renderCategories(this.catalog.categories); this.renderContent(this.catalog.active_project);
      } else if (action === 'optimize-part') {
        button.disabled = true; this.setStatus(`Conservatively optimizing ${button.dataset.part}…`);
        const data = await this.request(`/parts/${encodeURIComponent(button.dataset.part)}/optimize-step`, { method: 'POST' });
        const reduction = data.optimization.face_reduction ?? 0;
        const ratio = data.optimization.size_ratio;
        this.setStatus(`OCCT optimization complete. Face reduction: ${reduction}; output/source size: ${ratio == null ? 'n/a' : `${(ratio * 100).toFixed(1)}%`}.`);
        await this.refresh();
      } else if (action === 'build-drivetrain') {
        if (!this.project) throw new Error('Create or open a project before building the drivetrain.');
        const data = await this.request('/build/drivetrain', { method: 'POST' });
        this.setStatus(`Drivetrain build queued (${data.job_id}).`);
        this._pollBuild(data.job_id);
      }
    } catch (error) {
      this.setStatus(error.message || String(error), true);
    } finally {
      if (button) button.disabled = false;
    }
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
        this.setStatus(`Uploading ${target.files.length} source file(s)…`);
        const data = await this.request('/parts/upload', { method: 'POST', body: form });
        const imported = data.added?.length || 0;
        const failures = data.errors?.length || 0;
        this.activeCategory = form.get('category');
        this.setStatus(`Registered ${imported} source file(s)${failures ? `; ${failures} rejected` : ''}. Original files preserved.`);
        await this.refresh(); this._renderCategories(this.catalog.categories); this.renderContent(this.catalog.active_project);
      } catch (error) { this.setStatus(error.message || String(error), true); }
      finally { target.value = ''; }
    } else if (target.id === 'tc-project-input' && target.files?.length) {
      const file = target.files[0];
      try {
        if (!file.name.toLowerCase().endsWith('.truckcad')) {
          throw new Error('Choose a TruckCAD project archive ending in .truckcad.');
        }
        const form = new FormData();
        form.append('file', file, file.name);
        this.setStatus(`Uploading ${file.name} (${this._formatBytes(file.size)}) and opening project…`);
        const opened = await this.request('/project/open', { method: 'POST', body: form });
        this.activeCategory = 'Drivetrain';
        await this.refresh();
        const p = opened.project || this.project || {};
        const builds = Array.isArray(p.builds) ? p.builds : [];
        const partCount = Array.isArray(p.parts) ? p.parts.length : 0;
        const latestBuild = [...builds].reverse().find((item) =>
          item && item.status === 'COMPLETE' && item.main_step && item.job_id
        );
        if (latestBuild) {
          this.setStatus(`Opened ${p.project_name || file.name}. Loading its latest assembly into the viewport…`);
          try {
            await this._importIntoViewport(
              `/builds/${encodeURIComponent(latestBuild.job_id)}/file`,
              `${p.project_id || 'TruckCAD'}_${latestBuild.job_id}.step`
            );
            this.setStatus(`Opened ${p.project_name || file.name} and loaded ${latestBuild.type || 'the latest assembly'} into the viewport. ${partCount} individually registered parts.`);
          } catch (loadError) {
            this.setStatus(`Project opened, but its assembly preview could not be loaded: ${loadError.message}`, true);
          }
        } else {
          this.setStatus(`Opened ${p.project_name || file.name}: ${partCount} registered parts, no completed assembly build to preview yet.`);
        }
      } catch (error) {
        console.error('[TruckCAD] Project open failed:', error);
        this.setStatus(error.message || String(error), true);
      } finally { target.value = ''; }
    }
  }

  async _importIntoViewport(downloadPath, fallbackName) {
    const downloadResponse = await fetch(`${this.endpoint}${downloadPath}`);
    if (!downloadResponse.ok) {
      let message = `Could not read the component file (HTTP ${downloadResponse.status})`;
      try { const payload = await downloadResponse.json(); message = payload.error || message; } catch (_) {}
      throw new Error(message);
    }
    const blob = await downloadResponse.blob();
    const form = new FormData();
    form.append('file', new File([blob], fallbackName, { type: 'application/octet-stream' }));
    form.append('mode', 'import');
    const importResponse = await fetch(`${this.basePath}/api/importers/occt`, { method: 'POST', body: form });
    const payload = await importResponse.json();
    if (!importResponse.ok) throw new Error(payload.error || `Viewport import failed (HTTP ${importResponse.status})`);
    window.dispatchEvent(new CustomEvent('gp3d:document-imported', { detail: payload }));
    return payload;
  }

  async createProject(name) {
    if (!String(name || '').trim()) throw new Error('Enter a project name.');
    await this.request('/project/create', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project_name: name })
    });
    this.activeCategory = 'Drivetrain';
    await this.refresh();
    this.setStatus(`Created ${name}.`);
  }

  _pollBuild(jobId) {
    if (this.pollHandle) clearInterval(this.pollHandle);
    this.pollHandle = setInterval(async () => {
      try {
        const job = await this.request(`/jobs/${encodeURIComponent(jobId)}`);
        this.setStatus(`${job.stage}: ${job.detail || job.error || ''}`, job.stage === 'FAILED');
        if (job.stage === 'COMPLETE' || job.stage === 'FAILED') {
          clearInterval(this.pollHandle); this.pollHandle = null;
          if (job.stage === 'COMPLETE') await this.refresh();
          if (job.log_tail) {
            const content = this.root.querySelector('#tc-content');
            const log = document.createElement('details');
            log.className = 'tc-card';
            log.innerHTML = '<summary style="cursor:pointer;font-size:11px">Drivetrain build log</summary><pre class="tc-log"></pre>';
            log.querySelector('pre').textContent = job.log_tail;
            content.appendChild(log);
          }
        }
      } catch (error) {
        clearInterval(this.pollHandle); this.pollHandle = null;
        this.setStatus(error.message, true);
      }
    }, 2500);
  }
}

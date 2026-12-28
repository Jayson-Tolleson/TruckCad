import { BreadboardLab } from './breadboard_lab.js';
import { PCBWorkbench } from './pcb_workbench.js';

/**
 * TruckCAD E-Workbench — general-purpose electrical design and simulation UI.
 * The electrical network is server-authoritative. 3D harness rendering and
 * transient/AC simulation are deliberately separate follow-on capabilities.
 */
class ElectricalWorkbenchUI {
  constructor() {
    this.basePath = window.location.pathname.endsWith('/')
      ? window.location.pathname.slice(0, -1)
      : window.location.pathname.replace(/\/index\.html$/, '');
    this.endpoint = `${this.basePath}/api/electrical`;
    this.paneView = window.gp3dContextualPaneHost?.acquire('electrical', { title: 'ELECTRICAL WORKBENCH' }) || null;
    this.pane = this.paneView ? this.paneView.element : document.getElementById('action-pane-container');
    this.model = null;
    this.catalog = null;
    this.mode = 'overview';
    this.lastReading = null;
    this.breadboardLab = new BreadboardLab();
    this.pcbWorkbench = new PCBWorkbench();
    this.workspaceEl = null;
    this.workspaceMode = null;
    this._onWorkspaceKey = (event) => { if (event.key === 'Escape' && this.workspaceEl?.isConnected) this._closeWorkspace(); };
    window.addEventListener('keydown', this._onWorkspaceKey);
    this._injectStyles();
    this._attachToolbar();

    // Keep Electrical mounted when the main GeoParametric3D
    // ToolbarUI rebuilds #top-ribbon and clears its children.
    const ribbon = document.getElementById('top-ribbon');
    if (ribbon && typeof MutationObserver !== 'undefined') {
      this._toolbarObserver = new MutationObserver(() => {
        if (!ribbon.querySelector('#ew-toolbar-group')) {
          this._attachToolbar();
        }
      });
      this._toolbarObserver.observe(ribbon, { childList: true });
    }

    this.refresh().catch((e) => this._status(e.message, true));
  }

  _injectStyles() {
    const style = document.createElement('style');
    style.textContent = `
      .ew-panel{color:var(--text-main);font-size:11px;display:flex;flex-direction:column;gap:9px;max-height:calc(100vh - 240px);overflow:auto;padding:2px}
      .ew-head{display:flex;align-items:center;justify-content:space-between;gap:8px;border-bottom:1px solid var(--border-panel);padding:3px 0 7px}
      .ew-title{font-size:12px;font-weight:800;letter-spacing:.04em;color:var(--accent-color)}
      .ew-muted{color:var(--text-muted);font-size:10px;line-height:1.45}
      .ew-grid{display:grid;grid-template-columns:1fr 1fr;gap:6px}
      .ew-grid.three{grid-template-columns:repeat(3,minmax(0,1fr))}
      .ew-btn{border:1px solid var(--border-panel);border-radius:5px;background:var(--bg-button);color:var(--text-main);padding:6px 7px;cursor:pointer;font-size:10px}
      .ew-btn:hover{background:var(--bg-button-hover)}.ew-btn.primary{background:var(--accent-color);color:white;border-color:var(--accent-color)}
      .ew-field{display:flex;flex-direction:column;gap:3px}.ew-field label{font-size:10px;color:var(--text-muted)}
      .ew-field input,.ew-field select{width:100%;background:var(--bg-button);border:1px solid var(--border-panel);color:var(--text-main);border-radius:4px;padding:6px;font-size:11px;min-width:0}
      .ew-row{display:grid;grid-template-columns:1fr 1fr;gap:6px}.ew-section{border:1px solid var(--border-panel);border-radius:6px;padding:8px;display:flex;flex-direction:column;gap:7px}
      .ew-section h4{font-size:10px;text-transform:uppercase;letter-spacing:.06em;color:var(--text-muted)}
      .ew-meter{background:#17212b;border:1px solid #64748b;border-radius:8px;padding:10px;display:flex;flex-direction:column;gap:8px}
      .ew-lcd{background:#c6d3b2;color:#17251b;border-radius:5px;padding:9px;font-family:ui-monospace,monospace}
      .ew-reading{font-size:25px;font-weight:800;letter-spacing:.02em;overflow-wrap:anywhere}
      .ew-meter button{background:#344453;color:#f8fafc;border:1px solid #52616d;border-radius:4px;padding:6px 2px;font-size:9px;cursor:pointer}
      .ew-meter button.active{background:#0e7490;border-color:#67e8f9}
      .ew-probes{display:grid;grid-template-columns:1fr 1fr;gap:6px}.ew-probes .red{border-color:#ef4444}.ew-probes .black{border-color:#94a3b8}
      .ew-table{width:100%;border-collapse:collapse;font-size:10px}.ew-table td,.ew-table th{padding:5px 3px;border-bottom:1px solid var(--border-panel);text-align:left}
      .ew-warning{border-left:3px solid #f59e0b;padding:6px 7px;background:rgba(245,158,11,.08);font-size:10px;line-height:1.4}
      #ew-workspace-shell{position:fixed;top:calc(var(--ribbon-height) + 8px);left:12px;right:12px;bottom:12px;z-index:38;display:flex;flex-direction:column;min-width:0;min-height:0;background:var(--bg-panel);color:var(--text-main);border:1px solid var(--border-panel);border-radius:10px;box-shadow:0 16px 48px rgba(0,0,0,.55);backdrop-filter:blur(14px);overflow:hidden}
      #ew-workspace-header{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:10px 14px;border-bottom:1px solid var(--border-panel);background:rgba(0,0,0,.16);flex:0 0 auto}
      #ew-workspace-header strong{font-size:12px;letter-spacing:.05em;color:var(--accent-color)}
      #ew-workspace-header button{background:var(--bg-button);border:1px solid var(--border-panel);color:var(--text-main);border-radius:5px;padding:6px 10px;font-size:10px;cursor:pointer}
      #ew-workspace-content{padding:10px;overflow:auto;min-height:0;flex:1}
      @media(max-width:700px){.ew-grid.three{grid-template-columns:repeat(2,minmax(0,1fr))}#ew-workspace-shell{left:4px;right:4px;bottom:4px}}
    `;
    document.head.appendChild(style);
  }

  _attachToolbar() {
    const ribbon = document.getElementById('top-ribbon');
    if (!ribbon || ribbon.querySelector('[data-ew-merged="1"]')) return;
    // Consolidate every electrical, wiring, and PCB entry into ONE canonical Electrical toolbar.
    let group = Array.from(ribbon.querySelectorAll('.tool-group')).find((g) => {
      const txt = (g.querySelector('.group-label')?.textContent || '').trim().toLowerCase();
      return txt === 'electrical' || txt === 'wiring & electrical';
    });
    if (!group) {
      const row = ribbon.querySelector('.ribbon-row-3') || ribbon.querySelector('.ribbon-row-1') || ribbon.querySelector('.ribbon-row') || ribbon;
      group = document.createElement('div');
      group.className = 'tool-group';
      const label = document.createElement('span');
      label.className = 'group-label';
      label.innerHTML = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" style="vertical-align:-2px;margin-right:3px"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>Electrical';
      group.appendChild(label);
      row.appendChild(group);
    } else {
      const label = group.querySelector('.group-label');
      if (label && /wiring\s*&\s*electrical/i.test(label.textContent || '')) {
        label.innerHTML = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" style="vertical-align:-2px;margin-right:3px"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>Electrical';
      }
    }
    group.id = group.id || 'ew-toolbar-group';
    group.dataset.ewMerged = '1';
    const hasCanonicalWire = !!group.querySelector('#btn-wire-draw, [data-command="WIRE_CREATE"]');
    const tools = [
      ['zap','Source','source'],
      ...(!hasCanonicalWire ? [['cable','Wire','wire']] : []),
      ['plug-zap','Ground','ground'],
      ['circuit-board','Parts','catalog'],
      ['gauge','Multimeter','meter'],
      ['battery-full','EV Pack','battery'],
      ['activity','Analyze','analyze'],
      ['layout-grid','Breadboard','breadboard'],
      ['cpu','PCB Lab','pcb'],
    ];
    for (const [icon,text,mode] of tools) {
      if (group.querySelector(`[data-ew-mode="${mode}"]`)) continue;
      const b=document.createElement('button');
      b.type='button';
      b.className='tool-btn';
      b.dataset.ewMode=mode;
      b.dataset.behavior='modal';
      b.innerHTML=`<i data-lucide="${icon}" class="tool-icon"></i><span class="tool-text">${text}</span>`;
      b.addEventListener('click',()=>this.open(mode));
      group.appendChild(b);
    }
    if (window.lucide?.createIcons) window.lucide.createIcons();
  }

  async request(path, body) {
    const response = await fetch(`${this.endpoint}${path}`, {
      method: body === undefined ? 'GET' : 'POST',
      headers: {'Content-Type':'application/json','Accept':'application/json'},
      ...(body === undefined ? {} : {body:JSON.stringify(body)})
    });
    const data = await response.json().catch(()=>({error:`HTTP ${response.status}`}));
    if (!response.ok || data.status === 'error') throw new Error(data.error || `HTTP ${response.status}`);
    return data;
  }

  async refresh() {
    const [model,catalog] = await Promise.all([this.request('/model'),this.request('/catalog')]);
    this.model=model; this.catalog=catalog;
    if (this.mode !== 'overview') this.render(this.mode);
  }

  open(mode='overview') {
    this.mode=mode;
    this.paneView?.activate({ title: 'ELECTRICAL WORKBENCH', subtitle: this._modeLabel(mode), stateLabel: 'Active', level: 'active' });
    const _isTall = ['meter', 'battery', 'analyze', 'source', 'catalog'].includes(mode);
    document.getElementById('right-drawer')?.classList.toggle('gp3d-pane-tall', _isTall);
    document.getElementById('action-pane-container')?.classList.toggle('cp-host-tall', _isTall);
    if (mode === 'breadboard' || mode === 'pcb') {
      const title = mode === 'pcb' ? 'PCB DESIGN & MANUFACTURING' : 'BREADBOARD & DIGITAL ELECTRONICS LAB';
      this.pane.innerHTML = `<div class="ew-panel"><div class="ew-section"><h4>${title}</h4><div class="ew-muted">The dedicated workbench is open in the main workspace. This shared Tool Operations pane remains available for contextual status and controls.</div></div></div>`;
      this._openWorkspace(mode);
      return;
    }
    this._closeWorkspace();
    if (!this.pane) return;
    this.refresh().then(()=>this.render(mode)).catch(e=>this._status(e.message,true));
  }

  _openWorkspace(mode) {
    const isBoard = mode === 'pcb';
    if (!this.workspaceEl || !this.workspaceEl.isConnected) {
      this.workspaceEl = document.createElement('section');
      this.workspaceEl.id = 'ew-workspace-shell';
      document.body.appendChild(this.workspaceEl);
    }
    this.workspaceMode = mode;
    this.workspaceEl.innerHTML = `
      <header id="ew-workspace-header">
        <strong>${isBoard ? 'PCB DESIGN & MANUFACTURING' : 'BREADBOARD & DIGITAL ELECTRONICS LAB'}</strong>
        <div style="display:flex;gap:6px;align-items:center">
          <button type="button" data-ew-workspace-overview>Electrical overview</button>
          <button type="button" data-ew-workspace-close>Close ×</button>
        </div>
      </header>
      <div id="ew-workspace-content"><div id="ew-workspace-root"></div></div>`;
    this.workspaceEl.querySelector('[data-ew-workspace-close]').addEventListener('click',()=>this._closeWorkspace());
    this.workspaceEl.querySelector('[data-ew-workspace-overview]').addEventListener('click',()=>this.open('overview'));
    const mount=this.workspaceEl.querySelector('#ew-workspace-root');
    if(isBoard)this.pcbWorkbench.mount(mount);else this.breadboardLab.mount(mount);
  }

  _closeWorkspace() {
    if(this.workspaceEl?.isConnected)this.workspaceEl.remove();
    this.workspaceEl=null;this.workspaceMode=null;
    if(this.mode==='breadboard'||this.mode==='pcb')this.mode='overview';
  }

  _modeLabel(mode) {
    const labels = { overview: 'Overview', source: 'Power source', ground: 'Ground & reference', wire: 'Wire & cable', load: 'Electrical load', catalog: 'Parts library', battery: 'EV battery design', meter: 'Digital multimeter', analyze: 'DC circuit analysis', breadboard: 'Breadboard lab', pcb: 'PCB design' };
    return labels[mode] || String(mode || 'Electrical');
  }

  _status(message, error=false) {
    this.paneView?.setStatus?.(message, error ? 'error' : 'active');
    const el=this.pane?.querySelector('[data-ew-status]');
    if(el){el.textContent=message;el.style.color=error?'#f87171':'var(--text-muted)';}
    else console[error?'error':'info']('[E-Workbench]',message);
  }

  _nodes() { return this.model?.nodes || []; }
  _nodeOptions(selected) { return this._nodes().map(n=>`<option value="${this._esc(n.id)}" ${n.id===selected?'selected':''}>${this._esc(n.name)} · ${this._esc(n.id)}</option>`).join(''); }
  _esc(value) { return String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
  _panel(title, body) {
    this.paneView?.activate({ title: 'ELECTRICAL WORKBENCH', subtitle: title.replace(/\s*[·—-]\s*/g, ' ').trim(), stateLabel: 'Active', level: 'active' });
    this.pane.innerHTML=`<div class="ew-panel"><div class="ew-head"><span class="ew-title">${title}</span><button class="ew-btn" data-ew-action="overview">Overview</button></div>${body}<div class="ew-muted" data-ew-status role="status">Ready.</div></div>`;
    this.pane.querySelectorAll('[data-ew-action]').forEach(b=>b.addEventListener('click',()=>this.open(b.dataset.ewAction)));
    this.pane.querySelectorAll('[data-ew-submit]').forEach(b=>b.addEventListener('click',()=>this._submit(b.dataset.ewSubmit)));
    this.pane.querySelectorAll('[data-ew-domain]').forEach(b=>b.addEventListener('click',()=>this._setDomain(b.dataset.ewDomain)));
    this.pane.querySelectorAll('[data-ew-part]').forEach(b=>b.addEventListener('click',()=>this._addCatalogPart(b.dataset.ewPart)));
  }

  render(mode) {
    if(!this.pane || !this.model) return;
    const m=this.model;
    if(mode==='breadboard' || mode==='pcb') return this._openWorkspace(mode);
    if(mode==='overview') return this._panel('E-WORKBENCH · GENERAL ELECTRICAL', `
      <div class="ew-section"><h4>Engineering domains</h4><div class="ew-grid">
        ${['Automotive','EV & Battery','Residential AC','Industrial Controls','Renewable Energy','Power Electronics'].map(x=>`<button class="ew-btn" data-ew-domain="${x}">${x}</button>`).join('')}
      </div></div>
      <div class="ew-grid three"><button class="ew-btn" data-ew-action="source">Add source</button><button class="ew-btn" data-ew-action="wire">Add wire</button><button class="ew-btn" data-ew-action="catalog">Parts catalog</button><button class="ew-btn" data-ew-action="load">Add load</button><button class="ew-btn" data-ew-action="meter">Multimeter</button><button class="ew-btn" data-ew-action="battery">EV battery pack</button><button class="ew-btn" data-ew-action="analyze">DC analysis</button><button class="ew-btn" data-ew-action="breadboard">Graphical breadboard</button><button class="ew-btn" data-ew-action="pcb">PCB / Gerber</button></div>
      <div class="ew-section"><h4>Network inventory</h4><table class="ew-table"><tr><td>Nodes</td><td>${m.nodes.length}</td></tr><tr><td>Components</td><td>${m.components.length}</td></tr><tr><td>Wires</td><td>${m.wires.length}</td></tr><tr><td>Battery packs</td><td>${m.battery_packs.length}</td></tr><tr><td>Analysis</td><td>${this._esc(m.analysis.status)}</td></tr></table></div>
      <div class="ew-warning">Simulation currently supports linear DC nodal analysis. AC/transient, nonlinear devices, thermal coupling, physical hardware I/O and 3D harness routing are staged capabilities, not yet active solvers.</div>
    `);
    if(mode==='source') return this._panel('POWER SOURCE', `
      <div class="ew-section"><h4>Source configuration</h4>
        <div class="ew-field"><label>Source type</label><select id="ew-source-kind"><option value="dc_supply">DC supply</option><option value="battery">Battery equivalent</option><option value="ac_supply">AC supply (catalog model)</option><option value="solar_pv">Solar PV source (catalog model)</option></select></div>
        <div class="ew-field"><label>Positive terminal node</label><select id="ew-source-node">${this._nodeOptions(m.nodes.find(n=>!n.ground)?.id||'')}</select></div>
        <div class="ew-row"><div class="ew-field"><label>Voltage (V)</label><input id="ew-source-v" type="number" min="0" step="0.1" value="12"></div><div class="ew-field"><label>Frequency (Hz)</label><input id="ew-source-hz" type="number" min="0" step="0.1" value="60"></div></div><div class="ew-field"><label>Internal resistance (Ω)</label><input id="ew-source-r" type="number" min="0.0001" step="0.001" value="0.02"></div></div>
        <button class="ew-btn primary" data-ew-submit="source">Add source</button>
      </div><div class="ew-section"><h4>Create node</h4><div class="ew-field"><label>Node name</label><input id="ew-node-name" value="Supply positive"></div><button class="ew-btn" data-ew-submit="node">Create node</button></div>
      <div class="ew-section"><h4>Resistive load</h4>
        <div class="ew-field"><label>Load connection node</label><select id="ew-load-node">${this._nodeOptions(m.nodes.find(n=>!n.ground)?.id||'')}</select></div>
        <div class="ew-field"><label>Load resistance (Ω)</label><input id="ew-load-r" type="number" min="0.001" step="0.1" value="12"></div>
        <button class="ew-btn" data-ew-submit="resistor">Add resistive load to ground</button>
      </div>
      <div class="ew-muted">DC sources can be solved in the current solver. AC, PV and inverter models are catalog entries until their dedicated solvers are implemented.</div>
    `);
    if(mode==='ground') return this._panel('GROUND & REFERENCE', `
      <div class="ew-section"><h4>Ground references</h4>${m.nodes.filter(n=>n.ground).map(n=>`<div>${this._esc(n.name)} · ${this._esc(n.id)}</div>`).join('')}
      <div class="ew-field"><label>New ground node name</label><input id="ew-ground-name" value="Chassis ground"></div><button class="ew-btn primary" data-ew-submit="ground">Add ground node</button></div>
      <div class="ew-muted">Ground is an electrical reference node. Chassis bonding and protective-earth networks should be modeled explicitly; a ground symbol alone does not validate safety.</div>
    `);
    if(mode==='wire') return this._panel('WIRE & CABLE EDITOR', `
      <div class="ew-section"><h4>Wire definition</h4>
        <div class="ew-field"><label>From node</label><select id="ew-wire-from">${this._nodeOptions(m.nodes[1]?.id||'GND')}</select></div>
        <div class="ew-field"><label>To node</label><select id="ew-wire-to">${this._nodeOptions('GND')}</select></div>
        <div class="ew-row"><div class="ew-field"><label>Gauge (AWG)</label><select id="ew-wire-gauge">${[4,6,8,10,12,14,16,18,20,22,24].map(x=>`<option ${x===12?'selected':''}>${x}</option>`).join('')}</select></div><div class="ew-field"><label>Wire family</label><select id="ew-wire-type">${Object.keys(this.catalog.wire_types).map(x=>`<option ${x==='GXL'?'selected':''}>${x}</option>`).join('')}</select></div></div>
        <div class="ew-row"><div class="ew-field"><label>Length (m)</label><input id="ew-wire-length" type="number" min="0.001" step="0.1" value="1"></div><div class="ew-field"><label>Color</label><select id="ew-wire-color">${['red','black','yellow','blue','green','white','orange','violet','brown','gray'].map(x=>`<option>${x}</option>`).join('')}</select></div></div>
        <div class="ew-field"><label>Circuit ID</label><input id="ew-wire-circuit" placeholder="e.g. B+_001"></div>
        <button class="ew-btn primary" data-ew-submit="wire">Add wire to network</button>
      </div><div class="ew-muted">AWG resistance is an approximate copper reference at 20 °C. Ampacity is not inferred: installation temperature, bundling, insulation, length, terminals and applicable standards must be considered.</div>
    `);
    if(mode==='load') return this._panel('ELECTRICAL LOAD', `<div class="ew-section"><h4>Resistive load</h4><div class="ew-field"><label>Connection node</label><select id="ew-load-node">${this._nodeOptions(m.nodes[1]?.id||'GND')}</select></div><div class="ew-field"><label>Resistance (Ω)</label><input id="ew-load-r" type="number" min="0.001" value="12"></div><button class="ew-btn primary" data-ew-submit="resistor">Add resistor to ground</button></div>`);
    if(mode==='catalog') return this._renderDistributors();
    if(mode==='meter') return this._renderMeter();
    if(mode==='battery') return this._panel('EV PRISMATIC BATTERY DESIGN', `
      <div class="ew-section"><h4>Cell & pack configuration</h4>
        <div class="ew-field"><label>Cell chemistry</label><select id="ew-chemistry">${Object.entries(this.catalog.battery_chemistries).map(([k,v])=>`<option value="${k}" ${k==='LFP'?'selected':''}>${k} · ${this._esc(v.label)}</option>`).join('')}</select></div>
        <div class="ew-row"><div class="ew-field"><label>Series cells (S)</label><input id="ew-series" type="number" min="1" max="400" value="16"></div><div class="ew-field"><label>Parallel cells (P)</label><input id="ew-parallel" type="number" min="1" max="100" value="2"></div></div>
        <div class="ew-row"><div class="ew-field"><label>Cell capacity (Ah)</label><input id="ew-capacity" type="number" min="0.1" value="105"></div><div class="ew-field"><label>Cell DC resistance (mΩ)</label><input id="ew-cell-r" type="number" min="0" step="0.1" value="0.5"></div></div>
        <div class="ew-field"><label>Manufacturer / cell model</label><input id="ew-cell-model" value="generic prismatic" placeholder="Manufacturer model / datasheet ID"></div>
        <div class="ew-field"><label>Cell part number</label><input id="ew-cell-part" placeholder="Exact manufacturer part number"></div>
        <button class="ew-btn primary" data-ew-submit="battery">Create battery pack model</button>
      </div>
      <div class="ew-section"><h4>Pack inventory</h4>${m.battery_packs.length ? `<table class="ew-table">${m.battery_packs.map(p=>`<tr><td>${this._esc(p.name)}</td><td>${p.series}S${p.parallel}P</td><td>${p.nominal_voltage_v.toFixed(1)} V</td><td>${p.nominal_energy_kwh.toFixed(2)} kWh</td><td>${this._esc(p.bms.contactor_state)}</td></tr>`).join('')}</table><div class="ew-field"><label>Pack BMS controls (simulation)</label><select id="ew-bms-pack">${m.battery_packs.map(p=>`<option value="${p.id}">${this._esc(p.name)} · ${p.id}</option>`).join('')}</select></div><div class="ew-row"><div class="ew-field"><label>HV interlock</label><select id="ew-bms-hvil"><option value="open">Open</option><option value="closed">Closed</option></select></div><div class="ew-field"><label>Precharge</label><select id="ew-bms-precharge"><option value="inactive">Inactive</option><option value="active">Active</option><option value="complete">Complete</option><option value="faulted">Faulted</option></select></div></div><div class="ew-field"><label>Main contactor</label><select id="ew-bms-contactor"><option value="open">Open</option><option value="closed">Closed</option></select></div><button class="ew-btn" data-ew-submit="bms">Apply simulated BMS state</button>` : '<span class="ew-muted">No pack models created yet.</span>'}</div>
      <div class="ew-warning">Prismatic cell values are generic engineering placeholders until replaced by the exact cell datasheet. This model does not yet validate thermal runaway, fault propagation, pack venting, cooling, contactor coordination, isolation or regulatory compliance. The BMS contactors default open.</div>
    `);
    if(mode==='analyze') return this._renderAnalysis();
  }


  _renderDistributors() {
    const vendors = [
      { id: 'all', label: 'All Local', url: '' },
      { id: 'Grainger', label: 'Grainger', url: 'https://www.grainger.com/search?searchQuery=' },
      { id: 'McMaster-Carr', label: 'McMaster-Carr', url: 'https://www.mcmaster.com/' },
      { id: 'LCSC', label: 'LCSC', url: 'https://www.lcsc.com/search?q=' },
      { id: 'DigiKey', label: 'DigiKey', url: 'https://www.digikey.com/en/products/result?keywords=' },
      { id: 'Mouser', label: 'Mouser', url: 'https://www.mouser.com/c/?q=' },
    ];
    this._activeVendor = this._activeVendor || 'all';
    this._partQuery = this._partQuery || '';
    const active = vendors.find(v => v.id === this._activeVendor) || vendors[0];
    const searchUrl = active.url ? `${active.url}${encodeURIComponent(this._partQuery || '')}` : '';

    this._panel('PARTS & DISTRIBUTOR BROWSER', `
      <div class="ew-section">
        <h4>Distributors</h4>
        <div class="ew-grid three">
          ${vendors.map(v => `<button type="button" class="ew-btn ${this._activeVendor === v.id ? 'primary' : ''}" data-dist-tab="${this._esc(v.id)}">${this._esc(v.label)}</button>`).join('')}
        </div>
        <div class="ew-row" style="margin-top:6px;">
          <input id="ew-dist-q" placeholder="Search MPN, SKU, or part..." value="${this._esc(this._partQuery)}" style="flex:1;">
          <button type="button" class="ew-btn primary" id="ew-dist-search">Search</button>
        </div>
        ${searchUrl ? `<div style="margin-top:6px;"><a class="ew-btn" style="display:block;text-align:center;text-decoration:none;" href="${this._esc(searchUrl)}" target="_blank" rel="noopener noreferrer">Open ${this._esc(active.label)} in new tab ↗</a></div>` : ''}
      </div>
      <div class="ew-section">
        <h4>Local Catalog Results (${this._esc(active.label)})</h4>
        <div id="ew-dist-results" class="ew-muted">Loading…</div>
      </div>
      <div class="ew-section">
        <h4>Import CSV / BOM (${this._esc(active.id === 'all' ? 'CSV' : active.label)})</h4>
        <textarea id="ew-dist-csv" rows="3" placeholder="SKU,MPN,Manufacturer,Description,Domain,Length_mm,Width_mm,Height_mm" style="width:100%;font-size:10px;background:#0f172a;color:#e2e8f0;border:1px solid #334155;border-radius:4px;padding:4px;"></textarea>
        <button type="button" class="ew-btn primary" id="ew-dist-import" style="margin-top:4px;width:100%;">Import CSV to Catalog</button>
      </div>
      ${Object.entries(this.catalog?.components || {}).map(([group,items])=>`<div class="ew-section"><h4>${this._esc(group)}</h4><div class="ew-grid">${items.map(item=>`<button class="ew-btn" data-ew-part="${this._esc(item)}">${this._esc(item.replaceAll('_',' '))}</button>`).join('')}</div></div>`).join('')}
    `);

    const basePath = window.location.pathname.startsWith('/cad') ? '/cad' : '';
    const loadResults = async () => {
      const box = this.pane.querySelector('#ew-dist-results');
      if (!box) return;
      try {
        const params = new URLSearchParams();
        if (this._activeVendor && this._activeVendor !== 'all') params.set('vendor', this._activeVendor);
        if (this._partQuery) params.set('q', this._partQuery);
        const resp = await fetch(`${basePath}/api/parts/search?${params.toString()}`);
        const data = await resp.json();
        const items = data.parts || [];
        if (!items.length) {
          box.innerHTML = '<span class="ew-muted">No local matches yet. Open the distributor tab above or paste CSV rows to import.</span>';
          return;
        }
        box.innerHTML = items.map(it => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid rgba(148,163,184,0.18);font-size:10px;">
            <div style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">
              <b>${this._esc(it.name)}</b><br>
              <span class="ew-muted">${this._esc(it.provenance?.vendor || '')} · ${this._esc(it.manufacturer_part_number || '')} · ${this._esc(it.domain || '')}</span>
            </div>
            <button type="button" class="ew-btn primary" data-spawn-part="${this._esc(it.part_id)}" style="flex:0 0 auto;padding:3px 6px;">Spawn 3D</button>
          </div>
        `).join('');
        box.querySelectorAll('[data-spawn-part]').forEach(btn => {
          btn.addEventListener('click', async () => {
            try {
              const sr = await fetch(`${basePath}/api/parts/spawn`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ part_id: btn.dataset.spawnPart }),
              });
              const sd = await sr.json();
              if (!sr.ok || sd.status === 'error') throw new Error(sd.error || `HTTP ${sr.status}`);
              window.dispatchEvent(new CustomEvent('gp3d:sync-document', { detail: sd }));
              this._status(sd.message || 'Spawned part into 3D DAG.', false);
            } catch (err) {
              this._status(`Spawn failed: ${err.message}`, true);
            }
          });
        });
      } catch (err) {
        box.innerHTML = `<span class="ew-muted">Catalog API unavailable: ${this._esc(err.message)}</span>`;
      }
    };

    this.pane.querySelectorAll('[data-dist-tab]').forEach(b => {
      b.addEventListener('click', () => {
        this._activeVendor = b.dataset.distTab;
        this._renderDistributors();
      });
    });
    const qInput = this.pane.querySelector('#ew-dist-q');
    const qBtn = this.pane.querySelector('#ew-dist-search');
    const runSearch = () => {
      this._partQuery = (qInput?.value || '').trim();
      this._renderDistributors();
    };
    if (qBtn) qBtn.addEventListener('click', runSearch);
    if (qInput) qInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') runSearch(); });
    const impBtn = this.pane.querySelector('#ew-dist-import');
    if (impBtn) {
      impBtn.addEventListener('click', async () => {
        const csvText = this.pane.querySelector('#ew-dist-csv')?.value || '';
        try {
          const ir = await fetch(`${basePath}/api/parts/import_csv`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              csv_text: csvText,
              vendor: this._activeVendor === 'all' ? 'CSV' : this._activeVendor,
              domain: 'general',
            }),
          });
          const idata = await ir.json();
          if (!ir.ok || idata.status === 'error') throw new Error(idata.error || `HTTP ${ir.status}`);
          this._status(`Imported ${idata.imported}, updated ${idata.updated} (total ${idata.total}).`, false);
          loadResults();
        } catch (err) {
          this._status(`CSV import failed: ${err.message}`, true);
        }
      });
    }
    loadResults();
  }

  _renderMeter() {
    const reading=this.lastReading;
    this._panel('ADVANCED DIGITAL MULTIMETER', `
      <div class="ew-meter"><div class="ew-head"><b style="color:#facc15">TRUCKCAD DMM · SIM</b><span style="font-size:9px;color:#a7f3d0">MODEL LINK</span></div>
        <div class="ew-lcd"><div style="font-size:9px;font-weight:700">${reading?this._esc(reading.mode):'SELECT FUNCTION'}</div><div class="ew-reading">${reading?this._esc(reading.value):'— — —'}</div><div style="font-size:11px">${reading?this._esc(reading.unit):'NO READING'}</div></div>
        <div class="ew-grid three">${['V_DC','V_AC','A_DC','A_AC','OHM','HZ','DUTY','CONTINUITY','CAP'].map(x=>`<button data-ew-meter-mode="${x}" class="${reading?.mode===x?'active':''}">${x.replace('_',' ')}</button>`).join('')}</div>
        <div class="ew-field"><label>Current branch (for A DC)</label><select id="ew-branch-id"><option value="">Select solved branch</option>${Object.keys(this.model.analysis?.branch_currents||{}).map(id=>`<option>${this._esc(id)}</option>`).join('')}</select></div>
        <div class="ew-probes"><div class="ew-field"><label style="color:#fca5a5">RED PROBE</label><select id="ew-red-node">${this._nodeOptions(this._nodes().find(n=>!n.ground)?.id||'GND')}</select></div><div class="ew-field"><label>BLACK COM</label><select id="ew-black-node">${this._nodeOptions('GND')}</select></div></div>
        <button class="ew-btn primary" data-ew-submit="measure">MEASURE</button>
        <div class="ew-grid"><button class="ew-btn" data-ew-submit="analyze">RUN DC ANALYSIS</button><button class="ew-btn" data-ew-submit="hold">HOLD ${reading?.hold?'ON':'OFF'}</button></div>
      </div>
      <div class="ew-section"><h4>Meter functions</h4><div class="ew-muted">True RMS, autorange, min/max, relative, diode test, capacitance, temperature and waveform capture are planned instrument capabilities. Current readings are simulation-derived only where the corresponding solver exists.</div></div>
      <div class="ew-warning">AC voltage/current, resistance injection, continuity, duty cycle and frequency acquisition are not yet solved by the current DC engine. They will report unavailable rather than fabricate readings.</div>
    `);
    this.pane.querySelectorAll('[data-ew-meter-mode]').forEach(b=>b.addEventListener('click',()=>{this.meterMode=b.dataset.ewMeterMode;this._renderMeter();}));
  }

  _renderAnalysis() {
    const a=this.model.analysis||{};
    this._panel('CIRCUIT ANALYSIS · DC', `
      <div class="ew-section"><h4>Solver status</h4><b>${this._esc(a.status||'not_run')}</b><button class="ew-btn primary" data-ew-submit="analyze">Solve linear DC network</button>
      ${a.node_voltages?`<table class="ew-table">${Object.entries(a.node_voltages).map(([n,v])=>`<tr><td>${this._esc(n)}</td><td>${Number(v).toFixed(6)} V</td></tr>`).join('')}</table>`:''}</div>
      ${a.limitations?.map(x=>`<div class="ew-warning">${this._esc(x)}</div>`).join('')||'<div class="ew-muted">No analysis has been run.</div>'}
    `);
  }

  async _setDomain(label) {
    const map={'Automotive':'automotive','EV & Battery':'ev','Residential AC':'residential','Industrial Controls':'industrial','Renewable Energy':'renewable_energy','Power Electronics':'power_electronics'};
    try { await this.request('/domain',{domain:map[label]||'general'}); await this.refresh(); this.render('overview'); this._status(`Engineering domain set to ${label}.`); } catch(e) { this._status(e.message,true); }
  }

  async _addCatalogPart(kind) {
    try { await this.request('/components',{kind,name:kind.replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase())}); await this.refresh(); this.render('catalog'); this._status(`${kind} component record added. Assign its terminals and properties before simulation.`); } catch(e) { this._status(e.message,true); }
  }

  async _submit(action) {
    try {
      let result;
      if(action==='node') result=await this.request('/nodes',{name:document.getElementById('ew-node-name').value});
      if(action==='ground') result=await this.request('/nodes',{name:document.getElementById('ew-ground-name').value,ground:true});
      if(action==='source') {
        const node=document.getElementById('ew-source-node').value;
        if(!node) throw new Error('Create a positive node before adding a source.');
        const kind=document.getElementById('ew-source-kind').value;
        result=await this.request('/components',{kind,name:kind==='dc_supply'?'DC bench supply':kind,from_node:node,to_node:'GND',voltage_v:Number(document.getElementById('ew-source-v').value),frequency_hz:Number(document.getElementById('ew-source-hz').value),internal_resistance_ohm:Number(document.getElementById('ew-source-r').value)});
      }
      if(action==='wire') result=await this.request('/wires',{from_node:document.getElementById('ew-wire-from').value,to_node:document.getElementById('ew-wire-to').value,gauge_awg:Number(document.getElementById('ew-wire-gauge').value),wire_type:document.getElementById('ew-wire-type').value,color:document.getElementById('ew-wire-color').value,length_m:Number(document.getElementById('ew-wire-length').value),circuit_id:document.getElementById('ew-wire-circuit').value||null});
      if(action==='resistor') { const node=document.getElementById('ew-load-node').value; if(!node) throw new Error('Create a node before adding a load.'); result=await this.request('/components',{kind:'resistor',name:'Resistive load',from_node:node,to_node:'GND',resistance_ohm:Number(document.getElementById('ew-load-r').value)}); }
      if(action==='bms') { const pack=document.getElementById('ew-bms-pack').value; result=await this.request(`/battery-packs/${encodeURIComponent(pack)}/bms`,{hv_interlock:document.getElementById('ew-bms-hvil').value,precharge_state:document.getElementById('ew-bms-precharge').value,contactor_state:document.getElementById('ew-bms-contactor').value}); }
      if(action==='battery') result=await this.request('/battery-packs',{chemistry:document.getElementById('ew-chemistry').value,series:Number(document.getElementById('ew-series').value),parallel:Number(document.getElementById('ew-parallel').value),capacity_ah:Number(document.getElementById('ew-capacity').value),cell_resistance_mohm:Number(document.getElementById('ew-cell-r').value),cell_model:document.getElementById('ew-cell-model').value,cell_part_number:document.getElementById('ew-cell-part').value||null});
      if(action==='analyze') result=await this.request('/analyze/dc',{});
      if(action==='measure') {
        const mode=this.meterMode||'V_DC';
        result=await this.request('/measure',{mode,red_node:document.getElementById('ew-red-node').value,black_node:document.getElementById('ew-black-node').value,branch_id:document.getElementById('ew-branch-id').value||null});
        this.lastReading=result.reading;
      }
      if(action==='hold') { if(this.lastReading)this.lastReading.hold=!this.lastReading.hold; this._renderMeter(); return; }
      await this.refresh();
      this._status(action==='analyze'?'DC analysis completed.':'Electrical model updated.');
      if(action==='measure') this._renderMeter();
      else if(action==='analyze') this.render('analyze');
      else this.render(this.mode);
    } catch(e) { this._status(e.message,true); }
  }
}

window.addEventListener('DOMContentLoaded', () => {
  try { window.truckCADElectrical = new ElectricalWorkbenchUI(); }
  catch (error) { console.error('[E-Workbench] initialization failed',error); }
});

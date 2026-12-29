/**
 * GeoParametric3D Universal Component Library UI.
 * Additive module: it does not modify the electrical circuit model or CAD tools.
 */
class ComponentLibraryUI {
  constructor() {
    this.basePath = window.location.pathname.endsWith('/')
      ? window.location.pathname.slice(0, -1)
      : window.location.pathname.replace(/\/index\.html$/, '');
    this.endpoint = `${this.basePath}/api/component-library`;
    this.dialog = null;
    this._attachToolbar();
    const ribbon = document.getElementById('top-ribbon');
    if (ribbon && typeof MutationObserver !== 'undefined') {
      this._attaching = false;
      this.observer = new MutationObserver(() => {
        if (this._attaching) return;
        this._attaching = true;
        try { this._attachToolbar(); } finally { this._attaching = false; }
      });
      this.observer.observe(ribbon, { childList: true });
    }
  }

  esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  }

  async request(path, options = {}) {
    const response = await fetch(`${this.endpoint}${path}`, {
      headers: {'Accept':'application/json','Content-Type':'application/json'}, ...options
    });
    const data = await response.json().catch(() => ({error:`HTTP ${response.status}`}));
    if (!response.ok || data.status === 'error') throw new Error(data.error || `HTTP ${response.status}`);
    return data;
  }

  _attachToolbar() {
    const ribbon = document.getElementById('top-ribbon');
    if (!ribbon) return;
    const group = Array.from(ribbon.querySelectorAll('.tool-group')).find(g => {
      const label = (g.querySelector('.group-label')?.textContent || '').trim().toLowerCase();
      return label === 'electrical' || label === 'wiring & electrical';
    });
    if (!group || group.querySelector('[data-component-library-launch]')) return;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'tool-btn';
    button.dataset.componentLibraryLaunch = '1';
    button.dataset.behavior = 'modal';
    button.title = 'Parts Library';
    button.innerHTML = '<i data-lucide="library-big" class="tool-icon"></i><span class="tool-text">Parts Library</span>';
    button.addEventListener('click', () => this.open());
    group.appendChild(button);
    if (window.lucide?.createIcons) window.lucide.createIcons({ root: button });
  }

  _styles() {
    if (document.getElementById('gp3d-component-library-style')) return;
    const style = document.createElement('style');
    style.id = 'gp3d-component-library-style';
    style.textContent = `
      #gp3d-component-library{position:fixed;inset:calc(var(--ribbon-height,140px) + 8px) 18px 18px;z-index:1200;background:var(--bg-panel,#171b22);color:var(--text-main,#e5e7eb);border:1px solid var(--border-panel,#3b4350);border-radius:12px;box-shadow:0 18px 70px #0009;display:flex;flex-direction:column;overflow:hidden}
      #gp3d-component-library .cl-head{display:flex;align-items:center;justify-content:space-between;padding:14px 18px;border-bottom:1px solid var(--border-panel);gap:12px}
      #gp3d-component-library .cl-body{padding:16px;overflow:auto;min-height:0;flex:1}
      #gp3d-component-library .cl-search{display:grid;grid-template-columns:minmax(220px,2fr) minmax(150px,1fr) minmax(150px,1fr) auto;gap:8px}
      #gp3d-component-library input,#gp3d-component-library select{min-width:0;width:100%;background:var(--bg-input,var(--bg-button));color:var(--text-main);border:1px solid var(--border-panel);border-radius:6px;padding:9px}
      #gp3d-component-library button{background:var(--bg-button);color:var(--text-main);border:1px solid var(--border-panel);border-radius:6px;padding:8px 12px;cursor:pointer}
      #gp3d-component-library button.primary{background:#155e75;border-color:#0891b2;color:white}
      #gp3d-component-library .cl-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:12px;margin-top:16px}
      #gp3d-component-library .cl-card{border:1px solid var(--border-panel);border-radius:9px;overflow:hidden;background:var(--bg-button);min-width:0}
      #gp3d-component-library .cl-card-main{display:grid;grid-template-columns:112px 1fr;gap:12px;padding:12px}
      #gp3d-component-library .cl-photo{width:112px;height:112px;object-fit:contain;background:#fff;border-radius:6px}
      #gp3d-component-library .cl-placeholder{width:112px;height:112px;display:grid;place-items:center;background:var(--bg-panel);border:1px dashed var(--border-panel);border-radius:6px;color:var(--text-muted);font-size:11px;text-align:center;padding:8px}
      #gp3d-component-library .cl-assets{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px;padding:0 12px 12px}
      #gp3d-component-library .cl-asset{border:1px solid var(--border-panel);border-radius:6px;padding:7px;font-size:11px;min-height:55px}
      #gp3d-component-library .cl-muted{color:var(--text-muted);font-size:12px}
      #gp3d-component-library .cl-footer{padding:9px 12px;border-top:1px solid var(--border-panel);display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:11px}
      #gp3d-component-library .cl-empty{padding:30px;border:1px dashed var(--border-panel);border-radius:9px;text-align:center;margin-top:16px}
      #gp3d-component-library .cl-dialog{position:fixed;inset:0;background:#0009;display:grid;place-items:center;z-index:1202;padding:20px}
      #gp3d-component-library .cl-form{width:min(540px,100%);background:var(--bg-panel);border:1px solid var(--border-panel);border-radius:10px;padding:18px;display:grid;gap:10px}
      #gp3d-component-library .cl-form label{font-size:12px;color:var(--text-muted)}
      @media(max-width:800px){#gp3d-component-library{inset:6px}#gp3d-component-library .cl-search{grid-template-columns:1fr 1fr}#gp3d-component-library .cl-search input{grid-column:1/-1}#gp3d-component-library .cl-card-main{grid-template-columns:88px 1fr}#gp3d-component-library .cl-photo,#gp3d-component-library .cl-placeholder{width:88px;height:88px}}
    `;
    document.head.appendChild(style);
  }

  async open() {
    this._styles();
    if (!this.dialog || !this.dialog.isConnected) {
      this.dialog = document.createElement('section');
      this.dialog.id = 'gp3d-component-library';
      document.body.appendChild(this.dialog);
    }
    this.dialog.innerHTML = `
      <header class="cl-head"><div><strong>PARTS LIBRARY</strong><div class="cl-muted">Manufacturer parts · supplier catalogs · visual assets · CAD acquisition</div></div><div style="display:flex;gap:8px"><button type="button" data-cl-add>+ Add local part</button><button type="button" data-cl-close aria-label="Close">Close ×</button></div></header>
      <div class="cl-body"><form class="cl-search" data-cl-search>
        <input name="q" value="IMT65R026M2H" placeholder="Part number, manufacturer or description" aria-label="Search components">
        <select name="category"><option>All components</option><option value="semiconductors">Semiconductors</option><option value="passive_components">Passive components</option><option value="connectors">Connectors</option><option value="pcb_components">PCB components</option><option value="electrical_protection">Electrical protection</option><option value="industrial_automation">Industrial automation</option><option value="mechanical_hardware">Mechanical hardware</option><option value="bearings_motion">Bearings and motion</option><option value="fasteners">Fasteners</option><option value="pneumatics_hydraulics">Pneumatics / hydraulics</option><option value="other">Other</option></select>
        <select name="supplier"><option>All suppliers</option><option value="Mouser">Mouser</option><option value="DigiKey">DigiKey</option><option value="McMaster-Carr">McMaster-Carr</option><option value="Grainger">Grainger</option><option value="lcsc">LCSC / EasyEDA</option><option value="misumi">MISUMI</option><option value="traceparts">TraceParts</option><option value="local">Local library</option></select>
        <button class="primary" type="submit">Search</button>
      </form>
      <div data-cl-status class="cl-muted" style="margin-top:10px">Searching local component library…</div>
      <div data-cl-results class="cl-grid"></div>
      <section style="margin-top:22px"><strong>Supplier connections</strong><div data-cl-providers class="cl-grid"></div></section>
      </div>`;
    this.dialog.querySelector('[data-cl-close]').addEventListener('click', () => this.close());
    this.dialog.querySelector('[data-cl-add]').addEventListener('click', () => this._addForm());
    this.dialog.querySelector('[data-cl-search]').addEventListener('submit', e => { e.preventDefault(); this.search(); });
    await this.search();
  }

  close() { this.dialog?.remove(); this.dialog = null; }

  async search() {
    if (!this.dialog?.isConnected) return;
    const form = this.dialog.querySelector('[data-cl-search]');
    const values = new FormData(form);
    const params = new URLSearchParams({q:values.get('q') || '',category:values.get('category') || 'All components',supplier:values.get('supplier') || 'All suppliers'});
    const status = this.dialog.querySelector('[data-cl-status]');
    status.textContent = 'Searching local library…';
    try {
      const [result, state] = await Promise.all([this.request(`/search?${params}`), this.request('/status')]);
      this._renderResults(result);
      this._renderProviders(state.suppliers, state.adapters);
      status.textContent = `${result.count} result(s). ${result.message || ''}`;
    } catch (error) { status.textContent = error.message; }
  }

  _renderResults(result) {
    const host = this.dialog.querySelector('[data-cl-results]');
    const warnings = Array.isArray(result.supplier_warnings) ? result.supplier_warnings : [];
    const warnHtml = warnings.length
      ? `<div class="cl-asset" style="grid-column:1/-1;border-color:#b45309">${warnings.map(w => `<div><strong>${this.esc(w.supplier || 'Supplier')} warning:</strong> ${this.esc(w.error?.detail?.title || w.error?.detail || w.error?.status || 'Upstream error')}</div>`).join('')}</div>`
      : '';
    if (!result.results.length) {
      host.innerHTML = `${warnHtml}<div class="cl-empty" style="grid-column:1/-1"><strong>No indexed component matched “${this.esc(result.query)}”.</strong><p class="cl-muted">Check supplier warnings above or add a verified local record.</p><button type="button" data-cl-add-empty>Add local component record</button></div>`;
      host.querySelector('[data-cl-add-empty]').addEventListener('click', () => this._addForm());
      return;
    }
    host.innerHTML = warnHtml + result.results.map(item => this._card(item)).join('');
    host.querySelectorAll('[data-cl-detail]').forEach(b => b.addEventListener('click', () => this._detail(b.dataset.clDetail)));
  }

  _card(item) {
    const photo = item.image_assets?.[0];
    const cad = item.cad_assets?.[0];
    const avail = item.availability || 'local';
    const badge = avail === 'live_catalog' ? 'LIVE CATALOG' : avail === 'stub_fallback' ? 'STUB FALLBACK' : 'LOCAL';
    const partRef = item.mouser_part_number || item.digikey_part_number || item.mcmaster_part_number || item.grainger_item_number || '';
    const image = photo?.source_url ? `<img class="cl-photo" src="${this.esc(photo.source_url)}" alt="${this.esc(item.name)} product image" loading="lazy">` : `<div class="cl-placeholder">${this.esc(badge)}</div>`;
    const cadText = cad ? `${cad.asset_type.toUpperCase()} · ${cad.verification_status}` : 'No 3D asset indexed';
    const detailBtn = item.component_id ? `<button type="button" data-cl-detail="${this.esc(item.component_id)}">Details / acquire</button>` : `<span class="cl-muted">${this.esc(item.source || '')}</span>`;
    return `<article class="cl-card"><div class="cl-card-main">${image}<div><strong>${this.esc(item.name)}</strong><div class="cl-muted">${this.esc(item.supplier || '')} · ${this.esc(badge)}</div><div class="cl-muted">${this.esc(item.manufacturer || 'Manufacturer not specified')}</div><div style="font-size:12px;margin-top:5px">MPN: ${this.esc(item.manufacturer_part_number || 'Not specified')}</div>${partRef ? `<div class="cl-muted">PN: ${this.esc(partRef)}</div>` : ''}<div class="cl-muted" style="margin-top:5px">${this.esc(item.category || item.description || '')}</div></div></div><div class="cl-assets"><div class="cl-asset"><strong>PHOTO</strong><div class="cl-muted">${photo ? 'Source recorded' : 'Unavailable'}</div></div><div class="cl-asset"><strong>3D / CAD</strong><div class="cl-muted">${this.esc(cadText)}</div></div><div class="cl-asset"><strong>DATASHEET</strong><div class="cl-muted">${item.assets?.some(a=>a.asset_type==='datasheet')?'Indexed':'Unavailable'}</div></div></div><div class="cl-footer"><span>${this.esc(item.verification?.status || avail)}</span>${detailBtn}</div></article>`;
  }

  _renderProviders(providers, adapters) {
    const host = this.dialog.querySelector('[data-cl-providers]');
    const adapterList = adapters ? Object.values(adapters) : [];
    const adapterHtml = adapterList.map(a => `<div class="cl-asset"><strong>${this.esc(a.supplier)}</strong><div class="cl-muted">${this.esc(String(a.state || '').replaceAll('_',' '))}</div><div class="cl-muted">${this.esc(a.detail || '')}</div></div>`).join('');
    const repoHtml = (providers || []).map(p => `<div class="cl-asset"><strong>${this.esc(p.name)}</strong><div class="cl-muted">${this.esc(String(p.status || '').replaceAll('_',' '))}</div><div class="cl-muted">${this.esc(p.note || 'Local library available')}</div></div>`).join('');
    host.innerHTML = adapterHtml + repoHtml;
  }

  async _detail(id) {
    try {
      const data = await this.request(`/components/${encodeURIComponent(id)}`);
      const c = data.component;
      const assets = (c.assets || []).map(a => `<div class="cl-asset"><strong>${this.esc(a.asset_type)}</strong><div class="cl-muted">${this.esc(a.source_provider)} · ${this.esc(a.verification_status)}</div><div class="cl-muted">License: ${this.esc(a.license_status)}</div>${a.source_url ? `<a href="${this.esc(a.source_url)}" target="_blank" rel="noopener">Open source asset</a>` : ''}</div>`).join('');
      const wrap = document.createElement('div'); wrap.className='cl-dialog';
      wrap.innerHTML = `<div class="cl-form"><div style="display:flex;justify-content:space-between"><strong>${this.esc(c.name)}</strong><button type="button" data-close>Close</button></div><div class="cl-muted">${this.esc(c.manufacturer || '')} · ${this.esc(c.manufacturer_part_number || '')}</div><p>${this.esc(c.description || 'No description recorded.')}</p><strong>Asset provenance and engineering files</strong><div class="cl-grid">${assets || '<div class="cl-muted">No assets registered.</div>'}</div><button type="button" data-cl-add-asset>+ Register photograph / datasheet / CAD asset</button><strong>3D preview</strong><div class="cl-asset">${c.assets?.some(a=>['glb','gltf','step','stl','obj'].includes(a.asset_type))?'A CAD asset is indexed with source provenance. Interactive in-card 3D rendering and worker-generated preview thumbnails are the next geometry increment. Use the recorded source asset link to inspect the source file.':'No 3D model indexed yet. STEP and mesh assets can be registered here when available.'}</div></div>`;
      this.dialog.appendChild(wrap);
      wrap.querySelector('[data-close]').addEventListener('click',()=>wrap.remove());
      wrap.querySelector('[data-cl-add-asset]').addEventListener('click',()=>this._assetForm(c.component_id,wrap));
    } catch (error) { this.dialog.querySelector('[data-cl-status]').textContent = error.message; }
  }


  _assetForm(componentId, parent) {
    const form = document.createElement('form'); form.className = 'cl-form';
    form.innerHTML = `<strong>Register component asset</strong><label>Asset type<select name="asset_type"><option value="photograph">Product photograph</option><option value="technical_drawing">Technical drawing</option><option value="datasheet">Datasheet</option><option value="step">STEP CAD model</option><option value="stl">STL mesh</option><option value="obj">OBJ mesh</option><option value="glb">GLB model</option><option value="gltf">GLTF model</option><option value="footprint">PCB footprint</option><option value="symbol">Schematic symbol</option><option value="spice">SPICE model</option></select></label><label>Source provider<input name="source_provider" required placeholder="Manufacturer / Mouser / DigiKey / ..."></label><label>HTTPS asset URL<input name="source_url" type="url" placeholder="https://..."></label><label>License / caching status<select name="license_status"><option value="unknown">Unknown — verify before caching</option><option value="authorized_link_only">Authorized link only</option><option value="authorized_download_and_cache">Authorized download and cache</option><option value="publicly_redistributable">Publicly redistributable</option></select></label><label>Verification status<select name="verification_status"><option value="unverified">Unverified</option><option value="supplier_verified">Supplier verified</option><option value="manufacturer_verified">Manufacturer verified</option><option value="user_verified">User verified</option></select></label><div style="display:flex;gap:8px"><button type="button" data-cancel>Cancel</button><button class="primary" type="submit">Register asset</button></div>`;
    parent.appendChild(form);
    form.querySelector('[data-cancel]').addEventListener('click',()=>form.remove());
    form.addEventListener('submit',async e=>{
      e.preventDefault(); const d=Object.fromEntries(new FormData(form).entries());
      try { await this.request(`/components/${encodeURIComponent(componentId)}/assets`,{method:'POST',body:JSON.stringify(d)}); form.remove(); parent.remove(); await this._detail(componentId); }
      catch(error){ const note=document.createElement('p'); note.className='cl-muted'; note.textContent=error.message; form.appendChild(note); }
    });
  }

  _addForm() {
    const wrap = document.createElement('div'); wrap.className='cl-dialog';
    wrap.innerHTML = `<form class="cl-form" data-cl-create><div style="display:flex;justify-content:space-between"><strong>Acquire local component record</strong><button type="button" data-close>Close</button></div><label>Component name / part number<input name="name" required placeholder="Component name"></label><label>Manufacturer<input name="manufacturer" placeholder="Manufacturer"></label><label>Manufacturer part number<input name="manufacturer_part_number" placeholder="Exact MPN"></label><label>Category<select name="category"><option value="semiconductors">Semiconductors</option><option value="passive_components">Passive components</option><option value="connectors">Connectors</option><option value="pcb_components">PCB components</option><option value="electrical_protection">Electrical protection</option><option value="industrial_automation">Industrial automation</option><option value="mechanical_hardware">Mechanical hardware</option><option value="bearings_motion">Bearings and motion</option><option value="fasteners">Fasteners</option><option value="pneumatics_hydraulics">Pneumatics / hydraulics</option><option value="other">Other</option></select></label><label>Description<input name="description" placeholder="Short description"></label><div class="cl-muted">This creates a local record only. It does not assert supplier verification or automatically download restricted assets.</div><button class="primary" type="submit">Create component record</button></form>`;
    this.dialog.appendChild(wrap);
    wrap.querySelector('[data-close]').addEventListener('click',()=>wrap.remove());
    wrap.querySelector('form').addEventListener('submit',async e=>{
      e.preventDefault(); const d=Object.fromEntries(new FormData(e.currentTarget).entries());
      try { await this.request('/acquire',{method:'POST',body:JSON.stringify({...d,provenance:{source_type:'user_defined'},verification:{status:'unverified'}})}); wrap.remove(); await this.search(); }
      catch(error){ const note=document.createElement('p'); note.className='cl-muted'; note.textContent=error.message; e.currentTarget.appendChild(note); }
    });
  }
}

window.addEventListener('DOMContentLoaded', () => {
  window.gp3dComponentLibrary = new ComponentLibraryUI();
});

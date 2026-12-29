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
      #gp3d-component-library .cl-browse{display:grid;gap:8px;margin-top:10px;padding:10px 12px;border:1px solid var(--border-panel);border-radius:8px;background:var(--bg-panel)}#gp3d-component-library .cl-browse-row{display:flex;flex-wrap:wrap;align-items:center;gap:6px}#gp3d-component-library .cl-chip{font-size:11px;padding:4px 9px;border-radius:999px;border:1px solid var(--border-panel);background:var(--bg-button);color:var(--text-main);cursor:pointer}#gp3d-component-library .cl-chip.active{background:#155e75;border-color:#0891b2;color:#fff}#gp3d-component-library .cl-browse-filter{max-width:260px;padding:6px 9px !important;font-size:12px !important}#gp3d-component-library .cl-search{display:grid;grid-template-columns:minmax(220px,2fr) minmax(150px,1fr) minmax(150px,1fr) auto;gap:8px}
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
        <select name="supplier"><option>All suppliers</option><option value="Mouser">Mouser</option><option value="DigiKey">DigiKey</option><option value="McMaster-Carr">McMaster-Carr</option><option value="Grainger">Grainger</option><option value="LCSC">LCSC</option><option value="misumi">MISUMI</option><option value="traceparts">TraceParts</option><option value="local">Local library</option></select>
        <label style="display:flex;align-items:center;gap:6px;font-size:12px;white-space:nowrap;cursor:pointer"><input type="checkbox" name="has_3d_model" value="1" style="width:auto">3D model only</label><button class="primary" type="submit">Search</button>
      </form><div class="cl-browse" data-cl-browse><div class="cl-browse-row"><span class="cl-muted"><strong>Categories:</strong></span><input type="search" class="cl-browse-filter" data-cl-cat-filter placeholder="Filter categories or supplier topics…"><span class="cl-muted" data-cl-browse-scope>Scope: All suppliers</span></div><div class="cl-browse-row" data-cl-cat-chips></div><div class="cl-browse-row" data-cl-supplier-cats></div></div>
      <div data-cl-status class="cl-muted" style="margin-top:10px">Searching local component library…</div>
      <div data-cl-results class="cl-grid"></div>
      <section style="margin-top:22px"><strong>Supplier connections</strong><div data-cl-providers class="cl-grid"></div></section>
      </div>`;
    this.dialog.querySelector('[data-cl-close]').addEventListener('click', () => this.close());
    this.dialog.querySelector('[data-cl-add]').addEventListener('click', () => this._addForm());
    this.dialog.querySelector('[data-cl-search]').addEventListener('submit', e => { e.preventDefault(); this.search(); });
    this._initBrowse();
    await this.search();
  }

  close() { this.dialog?.remove(); this.dialog = null; }

  async search() {
    if (!this.dialog?.isConnected) return;
    const form = this.dialog.querySelector('[data-cl-search]');
    const values = new FormData(form);
    const cadOnly = form.querySelector('[name="has_3d_model"]')?.checked || false;
    const params = new URLSearchParams({q:values.get('q') || '',category:values.get('category') || 'All components',supplier:values.get('supplier') || 'All suppliers',has_3d_model: cadOnly ? '1' : '0'});
    const status = this.dialog.querySelector('[data-cl-status]');
    status.textContent = 'Searching local library…';
    try {
      const [result, state] = await Promise.all([this.request(`/search?${params}`), this.request('/status')]);
      const rawList = Array.isArray(result.results) ? result.results : [];
      const hasCad = (item) => {
        const cadTypes = new Set(['glb','gltf','step','stl','obj']);
        return Boolean(item.real_cad_available) || (Array.isArray(item.cad_assets) && item.cad_assets.length > 0) ||
          (Array.isArray(item.assets) && item.assets.some(a => cadTypes.has(String(a.asset_type || '').toLowerCase())));
      };
      const cadCount = rawList.filter(hasCad).length;
      const filteredResults = cadOnly ? rawList.filter(hasCad) : rawList;
      this._lastItems = new Map(rawList.map((it, i) => [String(it.component_id || it.id || i), it]));
      this._renderResults({ ...result, results: filteredResults });
      this._renderProviders(state.suppliers, state.adapters);
      const countSummary = cadOnly
        ? `${filteredResults.length} shown (${rawList.length} raw result(s), ${cadCount} with 3D model)`
        : `${rawList.length} raw result(s), ${cadCount} with 3D model`;
      status.textContent = `${countSummary}. ${result.message || ''}`;
    } catch (error) { status.textContent = error.message; }
  }

  _renderResults(result) {
    const host = this.dialog.querySelector('[data-cl-results]');
    const list = Array.isArray(result.results) ? result.results : [];
    this._renderedItems = new Map(list.map((it, idx) => [String(idx), it]));
    const warnings = Array.isArray(result.supplier_warnings) ? result.supplier_warnings : [];
    const warnHtml = warnings.length
      ? `<div class="cl-asset" style="grid-column:1/-1;border-color:#b45309">${warnings.map(w => `<div><strong>${this.esc(w.supplier || 'Supplier')} warning:</strong> ${this.esc(w.error?.detail?.title || w.error?.detail || w.error?.status || 'Upstream error')}</div>`).join('')}</div>`
      : '';
    if (!result.results.length) {
      host.innerHTML = `${warnHtml}<div class="cl-empty" style="grid-column:1/-1"><strong>No indexed component matched “${this.esc(result.query)}”.</strong><p class="cl-muted">Check supplier warnings above or add a verified local record.</p><button type="button" data-cl-add-empty>Add local component record</button></div>`;
      host.querySelector('[data-cl-add-empty]').addEventListener('click', () => this._addForm());
      return;
    }
    host.innerHTML = warnHtml + result.results.map((item, idx) => this._card(item, idx)).join('');
    const items = result.results || [];
    host.querySelectorAll('[data-cl-detail]').forEach(b => b.addEventListener('click', () => this._detail(b.dataset.clDetail)));
    host.querySelectorAll('[data-cl-mcmaster-step]').forEach((b) => b.addEventListener('click', () => this._downloadMcmasterStep(items[Number(b.dataset.clMcmasterStep)], b)));
    host.querySelectorAll('[data-cl-asset-step]').forEach((b) => b.addEventListener('click', () => this._importRegisteredStep(items[Number(b.dataset.clAssetStep)], b)));
    host.querySelectorAll('[data-cl-proxy]').forEach((b) => b.addEventListener('click', () => this._insertIntoScene(items[Number(b.dataset.clProxy)], true)));
    host.querySelectorAll('[data-cl-pcb]').forEach((b, i) => b.addEventListener('click', () => this._sendToPcbLab(items[i])));
  }

  _card(item, idx = 0) {
    const photo = item.image_assets?.[0];
    const cad = item.cad_assets?.[0];
    const avail = item.availability || 'local';
    const badge = avail === 'live_catalog' ? 'LIVE CATALOG' : avail === 'stub_fallback' ? 'STUB FALLBACK' : 'LOCAL';
    const partRef = item.mcmaster_part_number || item.mouser_part_number || item.digikey_part_number || item.grainger_item_number || item.lcsc_part_number || '';
    const image = photo?.source_url ? `<img class="cl-photo" src="${this.esc(photo.source_url)}" alt="${this.esc(item.name)} product image" loading="lazy">` : `<div class="cl-placeholder">${this.esc(badge)}</div>`;
    const cadText = cad ? `${cad.asset_type.toUpperCase()} · ${cad.verification_status}` : (item.real_cad_available ? 'STEP options available' : 'No importable 3D asset');
    const detailBtn = item.component_id ? `<button type="button" data-cl-detail="${this.esc(item.component_id)}">Details / acquire</button>` : `<span class="cl-muted">${this.esc(item.source || '')}</span>`;
    const isMcMaster = String(item.supplier || '').toLowerCase().includes('mcmaster');
    const options = Array.isArray(item.mcmaster_cad_options) ? item.mcmaster_cad_options : [];
    let action = '';
    if (isMcMaster && options.length) {
      const choices = options.map(o => `<option value="${this.esc(o.id)}">${this.esc(o.label)}</option>`).join('');
      action = `<select data-cl-mcmaster-option="${idx}" aria-label="McMaster STEP model option" style="max-width:190px">${choices}</select><button class="primary" type="button" data-cl-mcmaster-step="${idx}">Download STEP → Insert</button>`;
    } else if (isMcMaster) {
      action = `<button type="button" disabled title="McMaster did not list a STEP download for this part">STEP unavailable</button>`;
    } else if (this._importableLocalStep(item)) {
      action = `<button class="primary" type="button" data-cl-asset-step="${idx}">Import real STEP → Viewport</button>`;
    } else if (this._hasCadAsset(item) || item.model_3d) {
      action = `<button type="button" disabled title="A real CAD reference exists, but no approved downloadable STEP file is registered yet">Real CAD indexed · source adapter pending</button>`;
    } else {
      action = `<button type="button" data-cl-proxy="${idx}" title="Explicit approximate fallback; not manufacturer geometry">Place proxy (fallback)</button>`;
    }
    return `<article class="cl-card"><div class="cl-card-main">${image}<div><strong>${this.esc(item.name)}</strong><div class="cl-muted">${this.esc(item.supplier || '')} · ${this.esc(badge)}</div><div class="cl-muted">${this.esc(item.manufacturer || 'Manufacturer not specified')}</div><div style="font-size:12px;margin-top:5px">MPN: ${this.esc(item.manufacturer_part_number || 'Not specified')}</div>${partRef ? `<div class="cl-muted">PN: ${this.esc(partRef)}</div>` : ''}${item.price != null || item.stock != null ? `<div class="cl-muted">${item.price != null ? `Price: ${this.esc(item.currency || 'USD')} ${this.esc(item.price)}` : ''}${item.stock != null ? ` · Stock: ${this.esc(item.stock)}` : ''}</div>` : ''}<div class="cl-muted" style="margin-top:5px">${this.esc(item.category || item.description || '')}</div></div></div><div class="cl-assets"><div class="cl-asset"><strong>PHOTO</strong><div class="cl-muted">${photo ? 'Source recorded' : 'Unavailable'}</div></div><div class="cl-asset"><strong>3D / CAD</strong><div class="cl-muted">${this.esc(cadText)}</div></div><div class="cl-asset"><strong>DATASHEET</strong><div class="cl-muted">${item.assets?.some(a=>a.asset_type==='datasheet')?'Indexed':'Unavailable'}</div></div></div><div class="cl-footer"><span>${this.esc(item.verification?.status || avail)}</span><div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">${action}<button type="button" data-cl-pcb="${idx}" ${this._hasEcadAsset(item) ? '' : 'disabled title="Requires footprint or symbol asset"'}>PCB Lab</button>${detailBtn}</div></div></article>`;
  }

  _renderProviders(providers, adapters) {
    const host = this.dialog.querySelector('[data-cl-providers]');
    const adapterList = adapters ? Object.values(adapters) : [];
    const seen = new Set(adapterList.map(a => String(a.supplier || '').trim().toLowerCase()));
    const adapterHtml = adapterList.map(a => `<div class="cl-asset"><strong>${this.esc(a.supplier)}</strong><div class="cl-muted">${this.esc(String(a.state || '').replaceAll('_',' '))}</div><div class="cl-muted">${this.esc(a.detail || '')}</div></div>`).join('');
    const extraProviders = (providers || []).filter(p => {
      const key = String(p.name || '').trim().toLowerCase();
      if (seen.has(key)) return false;
      seen.add(key);
      return key === 'local component library' || key === 'local library' || !['mouser','digikey','mcmaster-carr','grainger','lcsc','lcsc / easyeda'].includes(key);
    });
    const repoHtml = extraProviders.map(p => `<div class="cl-asset"><strong>${this.esc(p.name)}</strong><div class="cl-muted">${this.esc(String(p.status || '').replaceAll('_',' '))}</div><div class="cl-muted">${this.esc(p.note || 'Local library available')}</div></div>`).join('');
    host.innerHTML = adapterHtml + repoHtml;
  }


  _importableLocalStep(item) {
    const permitted = new Set(['licensed','authorized','permission_granted','public_domain','owned','internal_use_authorized']);
    const verified = new Set(['verified','supplier_verified','manufacturer_verified','user_owned_verified']);
    const assets = Array.isArray(item?.cad_assets) ? item.cad_assets : (Array.isArray(item?.assets) ? item.assets : []);
    return assets.find(a => String(a?.asset_type || '').toLowerCase() === 'step' && Boolean(a?.asset_id) && Boolean(a?.local_path) &&
      permitted.has(String(a?.license_status || '').trim().toLowerCase().replaceAll(' ','_')) &&
      verified.has(String(a?.verification_status || '').trim().toLowerCase().replaceAll(' ','_')));
  }

  _hasCadAsset(item) {
    const cadTypes = new Set(['glb','gltf','step','stl','obj']);
    return (Array.isArray(item?.cad_assets) && item.cad_assets.length > 0) ||
      (Array.isArray(item?.assets) && item.assets.some(a => cadTypes.has(String(a.asset_type || '').toLowerCase())));
  }

  _hasEcadAsset(item) {
    const ecadTypes = new Set(['footprint','symbol','pcb_footprint','schematic_symbol']);
    return Array.isArray(item?.assets) &&
      item.assets.some(a => ecadTypes.has(String(a.asset_type || '').toLowerCase()));
  }

  _parseDimensionsMm(item) {
    const text = [
      item?.name, item?.manufacturer_part_number, item?.description, item?.category,
      JSON.stringify(item?.parameters || item?.specs || {})
    ].filter(Boolean).join(' ');
    const isRound = /\b(bearing|6004|608|620[0-9]|shaft|collar|bushing|spacer|bolt|screw|shcs|stud|rod|pipe|tube|washer|nut|cap(acitor)?)\b/i.test(text);
    const toMm = (val, unit) => {
      const n = parseFloat(val);
      if (!Number.isFinite(n) || n <= 0) return null;
      const u = (unit || 'mm').toLowerCase();
      if (u === 'in' || u === '"' || u.startsWith('inch')) return n * 25.4;
      if (u === 'cm') return n * 10;
      return n;
    };
    const m = text.match(/(\d+(?:\.\d+)?)\s*(mm|cm|in|")?\s*[x×]\s*(\d+(?:\.\d+)?)\s*(mm|cm|in|")?\s*[x×]\s*(\d+(?:\.\d+)?)\s*(mm|cm|in|")?/i);
    if (m) {
      const u = m[6] || m[4] || m[2] || 'mm';
      const a = toMm(m[1], m[2] || u), b = toMm(m[3], m[4] || u), c = toMm(m[5], m[6] || u);
      if (isRound && a && b && c) return { shape: 'cylinder', outer_diameter_mm: Math.max(a,b), inner_diameter_mm: Math.min(a,b), length_mm: c, source: 'parsed_3d' };
      if (a && b && c) return { shape: 'box', length_mm: a, width_mm: b, height_mm: c, source: 'parsed_3d' };
    }
    const presets = [
      [/\b6004\b/i, { shape: 'cylinder', outer_diameter_mm: 42, inner_diameter_mm: 20, length_mm: 12, source: 'known_part' }],
      [/\b608\b/i,  { shape: 'cylinder', outer_diameter_mm: 22, inner_diameter_mm: 8,  length_mm: 7,  source: 'known_part' }],
      [/\bM4\b.*(SHCS|screw|bolt)/i, { shape: 'cylinder', outer_diameter_mm: 7.0, inner_diameter_mm: 0, length_mm: 16.0, source: 'package_default' }],
      [/\bTO-?247\b/i, { shape: 'box', length_mm: 15.9, width_mm: 5.0, height_mm: 20.9, source: 'package_default' }],
      [/\bTO-?263|D2PAK\b/i, { shape: 'box', length_mm: 10.2, width_mm: 4.5, height_mm: 15.2, source: 'package_default' }],
      [/\bSOIC-?8\b/i, { shape: 'box', length_mm: 4.9, width_mm: 1.75, height_mm: 3.9, source: 'package_default' }],
    ];
    for (const [re, dims] of presets) if (re.test(text)) return dims;
    return isRound
      ? { shape: 'cylinder', outer_diameter_mm: 20, inner_diameter_mm: 0, length_mm: 15, source: 'fallback' }
      : { shape: 'box', length_mm: 15, width_mm: 10, height_mm: 5, source: 'fallback' };
  }

  _insertIntoScene(item, forceProxy = false) {
    if (!item) return;
    if (!forceProxy) {
      const status = this.dialog?.querySelector('[data-cl-status]');
      if (status) status.textContent = 'Real CAD must be loaded through a verified supplier/local CAD importer. No proxy was substituted.';
      return;
    }
    const dims = this._parseDimensionsMm(item);
    window.dispatchEvent(new CustomEvent('gp3d:place-component-proxy', {
      detail: {
        id: item.component_id || item.id,
        name: `${item.name || item.manufacturer_part_number || 'Part'} [Proxy]`,
        supplier: item.supplier || 'local',
        mpn: item.manufacturer_part_number || item.mcmaster_part_number || '',
        is_proxy: true,
        approximate: true,
        dimensions: dims,
      }
    }));
    const status = this.dialog?.querySelector('[data-cl-status]');
    if (status) status.textContent = `Placed approximate ${dims.shape} proxy for ${item.name || item.manufacturer_part_number || item.mcmaster_part_number}. This is not manufacturer CAD.`;
  }


  async _importRegisteredStep(item, button) {
    const asset = this._importableLocalStep(item);
    const status = this.dialog?.querySelector('[data-cl-status]');
    if (!asset) { if (status) status.textContent = 'No approved local STEP asset is registered for this part.'; return; }
    const oldText = button.textContent;
    button.disabled = true;
    button.textContent = 'Importing real STEP…';
    try {
      const result = await this.request(`/assets/${encodeURIComponent(asset.asset_id)}/import`, {method:'POST', body:JSON.stringify({})});
      if (status) status.textContent = `Imported registered STEP into the active CAD document (${Number(result.vertex_count || 0).toLocaleString()} display vertices). Native B-rep retained: ${result.native_brep_retained ? 'yes' : 'no'}.`;
      button.textContent = 'Inserted real STEP';
    } catch (error) {
      if (status) status.textContent = `Real STEP import failed: ${error.message}`;
      button.textContent = oldText;
      button.disabled = false;
    }
  }

  async _downloadMcmasterStep(item, button) {
    const pn = String(item?.mcmaster_part_number || '').trim();
    const card = button?.closest('.cl-card');
    const select = card?.querySelector('[data-cl-mcmaster-option]');
    const optionId = String(select?.value || '');
    const status = this.dialog?.querySelector('[data-cl-status]');
    if (!pn || !optionId) {
      if (status) status.textContent = 'Choose a supplier-provided STEP option first.';
      return;
    }
    button.disabled = true;
    const oldText = button.textContent;
    button.textContent = 'Downloading / importing…';
    if (status) status.textContent = `Requesting real McMaster-Carr STEP for ${pn}…`;
    try {
      const result = await this.request(`/mcmaster/${encodeURIComponent(pn)}/step`, {
        method: 'POST',
        body: JSON.stringify({ option_id: optionId, mesh_quality: 'threaded' }),
      });
      if (status) status.textContent = `Imported real STEP ${pn} into the active CAD document (${Number(result.vertex_count || 0).toLocaleString()} display vertices). Native B-rep retained: ${result.native_brep_retained ? 'yes' : 'no'}.`;
      button.textContent = 'Inserted real STEP';
    } catch (error) {
      if (status) status.textContent = `STEP insert failed for ${pn}: ${error.message}`;
      button.textContent = oldText;
      button.disabled = false;
    }
  }

  _buildPcbLabPayload(item) {
    const assets = Array.isArray(item?.assets) ? item.assets : [];
    const ecadAssets = assets.filter((a) =>
      ['footprint', 'symbol', 'ecad', 'easyeda_json', 'kicad_footprint'].includes(
        String(a?.asset_type || '').toLowerCase()
      )
    );
    return {
      source: 'easyeda',
      component_id: item?.component_id || item?.id || null,
      name: item?.name || item?.manufacturer_part_number || 'Component',
      mpn: item?.manufacturer_part_number || '',
      lcsc: item?.lcsc_part_number || item?.part_number || '',
      footprint: item?.footprint || null,
      symbol: item?.symbol || null,
      model_3d: item?.model_3d || item?.cad_assets?.[0] || null,
      dimensions_mm: item?.dimensions_mm || item?.dimensions || null,
      assets: ecadAssets,
      _handled: false,
    };
  }


  _closeModalClean() {
    if (typeof this.close === 'function') {
      try { this.close(); } catch (_) {}
    }
    if (this.dialog) {
      this.dialog.style.display = 'none';
      this.dialog.setAttribute('aria-hidden', 'true');
    }
    this._busy = false;
    if (this.root) {
      this.root.querySelectorAll('button[disabled]').forEach((btn) => {
        if (btn.dataset.clKeepDisabled !== '1') btn.disabled = false;
      });
    }
  }

  _sendToPcbLab(item) {
    if (!item) return;
    const payload = typeof this._buildPcbLabPayload === 'function'
      ? this._buildPcbLabPayload(item)
      : {
          source: 'easyeda',
          component_id: item.component_id || item.id || null,
          name: item.name || item.manufacturer_part_number || 'Component',
          mpn: item.manufacturer_part_number || '',
          pads: Array.isArray(item.pads) ? item.pads : [],
          dimensions_mm: item.dimensions_mm || item.dimensions || null,
          _handled: false,
        };
    const ev = new CustomEvent('gp3d:send-to-pcb-lab', { detail: payload, cancelable: true });
    window.dispatchEvent(ev);
    if (typeof this._setStatus === 'function') {
      this._setStatus(`Sent ${payload.name} to PCB Lab (ghost drop armed).`);
    }
    this._closeModalClean();
    if (window.gp3dContextualPaneHost?.acquire) {
      try { window.gp3dContextualPaneHost.acquire('pcb', { title: 'PCB WORKBENCH' }); } catch (_) {}
    }
  }

  async _generateApproxStep(item) {
    const cid = item?.component_id;
    if (!cid) return;
    const status = this.dialog.querySelector('[data-cl-status]');
    if (status) status.textContent = `Generating approximate STEP for ${cid}...`;
    await this.request(`/components/${encodeURIComponent(cid)}/proxy-step`, {
      method: 'POST',
      body: JSON.stringify({ dimensions: this._parseDimensionsMm(item) }),
    });
    await this._detail(cid);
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


  _categoryCatalog() {
    return [
      ['All components', 'All'],
      ['semiconductors', 'Semiconductors'],
      ['passive_components', 'Passives'],
      ['connectors', 'Connectors'],
      ['pcb_components', 'PCB'],
      ['electrical_protection', 'Protection'],
      ['industrial_automation', 'Automation'],
      ['mechanical_hardware', 'Mechanical'],
      ['bearings_motion', 'Bearings & Motion'],
      ['fasteners', 'Fasteners'],
      ['pneumatics_hydraulics', 'Fluid Power'],
      ['other', 'Other'],
    ];
  }

  _supplierCategories(supplier) {
    const map = {
      'Mouser': [
        ['semiconductors', 'SiC / Power MOSFETs', 'IMT65R'],
        ['passive_components', 'MLCC & Film Caps', 'capacitor'],
        ['connectors', 'Board-to-Board', 'connector'],
        ['electrical_protection', 'TVS & Fuses', 'fuse'],
      ],
      'DigiKey': [
        ['semiconductors', 'Gate Drivers & Op-Amps', 'LM358'],
        ['connectors', 'Headers & Harnesses', 'header'],
        ['fasteners', 'Hardware (Sandbox)', 'M4'],
        ['bearings_motion', 'Motion (Sandbox)', '6004'],
      ],
      'McMaster-Carr': [
        ['fasteners', 'Socket Head Cap Screws', 'SHCS'],
        ['bearings_motion', 'Ball Bearings', 'bearing'],
        ['mechanical_hardware', 'Shafting & Collars', 'shaft'],
      ],
      'Grainger': [
        ['electrical_protection', 'Enclosures & Breakers', 'breaker'],
        ['pneumatics_hydraulics', 'Valves & Fittings', 'valve'],
        ['mechanical_hardware', 'Industrial Hardware', 'bracket'],
      ],
      'LCSC': [
        ['semiconductors', 'Power MOSFETs & Gate Drivers', 'IMT65R026M2H'],
        ['passive_components', 'Resistors & Capacitors', '10k resistor'],
        ['connectors', 'Board Connectors', 'JST connector'],
        ['electrical_protection', 'TVS & Protection', 'TVS diode'],
      ],
    };
    return map[supplier] || [
      ['semiconductors', 'Active Parts', ''],
      ['mechanical_hardware', 'Mechanical', ''],
      ['fasteners', 'Fasteners', ''],
    ];
  }

  _initBrowse() {
    const form = this.dialog.querySelector('form');
    if (!form || form.dataset.clBrowseBound) return;
    form.dataset.clBrowseBound = '1';

    const catSelect = form.querySelector('[name="category"]');
    const supSelect = form.querySelector('[name="supplier"]');
    const filterInput = this.dialog.querySelector('[data-cl-cat-filter]');

    catSelect?.addEventListener('change', () => this._renderBrowse());
    supSelect?.addEventListener('change', () => {
      this._renderBrowse();
      this.search();
    });
    filterInput?.addEventListener('input', () => this._renderBrowse());
    filterInput?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        const qInput = form.querySelector('[name="q"]');
        if (qInput && filterInput.value.trim()) qInput.value = filterInput.value.trim();
        this.search();
      }
    });
    this._renderBrowse();
  }

  _renderBrowse() {
    const form = this.dialog.querySelector('form');
    const catChips = this.dialog.querySelector('[data-cl-cat-chips]');
    const supCats = this.dialog.querySelector('[data-cl-supplier-cats]');
    const scopeEl = this.dialog.querySelector('[data-cl-browse-scope]');
    if (!form || !catChips || !supCats) return;

    const activeCat = form.querySelector('[name="category"]')?.value || 'All components';
    const activeSup = form.querySelector('[name="supplier"]')?.value || 'All suppliers';
    const needle = (this.dialog.querySelector('[data-cl-cat-filter]')?.value || '').trim().toLowerCase();

    if (scopeEl) scopeEl.textContent = `Scope: ${activeSup}`;

    const cats = this._categoryCatalog().filter(([val, label]) =>
      !needle || val.toLowerCase().includes(needle) || label.toLowerCase().includes(needle)
    );
    catChips.innerHTML = cats.map(([val, label]) =>
      `<button type="button" class="cl-chip ${val === activeCat ? 'active' : ''}" data-cl-cat="${this.esc(val)}">${this.esc(label)}</button>`
    ).join('');

    catChips.querySelectorAll('[data-cl-cat]').forEach(btn => {
      btn.addEventListener('click', () => {
        const catSelect = form.querySelector('[name="category"]');
        if (catSelect) catSelect.value = btn.dataset.clCat;
        this._renderBrowse();
        this.search();
      });
    });

    const supList = activeSup === 'All suppliers'
      ? ['Mouser', 'DigiKey', 'McMaster-Carr', 'Grainger', 'LCSC']
      : [activeSup];

    const rows = [];
    for (const sup of supList) {
      for (const [catVal, label, seedQuery] of this._supplierCategories(sup)) {
        const hay = `${sup} ${catVal} ${label} ${seedQuery}`.toLowerCase();
        if (needle && !hay.includes(needle)) continue;
        rows.push({ sup, catVal, label, seedQuery });
      }
    }

    supCats.innerHTML =
      '<span class="cl-muted"><strong>Supplier categories:</strong></span>' +
      (rows.length
        ? rows.map(r =>
            `<button type="button" class="cl-chip" data-cl-sup="${this.esc(r.sup)}" data-cl-scat="${this.esc(r.catVal)}" data-cl-sq="${this.esc(r.seedQuery)}">${this.esc(r.sup)} · ${this.esc(r.label)}</button>`
          ).join('')
        : '<span class="cl-muted">No matching supplier categories</span>');

    supCats.querySelectorAll('[data-cl-sup]').forEach(btn => {
      btn.addEventListener('click', () => {
        const supSelect = form.querySelector('[name="supplier"]');
        const catSelect = form.querySelector('[name="category"]');
        const qInput = form.querySelector('[name="q"]');
        if (supSelect && ['Mouser','DigiKey','McMaster-Carr','Grainger','LCSC'].includes(btn.dataset.clSup)) {
          supSelect.value = btn.dataset.clSup;
        }
        if (catSelect && btn.dataset.clScat) catSelect.value = btn.dataset.clScat;
        if (qInput && btn.dataset.clSq) qInput.value = btn.dataset.clSq;
        this._renderBrowse();
        this.search();
      });
    });
  }


  _hasCadAsset(item) {
    const cadTypes = new Set(['glb','gltf','step','stl','obj']);
    return (Array.isArray(item?.cad_assets) && item.cad_assets.length > 0) ||
      (Array.isArray(item?.assets) && item.assets.some(a => cadTypes.has(String(a.asset_type || '').toLowerCase())));
  }

  _hasEcadAsset(item) {
    const ecadTypes = new Set(['footprint','symbol','pcb_footprint','schematic_symbol']);
    return Array.isArray(item?.assets) &&
      item.assets.some(a => ecadTypes.has(String(a.asset_type || '').toLowerCase()));
  }

  _parseDimensionsMm(item) {
    const text = [
      item?.name, item?.manufacturer_part_number, item?.description, item?.category,
      JSON.stringify(item?.parameters || item?.specs || {})
    ].filter(Boolean).join(' ');
    const isRound = /\b(bearing|6004|608|620[0-9]|shaft|collar|bushing|spacer|bolt|screw|shcs|stud|rod|pipe|tube|washer|nut|cap(acitor)?)\b/i.test(text);
    const toMm = (val, unit) => {
      const n = parseFloat(val);
      if (!Number.isFinite(n) || n <= 0) return null;
      const u = (unit || 'mm').toLowerCase();
      if (u === 'in' || u === '"' || u.startsWith('inch')) return n * 25.4;
      if (u === 'cm') return n * 10;
      return n;
    };
    const m = text.match(/(\d+(?:\.\d+)?)\s*(mm|cm|in|")?\s*[x×]\s*(\d+(?:\.\d+)?)\s*(mm|cm|in|")?\s*[x×]\s*(\d+(?:\.\d+)?)\s*(mm|cm|in|")?/i);
    if (m) {
      const u = m[6] || m[4] || m[2] || 'mm';
      const a = toMm(m[1], m[2] || u), b = toMm(m[3], m[4] || u), c = toMm(m[5], m[6] || u);
      if (isRound && a && b && c) return { shape: 'cylinder', outer_diameter_mm: Math.max(a,b), inner_diameter_mm: Math.min(a,b), length_mm: c, source: 'parsed_3d' };
      if (a && b && c) return { shape: 'box', length_mm: a, width_mm: b, height_mm: c, source: 'parsed_3d' };
    }
    const presets = [
      [/\b6004\b/i, { shape: 'cylinder', outer_diameter_mm: 42, inner_diameter_mm: 20, length_mm: 12, source: 'known_part' }],
      [/\b608\b/i,  { shape: 'cylinder', outer_diameter_mm: 22, inner_diameter_mm: 8,  length_mm: 7,  source: 'known_part' }],
      [/\bTO-?247\b/i, { shape: 'box', length_mm: 15.9, width_mm: 5.0, height_mm: 20.9, source: 'package_default' }],
      [/\bTO-?263|D2PAK\b/i, { shape: 'box', length_mm: 10.2, width_mm: 4.5, height_mm: 15.2, source: 'package_default' }],
      [/\bSOIC-?8\b/i, { shape: 'box', length_mm: 4.9, width_mm: 1.75, height_mm: 3.9, source: 'package_default' }],
      [/\bM4\b.*(SHCS|screw|bolt)/i, { shape: 'cylinder', outer_diameter_mm: 7.0, inner_diameter_mm: 0, length_mm: 16.0, source: 'package_default' }],
    ];
    for (const [re, dims] of presets) if (re.test(text)) return dims;
    return isRound
      ? { shape: 'cylinder', outer_diameter_mm: 20, inner_diameter_mm: 0, length_mm: 15, source: 'fallback' }
      : { shape: 'box', length_mm: 15, width_mm: 10, height_mm: 5, source: 'fallback' };
  }

  _insertIntoScene(item, forceProxy = false) {
    if (!item) return;
    if (!forceProxy) {
      const status = this.dialog?.querySelector('[data-cl-status]');
      if (status) status.textContent = 'Real CAD must be loaded through a verified supplier/local CAD importer. No proxy was substituted.';
      return;
    }
    const dims = this._parseDimensionsMm(item);
    window.dispatchEvent(new CustomEvent('gp3d:place-component-proxy', {
      detail: {
        id: item.component_id || item.id,
        name: `${item.name || item.manufacturer_part_number || 'Part'} [Proxy]`,
        supplier: item.supplier || 'local',
        mpn: item.manufacturer_part_number || item.mcmaster_part_number || '',
        is_proxy: true,
        approximate: true,
        dimensions: dims,
      }
    }));
    const status = this.dialog?.querySelector('[data-cl-status]');
    if (status) status.textContent = `Placed approximate ${dims.shape} proxy for ${item.name || item.manufacturer_part_number || item.mcmaster_part_number}. This is not manufacturer CAD.`;
  }


  async _registerProxyPlaceholder(item) {
    if (!item?.component_id) return;
    const dims = this._parseDimensionsMm(item);
    await this.request(`/components/${encodeURIComponent(item.component_id)}/assets`, {
      method: 'POST',
      body: JSON.stringify({
        asset_type: dims.shape === 'cylinder' ? 'stl' : 'obj',
        source_provider: 'proxy_generator',
        license_status: 'unknown',
        verification_status: 'unverified',
        notes: `Approximate ${dims.shape} placeholder (${JSON.stringify(dims)})`,
      }),
    });
    await this._detail(item.component_id);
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

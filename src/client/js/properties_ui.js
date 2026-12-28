import { getLinearUnit, setLinearUnit } from './unit_preferences.js';

/**
 * GeoParametric3D Editable Property Inspector & Metrology Subsystem (Right Drawer).
 * Supports two-way parameter synchronization for units, position, dimensions, transforms, physics, and PBR materials.
 * Section 4.2 of Master Architectural Specification (paper.md).
 */

export class PropertiesUI {
  constructor(containerId = 'props-content', options = {}) {
    this.container = typeof containerId === 'string' ? document.getElementById(containerId) : containerId;
    this.onChange = options.onChange || (() => {});

    this.activePartId = 'part_001';
    this.state = {
      part_id: 'part_001',
      units: getLinearUnit(),
      position: [0.0, 0.0, 0.0],
      dimensions: [304.8, 304.8, 304.8],
      scale: [1.0, 1.0, 1.0],
      rotation: [0.0, 0.0, 0.0],
      material: 'Structural Steel',
      density: 7.85,
      pbrColor: '#2080f0',
      opacity: 1.0,
      metallic: 0.8,
      roughness: 0.3,
    };

    this.render();
  }

  setPart(partData) {
    if (!partData) return;
    this.activePartId = partData.part_id || this.activePartId;
    this.state.part_id = this.activePartId;
    if (partData.dimensions_mm) this.state.dimensions = [...partData.dimensions_mm];
    else if (partData.dimensions) this.state.dimensions = [...partData.dimensions];
    if (partData.position_mm) this.state.position = [...partData.position_mm];
    else if (partData.position) this.state.position = [...partData.position];
    if (partData.rotation_deg) this.state.rotation = [...partData.rotation_deg];
    else if (partData.rotation) this.state.rotation = [...partData.rotation];
    if (partData.scale) this.state.scale = [...partData.scale];
    if (partData.material) this.state.material = partData.material;
    if (partData.density) this.state.density = partData.density;
    const pr = partData.params || {};
    if (pr.opacity !== undefined) this.state.opacity = Number(pr.opacity);
    if (pr.color_hex) this.state.pbrColor = String(pr.color_hex);
    if (pr.metallic !== undefined) this.state.metallic = Number(pr.metallic);
    if (pr.roughness !== undefined) this.state.roughness = Number(pr.roughness);
    this.render();
  }

  setPosition(x, y, z) {
    this.state.position = [parseFloat(x) || 0, parseFloat(y) || 0, parseFloat(z) || 0];
    this.render();
  }

  setDimensions(dx, dy, dz) {
    this.state.dimensions = [parseFloat(dx) || 0, parseFloat(dy) || 0, parseFloat(dz) || 0];
    this.render();
  }

  updateField(key, val) {
    this.state[key] = val;
    this.onChange(this.state);
  }

  render() {
    if (!this.container) return;
    const [px, py, pz] = this.state.position || [0.0, 0.0, 0.0];
    const [dx, dy, dz] = this.state.dimensions;
    const [sx, sy, sz] = this.state.scale;
    const [rx, ry, rz] = this.state.rotation;
    const unitFactor = this.state.units === 'in' ? (1.0 / 25.4) : (this.state.units === 'ft' ? (1.0 / 304.8) : 1.0);
    const decimals = this.state.units === 'mm' ? 1 : 3;
    const fmtLen = (mmVal) => (mmVal * unitFactor).toFixed(decimals);
    const volCm3 = ((dx * dy * dz) / 1000.0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const volIn3 = ((dx * dy * dz) / 16387.064).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const areaCm2 = (2 * (dx * dy + dy * dz + dz * dx) / 100.0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });

    this.container.innerHTML = `
      <div class="property-row"><span>Units</span>
        <select id="prop-unit-select" class="prop-input" style="width:90px; background:var(--bg-button);">
          <option value="mm" ${this.state.units === 'mm' ? 'selected' : ''}>mm (Metric)</option>
          <option value="in" ${this.state.units === 'in' ? 'selected' : ''}>in (Imperial)</option>
          <option value="ft" ${this.state.units === 'ft' ? 'selected' : ''}>ft (Feet)</option>
        </select>
      </div>

      <div class="drawer-title" style="margin-top: 6px;">Position (X, Y, Z)</div>
      <div class="form-row"><label>Pos X (${this.state.units})</label><input type="number" step="any" id="prop-pos-x" value="${fmtLen(px)}" style="width:90px;" /></div>
      <div class="form-row"><label>Pos Y (${this.state.units})</label><input type="number" step="any" id="prop-pos-y" value="${fmtLen(py)}" style="width:90px;" /></div>
      <div class="form-row"><label>Pos Z (${this.state.units})</label><input type="number" step="any" id="prop-pos-z" value="${fmtLen(pz)}" style="width:90px;" /></div>

      <div class="drawer-title" style="margin-top: 6px;">Dimensions (X, Y, Z)</div>
      <div class="form-row"><label>Dim X (${this.state.units})</label><input type="number" step="any" id="prop-dim-x" value="${fmtLen(dx)}" style="width:90px;" /></div>
      <div class="form-row"><label>Dim Y (${this.state.units})</label><input type="number" step="any" id="prop-dim-y" value="${fmtLen(dy)}" style="width:90px;" /></div>
      <div class="form-row"><label>Dim Z (${this.state.units})</label><input type="number" step="any" id="prop-dim-z" value="${fmtLen(dz)}" style="width:90px;" /></div>
      <div class="property-row"><span>Volume</span><span>${volIn3} in³ (${volCm3} cm³)</span></div>
      <div class="property-row"><span>Surface Area</span><span>${areaCm2} cm²</span></div>

      <div class="drawer-title" style="margin-top: 8px;">Scale (X, Y, Z)</div>
      <div class="form-row"><label>Scale X</label><input type="number" step="0.1" id="prop-scale-x" value="${sx}" style="width:90px;" /></div>
      <div class="form-row"><label>Scale Y</label><input type="number" step="0.1" id="prop-scale-y" value="${sy}" style="width:90px;" /></div>
      <div class="form-row"><label>Scale Z</label><input type="number" step="0.1" id="prop-scale-z" value="${sz}" style="width:90px;" /></div>

      <div class="drawer-title" style="margin-top: 8px;">Rotation Angles (°)</div>
      <div class="form-row"><label>Rot X (°)</label><input type="number" step="5" id="prop-rot-x" value="${rx}" style="width:90px;" /></div>
      <div class="form-row"><label>Rot Y (°)</label><input type="number" step="5" id="prop-rot-y" value="${ry}" style="width:90px;" /></div>
      <div class="form-row"><label>Rot Z (°)</label><input type="number" step="5" id="prop-rot-z" value="${rz}" style="width:90px;" /></div>

      <div class="drawer-title" style="margin-top: 8px;">Materials & Physicals</div>
      <div class="form-row"><label>Material</label>
        <select id="prop-mat-select" style="background:var(--bg-button); color:var(--text-main); border:1px solid var(--border-panel); font-size:11px; width:145px;">
          ${[
            'Structural Steel','Spring Steel 5160','Case-Hardened Steel 8620',
            'Aluminum 6061-T6','Aluminum 7075-T6','Aluminum 5052-H32','Aluminum 2024-T3','Cast Aluminum A356',
            'Titanium Ti-6Al-4V','Brass C360',
            'Delrin POM','ABS','Nylon 6/6 PA66','Polycarbonate PC','HDPE','UHMW-PE','PTFE Teflon','TPU 95A Elastomer',
            'Custom Material'
          ].map((m) => `<option value="${m}" ${this.state.material === m ? 'selected' : ''}>${m}</option>`).join('')}
        </select>
      </div>
      <div class="form-row"><label>Density (g/cm³)</label><input type="number" step="0.1" id="prop-density-input" value="${this.state.density}" style="width:90px;" /></div>

      <div class="drawer-title" style="margin-top: 8px;">Appearance & Shading</div>
      <div class="form-row"><label>Base Color</label><input type="color" id="prop-color-picker" value="${this.state.pbrColor}" style="width:50px; height:24px; border:none; background:none; cursor:pointer;" /></div>
      <div class="form-row"><label>Transparency / Opacity</label><input type="range" min="0" max="1" step="0.05" id="prop-opacity" value="${this.state.opacity}" style="width:100px;" /><span id="prop-opacity-val" style="font-size:10px; width:30px; text-align:right;">${Math.round(this.state.opacity * 100)}%</span></div>
      <div class="form-row"><label>Metallic</label><input type="range" min="0" max="1" step="0.05" id="prop-metallic" value="${this.state.metallic}" style="width:100px;" /></div>
      <div class="form-row"><label>Roughness</label><input type="range" min="0" max="1" step="0.05" id="prop-roughness" value="${this.state.roughness}" style="width:100px;" /></div>
    `;

    this._bindEvents();
  }

  _bindEvents() {
    const unitSel = document.getElementById('prop-unit-select');
    if (unitSel) {
      unitSel.onchange = (e) => {
        this.state.units = setLinearUnit(e.target.value);
        this.render();
      };
    }

    ['x', 'y', 'z'].forEach((axis, idx) => {
      const posIn = document.getElementById(`prop-pos-${axis}`);
      if (posIn) {
        posIn.onchange = (e) => {
          const unitToMm = this.state.units === 'in' ? 25.4 : (this.state.units === 'ft' ? 304.8 : 1.0);
          this.state.position[idx] = (parseFloat(e.target.value) || 0.0) * unitToMm;
          this.onChange(this.state);
        };
      }
      const dimIn = document.getElementById(`prop-dim-${axis}`);
      if (dimIn) {
        dimIn.onchange = (e) => {
          const unitToMm = this.state.units === 'in' ? 25.4 : (this.state.units === 'ft' ? 304.8 : 1.0);
          this.state.dimensions[idx] = (parseFloat(e.target.value) || 1.0) * unitToMm;
          this.onChange(this.state);
        };
      }
      const scaleIn = document.getElementById(`prop-scale-${axis}`);
      if (scaleIn) {
        scaleIn.oninput = (e) => {
          this.state.scale[idx] = parseFloat(e.target.value) || 1.0;
          this.onChange(this.state);
        };
      }
      const rotIn = document.getElementById(`prop-rot-${axis}`);
      if (rotIn) {
        rotIn.oninput = (e) => {
          this.state.rotation[idx] = parseFloat(e.target.value) || 0.0;
          this.onChange(this.state);
        };
      }
    });

    const matSel = document.getElementById('prop-mat-select');
    if (matSel) {
      matSel.onchange = (e) => {
        const val = e.target.value;
        this.state.material = val;
        const presets = {
          'Structural Steel':        { d: 7.85, c: '#8c99a6', m: 0.85, r: 0.36, o: 1.0, ch: false },
          'Spring Steel 5160':       { d: 7.85, c: '#4f5d75', m: 0.90, r: 0.28, o: 1.0, ch: false },
          'Case-Hardened Steel 8620':{ d: 7.87, c: '#5c6b7a', m: 0.95, r: 0.20, o: 1.0, ch: true },
          'Aluminum 6061-T6':        { d: 2.70, c: '#c8d1da', m: 0.88, r: 0.26, o: 1.0, ch: false },
          'Aluminum 7075-T6':        { d: 2.81, c: '#bcc6d0', m: 0.90, r: 0.22, o: 1.0, ch: false },
          'Aluminum 5052-H32':       { d: 2.68, c: '#cfd6dd', m: 0.84, r: 0.32, o: 1.0, ch: false },
          'Aluminum 2024-T3':        { d: 2.78, c: '#c2cbd4', m: 0.89, r: 0.24, o: 1.0, ch: false },
          'Cast Aluminum A356':      { d: 2.68, c: '#aeb6bf', m: 0.72, r: 0.50, o: 1.0, ch: false },
          'Titanium Ti-6Al-4V':      { d: 4.43, c: '#8b8780', m: 0.88, r: 0.30, o: 1.0, ch: false },
          'Brass C360':              { d: 8.50, c: '#d9ae40', m: 0.92, r: 0.24, o: 1.0, ch: false },
          'Delrin POM':              { d: 1.42, c: '#ecebe6', m: 0.04, r: 0.55, o: 1.0, ch: false },
          'ABS':                     { d: 1.04, c: '#475569', m: 0.02, r: 0.62, o: 1.0, ch: false },
          'Nylon 6/6 PA66':          { d: 1.14, c: '#dfd9c8', m: 0.03, r: 0.58, o: 1.0, ch: false },
          'Polycarbonate PC':        { d: 1.20, c: '#cfe8f7', m: 0.05, r: 0.14, o: 0.58, ch: false },
          'HDPE':                    { d: 0.95, c: '#d5dde5', m: 0.02, r: 0.70, o: 1.0, ch: false },
          'UHMW-PE':                 { d: 0.93, c: '#f1f5f9', m: 0.02, r: 0.66, o: 1.0, ch: false },
          'PTFE Teflon':             { d: 2.20, c: '#f8fafc', m: 0.01, r: 0.34, o: 1.0, ch: false },
          'TPU 95A Elastomer':       { d: 1.21, c: '#334155', m: 0.01, r: 0.82, o: 1.0, ch: false }
        };
        const p = presets[val];
        if (p) {
          this.state.density = p.d;
          this.state.pbrColor = p.c;
          this.state.metallic = p.m;
          this.state.roughness = p.r;
          this.state.opacity = p.o;
          this.state.caseHardened = p.ch;
        }
        this.render();
        this.onChange(this.state);
      };
    }

    const densityIn = document.getElementById('prop-density-input');
    if (densityIn) {
      densityIn.oninput = (e) => this.updateField('density', parseFloat(e.target.value) || 1.0);
    }

    const colorPicker = document.getElementById('prop-color-picker');
    if (colorPicker) {
      colorPicker.oninput = (e) => this.updateField('pbrColor', e.target.value);
    }

    const opacityIn = document.getElementById('prop-opacity');
    const opacityVal = document.getElementById('prop-opacity-val');
    if (opacityIn) {
      opacityIn.oninput = (e) => {
        const op = parseFloat(e.target.value);
        if (opacityVal) opacityVal.textContent = `${Math.round(op * 100)}%`;
        this.updateField('opacity', op);
      };
    }

    const metallicIn = document.getElementById('prop-metallic');
    if (metallicIn) {
      metallicIn.oninput = (e) => this.updateField('metallic', parseFloat(e.target.value));
    }

    const roughnessIn = document.getElementById('prop-roughness');
    if (roughnessIn) {
      roughnessIn.oninput = (e) => this.updateField('roughness', parseFloat(e.target.value));
    }
  }
}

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
      units: 'mm',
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
        <select id="prop-mat-select" style="background:var(--bg-button); color:var(--text-main); border:1px solid var(--border-panel); font-size:11px; width:130px;">
          <option value="Structural Steel" ${this.state.material === 'Structural Steel' ? 'selected' : ''}>Structural Steel</option>
          <option value="Aluminum 6061-T6" ${this.state.material === 'Aluminum 6061-T6' ? 'selected' : ''}>Aluminum 6061-T6</option>
          <option value="Titanium Ti-6Al-4V" ${this.state.material === 'Titanium Ti-6Al-4V' ? 'selected' : ''}>Titanium Ti-6Al-4V</option>
          <option value="Delrin POM" ${this.state.material === 'Delrin POM' ? 'selected' : ''}>Delrin POM</option>
          <option value="Custom Material" ${this.state.material === 'Custom Material' ? 'selected' : ''}>Custom Material</option>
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
        this.state.units = e.target.value;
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
        if (val === 'Structural Steel') this.state.density = 7.85;
        else if (val === 'Aluminum 6061-T6') this.state.density = 2.70;
        else if (val === 'Titanium Ti-6Al-4V') this.state.density = 4.43;
        else if (val === 'Delrin POM') this.state.density = 1.42;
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

/**
 * GeoParametric3D Dynamic Action Pane UI Controller.
 * Generates dynamic parameter dialogue panels for all 80 registered tool commands,
 * synchronizes two-way numerical inputs with interactive 3D viewport gizmos/construction lines,
 * and dispatches transactional mutations to the ASGI server.
 */

export class ActionPaneUI {
  constructor(containerId = 'action-pane-container') {
    this.container = typeof containerId === 'string' ? document.getElementById(containerId) : containerId;
    this.activeTool = null;
    this.activeParams = {};
    this.onParamChange = () => {};
    this.onExecute = () => {};
    this.onCancel = () => {};
  }

  onSelectionChanged(selectedEntities) {
    if (selectedEntities && selectedEntities.length > 0) {
      const first = selectedEntities[0];
      const name = first.subEntityId || first.entityId || 'Selected Entity';
      const rawType = first.primitiveType || first.type || 'entity';
      const typeStr = String(rawType).toUpperCase();

      if (!this.activeTool && this.container) {
        this.container.innerHTML = `<div class="pane-placeholder">Selected [${typeStr}]: <strong>${name}</strong> (${selectedEntities.length} item(s))</div>`;
      }
    } else if (!this.activeTool && this.container) {
      this.container.innerHTML = '<div class="pane-placeholder">No Active Tool Operation</div>';
    }
  }

  mountToolForm(tool, initialParams = {}) {
    this.activeTool = tool;
    this.activeParams = { ...initialParams };
    if (!this.container) return;
    this.container.innerHTML = '';

    const form = document.createElement('div');
    form.className = 'action-form';

    const header = document.createElement('div');
    header.className = 'action-title';
    header.innerHTML = `<span>⚙ ${tool.label || tool.name || tool.command}</span>`;
    form.appendChild(header);

    const schema = tool.schema && tool.schema.length > 0 
      ? tool.schema 
      : this.getSchemaForTool(tool.command || tool.id);

    if (schema.length === 0) {
      const note = document.createElement('div');
      note.className = 'form-row';
      note.style.justifyContent = 'center';
      note.style.color = 'var(--text-muted)';
      note.textContent = 'Instant single-shot operation';
      form.appendChild(note);
    } else {
      schema.forEach((field) => {
        const row = document.createElement('div');
        row.className = 'form-row';

        const label = document.createElement('label');
        label.textContent = field.label;
        label.htmlFor = `input-${field.key}`;

        let input;
        const currentVal = this.activeParams[field.key] ?? field.default;
        this.activeParams[field.key] = currentVal;

        if (field.type === 'select' && Array.isArray(field.options)) {
          input = document.createElement('select');
          input.id = `input-${field.key}`;
          input.style.background = 'var(--bg-button)';
          input.style.border = '1px solid var(--border-panel)';
          input.style.color = 'var(--text-main)';
          input.style.borderRadius = '3px';
          input.style.padding = '2px 4px';
          input.style.fontSize = '11px';
          input.style.width = '120px';

          field.options.forEach((opt) => {
            const optEl = document.createElement('option');
            optEl.value = opt;
            optEl.textContent = opt;
            if (opt === currentVal) optEl.selected = true;
            input.appendChild(optEl);
          });

          input.addEventListener('change', (e) => {
            this.activeParams[field.key] = e.target.value;
            this.onParamChange(field.key, e.target.value, this.activeParams);
          });
        } else if (field.type === 'boolean') {
          input = document.createElement('input');
          input.type = 'checkbox';
          input.id = `input-${field.key}`;
          input.checked = !!currentVal;
          input.style.width = 'auto';
          input.addEventListener('change', (e) => {
            this.activeParams[field.key] = e.target.checked;
            this.onParamChange(field.key, e.target.checked, this.activeParams);
          });
        } else if (field.type === 'range') {
          const wrap = document.createElement('div');
          wrap.style.display = 'flex';
          wrap.style.alignItems = 'center';
          wrap.style.gap = '6px';
          wrap.style.width = '140px';
          const slider = document.createElement('input');
          slider.type = 'range';
          slider.id = `input-${field.key}`;
          slider.min = field.min !== undefined ? String(field.min) : '0';
          slider.max = field.max !== undefined ? String(field.max) : '1';
          slider.step = field.step !== undefined ? String(field.step) : '0.05';
          slider.value = String(currentVal);
          slider.style.flex = '1';
          slider.style.cursor = 'pointer';
          const valBadge = document.createElement('span');
          valBadge.id = `val-${field.key}`;
          valBadge.style.fontSize = '10px';
          valBadge.style.fontFamily = 'ui-monospace, SFMono-Regular, Menlo, monospace';
          valBadge.style.minWidth = '38px';
          valBadge.style.textAlign = 'right';
          valBadge.style.color = 'var(--accent-color)';
          const fmtVal = (v) => {
            const num = Number(v);
            if (!Number.isFinite(num)) return String(v);
            return (field.step && Number(field.step) >= 1) ? `${num.toFixed(0)}°` : num.toFixed(2);
          };
          valBadge.textContent = fmtVal(currentVal);
          slider.addEventListener('input', (e) => {
            const parsed = parseFloat(e.target.value);
            const finalVal = Number.isFinite(parsed) ? parsed : 0;
            this.activeParams[field.key] = finalVal;
            valBadge.textContent = fmtVal(finalVal);
            this.onParamChange(field.key, finalVal, this.activeParams);
          });
          wrap.appendChild(slider);
          wrap.appendChild(valBadge);
          row.appendChild(label);
          row.appendChild(wrap);
          form.appendChild(row);
          return;
        } else if (field.type === 'color') {
          input = document.createElement('input');
          input.type = 'color';
          input.id = `input-${field.key}`;
          input.value = /^#[0-9a-fA-F]{6}$/.test(String(currentVal)) ? String(currentVal) : '#4a7ab0';
          input.style.width = '48px';
          input.style.height = '22px';
          input.style.padding = '0';
          input.style.border = '1px solid var(--border-panel)';
          input.style.borderRadius = '3px';
          input.style.cursor = 'pointer';
          input.addEventListener('input', (e) => {
            this.activeParams[field.key] = e.target.value;
            this.onParamChange(field.key, e.target.value, this.activeParams);
          });
        } else {
          input = document.createElement('input');
          input.type = field.type || 'number';
          input.id = `input-${field.key}`;
          input.step = field.step || '1.0';
          input.value = currentVal;
          input.addEventListener('input', (e) => {
            const parsed = field.type === 'number' ? (parseFloat(e.target.value) || 0) : e.target.value;
            this.activeParams[field.key] = parsed;
            this.onParamChange(field.key, parsed, this.activeParams);
          });
        }

        row.appendChild(label);
        row.appendChild(input);
        form.appendChild(row);
      });
    }

    // Action buttons (Commit / Cancel)
    const btnRow = document.createElement('div');
    btnRow.className = 'action-button-row';

    const commitBtn = document.createElement('button');
    commitBtn.textContent = 'Commit Operation';
    commitBtn.className = 'btn-action-commit';
    commitBtn.onclick = () => {
      const payload = this.getFormData(schema);
      this.onExecute(payload);
    };

    const cancelBtn = document.createElement('button');
    cancelBtn.textContent = 'Cancel';
    cancelBtn.className = 'btn-action-cancel';
    cancelBtn.onclick = () => {
      this.unmount();
      this.onCancel();
    };

    btnRow.appendChild(commitBtn);
    btnRow.appendChild(cancelBtn);
    form.appendChild(btnRow);
    this.container.appendChild(form);
  }

  unmount() {
    this.activeTool = null;
    this.activeParams = {};
    if (this.container) {
      this.container.innerHTML = '<div class="pane-placeholder">No Active Tool Operation</div>';
    }
  }

  updateFromGizmoDelta(paramKey, value) {
    if (!this.activeTool) return;
    const el = document.getElementById(`input-${paramKey}`);
    if (el) {
      el.value = typeof value === 'number' ? value.toFixed(2) : value;
      this.activeParams[paramKey] = value;
    }
  }

  getFormData(schema) {
    const data = {};
    if (!Array.isArray(schema)) return this.activeParams;
    schema.forEach((f) => {
      const el = document.getElementById(`input-${f.key}`);
      if (!el) {
        data[f.key] = this.activeParams[f.key] ?? f.default;
      } else if (f.type === 'boolean') {
        data[f.key] = el.checked;
      } else if (f.type === 'number' || f.type === 'range') {
        const parsed = parseFloat(el.value);
        data[f.key] = Number.isFinite(parsed) ? parsed : 0;
      } else {
        data[f.key] = el.value;
      }
    });
    return data;
  }

  getSchemaForTool(cmd) {
    switch (cmd) {
      case 'FEATURE_EXTRUDE':
      case 'btn-feat-extrude':
        return [
          { key: 'distance_mm', label: 'Distance (mm)', type: 'number', default: 50.0, step: 1.0 },
          { key: 'draft_angle_deg', label: 'Draft Angle (°)', type: 'number', default: 0.0, step: 0.5 },
        ];
      case 'FEATURE_REVOLVE':
      case 'btn-feat-revolve':
        return [
          { key: 'angle_deg', label: 'Angle (°)', type: 'number', default: 360.0, step: 5.0 },
        ];
      case 'PRIMITIVE_BOX':
      case 'btn-solid-box':
        return [
          { key: 'size', label: 'Side (mm)', type: 'number', default: 304.8, step: 1.0 },
          { key: 'width_mm', label: 'Width (mm)', type: 'number', default: 304.8, step: 1.0 },
          { key: 'height_mm', label: 'Height (mm)', type: 'number', default: 304.8, step: 1.0 },
          { key: 'depth_mm', label: 'Depth (mm)', type: 'number', default: 304.8, step: 1.0 },
        ];
      case 'PRIMITIVE_CYLINDER':
      case 'btn-solid-cylinder':
        return [
          { key: 'radius_mm', label: 'Radius (mm)', type: 'number', default: 100.0, step: 5.0 },
          { key: 'height_mm', label: 'Height (mm)', type: 'number', default: 200.0, step: 10.0 },
        ];
      case 'PRIMITIVE_SPHERE':
      case 'btn-solid-sphere':
        return [
          { key: 'radius_mm', label: 'Radius (mm)', type: 'number', default: 120.0, step: 5.0 },
        ];
      case 'FEATURE_FILLET':
      case 'btn-feat-fillet':
        return [
          { key: 'radius_mm', label: 'Fillet Radius (mm)', type: 'number', default: 10.0, step: 1.0 },
        ];
      case 'FEATURE_CHAMFER':
      case 'btn-feat-chamfer':
        return [
          { key: 'distance_mm', label: 'Chamfer Dist (mm)', type: 'number', default: 5.0, step: 0.5 },
          { key: 'angle_deg', label: 'Angle (°)', type: 'number', default: 45.0, step: 1.0 },
        ];
      case 'FEATURE_SHELL':
      case 'btn-feat-shell':
        return [
          { key: 'thickness_mm', label: 'Wall Thickness (mm)', type: 'number', default: 3.0, step: 0.5 },
        ];
      case 'FEATURE_HOLE':
      case 'btn-feat-hole':
        return [
          { key: 'diameter_mm', label: 'Hole Dia (mm)', type: 'number', default: 12.0, step: 1.0 },
          { key: 'depth_mm', label: 'Depth (mm)', type: 'number', default: 30.0, step: 5.0 },
        ];
      default:
        return [
          { key: 'value', label: 'Parameter Value', type: 'number', default: 10.0, step: 1.0 }
        ];
    }
  }
}

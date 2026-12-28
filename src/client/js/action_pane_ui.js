/**
 * GeoParametric3D Dynamic Contextual Action Pane UI Controller (v1.14).
 * Provides a single unified workflow surface for ALL toolbar button behaviors:
 *   - Typed parameter forms for 'action_pane' tools (category badge, behavior pill, hotkey, tooltip)
 *   - Structured metric/result cards for inspections, CNC G-code, and mesh operations
 *   - Lightweight status banners for 'instant', 'toggle', 'modal', and 'playback' actions
 */

export class ActionPaneUI {
  constructor(containerId = 'action-pane-container') {
    this.container = typeof containerId === 'string' ? document.getElementById(containerId) : containerId;
    this.activeTool = null;
    this.activeParams = {};
    this.onParamChange = () => {};
    this.onExecute = () => {};
    this.onCancel = () => {};
    this.onRequestOpen = () => {};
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

  _escapeHtml(s) {
    return String(s ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  _buildHeader(tool) {
    const header = document.createElement('div');
    header.className = 'action-title';
    header.style.display = 'flex';
    header.style.flexDirection = 'column';
    header.style.gap = '4px';

    const topRow = document.createElement('div');
    topRow.style.display = 'flex';
    topRow.style.alignItems = 'center';
    topRow.style.justifyContent = 'space-between';
    topRow.style.gap = '6px';

    const titleSpan = document.createElement('span');
    titleSpan.textContent = `⚙ ${tool.label || tool.name || tool.command}`;
    titleSpan.style.fontWeight = '600';
    topRow.appendChild(titleSpan);

    const badgeRow = document.createElement('div');
    badgeRow.style.display = 'flex';
    badgeRow.style.alignItems = 'center';
    badgeRow.style.gap = '4px';

    if (tool.category) {
      const catBadge = document.createElement('span');
      catBadge.textContent = tool.category;
      catBadge.style.cssText = 'font-size:9px;padding:1px 5px;border-radius:3px;background:rgba(56,189,248,0.16);color:#7dd3fc;border:1px solid rgba(56,189,248,0.3);';
      badgeRow.appendChild(catBadge);
    }

    if (tool.hotkey) {
      const hkBadge = document.createElement('span');
      hkBadge.textContent = tool.hotkey;
      hkBadge.style.cssText = 'font-size:9px;padding:1px 5px;border-radius:3px;background:rgba(255,255,255,0.08);color:var(--text-muted);font-family:ui-monospace,monospace;';
      badgeRow.appendChild(hkBadge);
    }

    topRow.appendChild(badgeRow);
    header.appendChild(topRow);

    if (tool.tooltip) {
      const tip = document.createElement('div');
      tip.textContent = tool.tooltip;
      tip.style.cssText = 'font-size:10px;color:var(--text-muted);line-height:1.35;font-weight:400;';
      header.appendChild(tip);
    }

    return header;
  }

  mountToolForm(tool, initialParams = {}) {
    this.activeTool = tool;
    this.activeParams = { ...initialParams };
    this.onRequestOpen(tool);
    if (!this.container) return;
    this.container.innerHTML = '';

    const form = document.createElement('div');
    form.className = 'action-form';
    form.appendChild(this._buildHeader(tool));

    const schema = (tool.schema && tool.schema.length > 0)
      ? tool.schema
      : this.getSchemaForTool(tool.command || tool.id);

    if (schema.length === 0) {
      const note = document.createElement('div');
      note.className = 'form-row';
      note.style.justifyContent = 'center';
      note.style.color = 'var(--text-muted)';
      note.textContent = 'Ready to execute on the active part.';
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
          input.style.cssText = 'background:var(--bg-button);border:1px solid var(--border-panel);color:var(--text-main);border-radius:3px;padding:2px 4px;font-size:11px;width:130px;';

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
          wrap.style.cssText = 'display:flex;align-items:center;gap:6px;width:140px;';
          const slider = document.createElement('input');
          slider.type = 'range';
          slider.id = `input-${field.key}`;
          slider.min = field.min !== undefined ? String(field.min) : '0';
          slider.max = field.max !== undefined ? String(field.max) : '1';
          slider.step = field.step !== undefined ? String(field.step) : '0.05';
          slider.value = String(currentVal);
          slider.style.cssText = 'flex:1;cursor:pointer;';
          const valBadge = document.createElement('span');
          valBadge.id = `val-${field.key}`;
          valBadge.style.cssText = 'font-size:10px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;min-width:38px;text-align:right;color:var(--accent-color);';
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
          input.style.cssText = 'width:48px;height:22px;padding:0;border:1px solid var(--border-panel);border-radius:3px;cursor:pointer;';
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

    const resultSlot = document.createElement('div');
    resultSlot.id = 'action-pane-result-slot';
    form.appendChild(resultSlot);

    const btnRow = document.createElement('div');
    btnRow.className = 'action-button-row';

    const commitBtn = document.createElement('button');
    commitBtn.textContent = 'Commit Operation';
    commitBtn.className = 'btn-action-commit';
    commitBtn.onclick = () => {
      if (commitBtn.dataset.committed === '1') return;
      const cmd = (tool && (tool.command || tool.id)) || '';
      const isPrimitive = cmd.startsWith('CREATE_') || cmd.startsWith('PRIMITIVE_') || cmd.startsWith('PRIM_') || cmd.startsWith('btn-prim-');
      const payload = this.getFormData(schema);
      if (isPrimitive) {
        commitBtn.dataset.committed = '1';
        commitBtn.disabled = true;
      }
      this.onExecute(payload);
      if (isPrimitive) {
        this.unmount();
      }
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

  showStatus(toolOrTitle, message, level = 'info') {
    if (!this.container) return;
    const isErr = level === 'error';
    const isOk = level === 'success';
    const borderCol = isErr ? 'rgba(239,68,68,0.45)' : (isOk ? 'rgba(16,185,129,0.45)' : 'rgba(56,189,248,0.35)');
    const bgCol = isErr ? 'rgba(239,68,68,0.10)' : (isOk ? 'rgba(16,185,129,0.10)' : 'rgba(56,189,248,0.08)');
    const title = typeof toolOrTitle === 'string' ? toolOrTitle : (toolOrTitle?.label || toolOrTitle?.command || 'Action');
    const slot = this.container.querySelector('#action-pane-result-slot');
    const html = `<div style="margin-top:6px;padding:7px 9px;border-radius:5px;border:1px solid ${borderCol};background:${bgCol};font-size:11px;line-height:1.4;">
      <strong style="display:block;margin-bottom:2px;">${this._escapeHtml(title)}</strong>
      <span style="color:var(--text-main);opacity:0.92;">${this._escapeHtml(message)}</span>
    </div>`;
    if (slot) {
      slot.innerHTML = html;
    } else if (!this.activeTool) {
      this.container.innerHTML = `<div class="action-form">${html}</div>`;
    }
  }

  showResult({ title, message, metrics = null, codeText = null, downloadName = null }) {
    if (!this.container) return;
    this.onRequestOpen(this.activeTool);
    let rowsHtml = '';
    if (metrics && typeof metrics === 'object') {
      rowsHtml = '<div style="display:grid;grid-template-columns:1fr auto;gap:4px 10px;margin-top:6px;font-size:11px;">' +
        Object.entries(metrics).map(([k, v]) =>
          `<span style="color:var(--text-muted);">${this._escapeHtml(k)}</span><span style="font-family:ui-monospace,monospace;text-align:right;color:var(--accent-color);">${this._escapeHtml(v)}</span>`
        ).join('') +
        '</div>';
    }
    let codeHtml = '';
    if (codeText) {
      codeHtml = `<pre style="margin-top:6px;max-height:150px;overflow:auto;padding:6px;border-radius:4px;background:rgba(0,0,0,0.3);border:1px solid rgba(255,255,255,0.08);font-size:10px;font-family:ui-monospace,monospace;white-space:pre;">${this._escapeHtml(codeText)}</pre>`;
    }
    const card = document.createElement('div');
    card.style.cssText = 'margin-top:6px;padding:8px 10px;border-radius:5px;border:1px solid rgba(16,185,129,0.4);background:rgba(16,185,129,0.08);font-size:11px;';
    card.innerHTML = `<strong style="display:block;color:#6ee7b7;margin-bottom:2px;">${this._escapeHtml(title || 'Result')}</strong>` +
      (message ? `<div style="line-height:1.35;">${this._escapeHtml(message)}</div>` : '') +
      rowsHtml + codeHtml;

    if (codeText && downloadName) {
      const dlBtn = document.createElement('button');
      dlBtn.textContent = `Download ${downloadName}`;
      dlBtn.className = 'btn-action-commit';
      dlBtn.style.marginTop = '6px';
      dlBtn.onclick = () => {
        const blob = new Blob([codeText], { type: 'text/plain;charset=utf-8' });
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = downloadName;
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 1500);
      };
      card.appendChild(dlBtn);
    }

    const slot = this.container.querySelector('#action-pane-result-slot');
    if (slot) {
      slot.innerHTML = '';
      slot.appendChild(card);
    } else {
      this.container.innerHTML = '';
      const wrap = document.createElement('div');
      wrap.className = 'action-form';
      wrap.appendChild(card);
      this.container.appendChild(wrap);
    }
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
        return [];
    }
  }
}

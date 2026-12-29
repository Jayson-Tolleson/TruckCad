import { getLinearUnit, millimetersPerUnit, millimetersToDisplay, displayToMillimeters, isMillimeterField, labelForDisplayUnit } from './unit_preferences.js';

/**
 * GeoParametric3D Dynamic Contextual Action Pane UI Controller (v1.15).
 * Provides a single unified workflow surface for ALL toolbar button behaviors:
 *   - Typed parameter forms for 'action_pane' tools (category badge, behavior pill, hotkey, tooltip)
 *   - Structured metric/result cards for inspections, CNC G-code, and mesh operations
 *   - Lightweight status banners for 'instant', 'toggle', 'modal', and 'playback' actions
 */

export class ActionPaneUI {
  constructor(containerId = 'action-pane-container') {
    this.paneView = (containerId && typeof containerId === 'object' && containerId.element) ? containerId : null;
    this.container = this.paneView
      ? this.paneView.element
      : (typeof containerId === 'string' ? document.getElementById(containerId) : containerId);
    this.activeTool = null;
    this.activeParams = {};
    this.onParamChange = () => {};
    this.onExecute = () => {};
    this.onCancel = () => {};
    this.onRequestOpen = () => {};
    this._fieldUnitScales = Object.create(null);
    this.lastExecution = null;
    this._unitPreferenceHandler = () => {
      if (!this.activeTool || !this.container?.querySelector('.action-form')) return;
      const tool = this.activeTool;
      const params = { ...this.activeParams };
      this.mountToolForm(tool, params);
    };
    if (typeof window !== 'undefined') {
      window.addEventListener('gp3d:units-changed', this._unitPreferenceHandler);
    }
  }

  _activatePane(meta = {}) {
    if (this.paneView?.activate) this.paneView.activate({ title: 'CAD / MODELING', ...meta });
  }

  onSelectionChanged(selectedEntities) {
    const activeOwner = window.gp3dContextualPaneHost?.activeOwner;
    if (activeOwner && activeOwner !== this.paneView?.owner) return;
    if (selectedEntities && selectedEntities.length > 0) {
      const first = selectedEntities[0];
      const name = first.subEntityId || first.entityId || 'Selected Entity';
      const rawType = first.primitiveType || first.type || 'entity';
      const typeStr = String(rawType).toUpperCase();

      if (!this.activeTool && this.container) {
        this._activatePane({ subtitle: 'Selection context', stateLabel: 'Selection' });
        this.container.innerHTML = `<div class="pane-placeholder">Selected [${typeStr}]: <strong>${name}</strong> (${selectedEntities.length} item(s))</div>`;
      }
    } else if (!this.activeTool && this.container) {
      this._activatePane({ subtitle: 'Ready', stateLabel: 'Idle', level: 'idle' });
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

  _buildFeatureGuide(tool) {
    const command = String(tool?.command || tool?.id || '');
    const guides = {
      FEATURE_FILLET: {
        mode: 'EDGE SELECTION',
        copy: 'Round one or more physical solid edges with a constant radius. Cylindrical surface seams are not physical edges; select the circular pocket rim instead.',
        svg: '<path d="M20 49 55 29 90 49 55 69Z"/><path d="M20 49v36l35 20 35-20V49"/><path d="M55 29v40"/><path d="M20 75q0 10 10 16" stroke="#38bdf8" stroke-width="4"/>',
      },
      FEATURE_CHAMFER: {
        mode: 'EDGE SELECTION',
        copy: 'Cut a straight bevel along selected physical solid edges. Cylindrical surface seams are not physical edges; select the circular pocket rim instead.',
        svg: '<path d="M20 49 55 29 90 49 55 69Z"/><path d="M20 49v36l35 20 35-20V49"/><path d="M55 29v40"/><path d="M20 49 29 44 29 76 20 81Z" stroke="#f59e0b" stroke-width="3"/>',
      },
      FEATURE_HOLE: {
        mode: 'FACE SELECTION',
        copy: 'Place a cylindrical cut at the clicked point, normal to the selected face.',
        svg: '<path d="M12 43 55 20 98 43 55 66Z"/><path d="M12 43v35l43 23 43-23V43"/><ellipse cx="55" cy="43" rx="12" ry="7" stroke="#38bdf8" stroke-width="3"/><path d="M55 12v23m-5-6 5 6 5-6" stroke="#38bdf8" stroke-width="2.5"/>',
      },
      FEATURE_POCKET: {
        mode: 'SKETCH PROFILE / BODY',
        copy: 'Cut one or more closed Draft Object profiles from a selected solid. The viewport displays a translucent cutter ghost; Apply creates the exact B-Rep pocket.',
        svg: '<path d="M15 42 55 20 95 42 55 64Z"/><path d="M15 42v34l40 22 40-22V42"/><path d="M39 42 55 33 71 42 55 51Z" stroke="#38bdf8" stroke-width="2.5"/><path d="M39 42v22l16 9 16-9V42" stroke="#38bdf8" stroke-width="2.5"/><path d="M55 51v22" stroke="#f59e0b" stroke-dasharray="3 3"/>',
      },
      FEATURE_LOFT: {
        mode: 'SKETCH OR EDGE SECTIONS',
        copy: 'Build a loft through ordered sections. Multi-select two or more committed Sketch Parts in the DAG, or select two/three compatible viewport edges on one body to create an edge-driven surface. A closed edge ring can be used as a section.',
        svg: '<path d="M18 82 34 70 50 82 34 94Z M18 82v-22l16-12 16 12v22 M61 56 77 44 93 56 77 68Z M61 56v-22l16-12 16 12v22"/><path d="M34 48 77 22 M50 60 93 34 M34 94 77 68" stroke="#38bdf8" stroke-dasharray="3 3"/>',
      },
      FEATURE_RULED_SURFACE: {
        mode: 'EDGE SELECTION',
        copy: 'Create a ruled surface between two or more selected edges. A single closed circular edge or a connected closed ring creates a filled face. Select a ring, or two/three compatible section edges on the same body, then Commit Operation.',
        svg: '<path d="M18 76 46 28 84 76Z"/><path d="M18 76 58 88 84 76 M46 28 58 88" stroke="#38bdf8" stroke-width="2.5"/><path d="M18 76 46 28 84 76" stroke-dasharray="4 3"/>',
      },
      FEATURE_SWEEP: {
        mode: 'PROFILE + GUIDE PATH',
        copy: 'Sweep one closed sketch profile along an open line or polyline guide. The profile must sit at the start of the guide.',
        svg: '<circle cx="22" cy="72" r="13"/><path d="M35 72 C48 72 48 35 65 35 S83 72 98 72" stroke="#38bdf8" stroke-width="3"/><path d="M88 64 98 72 88 80" stroke="#38bdf8" stroke-width="2.5"/>',
      },
      FEATURE_DRAFT: {
        mode: 'PLANAR FACE SELECTION',
        copy: 'Apply an OpenCASCADE mold-release taper to a selected planar face relative to a neutral plane and pull direction.',
        svg: '<path d="M20 51 55 31 90 51 55 71Z M20 51v35l35 20 35-20V51"/><path d="M20 51 30 46 30 82 20 86Z" stroke="#38bdf8" stroke-width="2.5"/><path d="M55 16v24m-5-6 5 6 5-6" stroke="#f59e0b" stroke-width="2.5"/>',
      },
      FEATURE_SHELL: {
        mode: 'FACE SELECTION',
        copy: 'Remove the selected opening face and offset the remaining walls inward.',
        svg: '<path d="M18 43 55 22 92 43 55 64Z"/><path d="M18 43v39l37 20 37-20V43"/><path d="M31 49 55 36 79 49 55 62Z" stroke="#38bdf8" stroke-width="2.5"/><path d="M31 49v27l24 13 24-13V49" stroke="#38bdf8" stroke-width="2.5"/><path d="M31 49 55 62 79 49" stroke-dasharray="3 3"/>',
      },
    };
    const guide = guides[command];
    if (!guide) return null;
    const panel = document.createElement('div');
    panel.className = 'gp3d-feature-guide';
    panel.style.cssText = 'display:grid;grid-template-columns:88px minmax(0,1fr);align-items:center;gap:9px;padding:8px;margin:8px 0;border:1px solid var(--border-panel);border-radius:6px;background:rgba(56,189,248,.045);';
    panel.innerHTML = `
      <svg viewBox="0 0 110 110" role="img" aria-label="${guide.mode.toLowerCase()} operation illustration" style="width:88px;height:76px;overflow:visible;fill:none;stroke:var(--text-muted);stroke-width:1.5;stroke-linejoin:round;stroke-linecap:round;">
        ${guide.svg}
      </svg>
      <div style="min-width:0;display:flex;flex-direction:column;gap:4px;">
        <strong style="font-size:9px;letter-spacing:.08em;color:var(--accent-color);">${guide.mode}</strong>
        <span style="font-size:10px;line-height:1.4;color:var(--text-main);">${guide.copy}</span>
        <span style="font-size:9px;color:var(--text-muted);">Select in the 3D viewport, then commit.</span>
      </div>`;
    return panel;
  }

  mountToolForm(tool, initialParams = {}) {
    this._activatePane({ subtitle: tool.label || tool.name || tool.command || 'Active command', stateLabel: 'Selection', level: 'active' });
    this.activeTool = tool;
    this.activeParams = { ...initialParams };
    this.onRequestOpen(tool);
    if (!this.container) return;
    this.container.innerHTML = '';

    const form = document.createElement('div');
    form.className = 'action-form';
    form.appendChild(this._buildHeader(tool));
    const featureGuide = this._buildFeatureGuide(tool);
    if (featureGuide) form.appendChild(featureGuide);

    const schema = (tool.schema && tool.schema.length > 0)
      ? tool.schema
      : this.getSchemaForTool(tool.command || tool.id);
    const displayUnit = getLinearUnit();
    this._fieldUnitScales = Object.create(null);
    this.lastExecution = null;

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
        const isLength = isMillimeterField(field);
        const unitScale = isLength ? millimetersPerUnit(displayUnit) : 1.0;
        this._fieldUnitScales[field.key] = unitScale;
        label.textContent = isLength ? labelForDisplayUnit(field.label, displayUnit) : field.label;
        label.htmlFor = `input-${field.key}`;

        let input;
        const currentVal = this.activeParams[field.key] ?? field.default;
        this.activeParams[field.key] = currentVal;
        const displayVal = isLength && Number.isFinite(Number(currentVal))
          ? millimetersToDisplay(currentVal, displayUnit) : currentVal;
        const displayStep = isLength && field.step !== undefined ? Number(field.step) / unitScale : field.step;
        const displayMin = isLength && field.min !== undefined ? Number(field.min) / unitScale : field.min;
        const displayMax = isLength && field.max !== undefined ? Number(field.max) / unitScale : field.max;

        if (field.type === 'select' && Array.isArray(field.options)) {
          input = document.createElement('select');
          input.id = `input-${field.key}`;
          input.style.cssText = 'background:var(--bg-button);border:1px solid var(--border-panel);color:var(--text-main);border-radius:3px;padding:2px 4px;font-size:11px;width:130px;';

          field.options.forEach((opt) => {
            const optEl = document.createElement('option');
            const optionValue = (opt && typeof opt === 'object') ? String(opt.value ?? '') : String(opt);
            const optionLabel = (opt && typeof opt === 'object') ? String(opt.label ?? optionValue) : optionValue;
            optEl.value = optionValue;
            optEl.textContent = optionLabel;
            if (optionValue === String(currentVal ?? '')) optEl.selected = true;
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
          slider.min = displayMin !== undefined ? String(displayMin) : '0';
          slider.max = displayMax !== undefined ? String(displayMax) : '1';
          slider.step = displayStep !== undefined ? String(displayStep) : '0.05';
          slider.value = String(displayVal);
          slider.style.cssText = 'flex:1;cursor:pointer;';
          const valBadge = document.createElement('span');
          valBadge.id = `val-${field.key}`;
          valBadge.style.cssText = 'font-size:10px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;min-width:38px;text-align:right;color:var(--accent-color);';
          const fmtVal = (v) => {
            const num = Number(v);
            if (!Number.isFinite(num)) return String(v);
            return (field.step && Number(field.step) >= 1) ? `${num.toFixed(0)}°` : num.toFixed(2);
          };
          valBadge.textContent = isLength ? `${Number(displayVal).toFixed(3)} ${displayUnit}` : fmtVal(displayVal);
          slider.addEventListener('input', (e) => {
            const parsed = parseFloat(e.target.value);
            const shownVal = Number.isFinite(parsed) ? parsed : 0;
            const finalVal = shownVal * unitScale;
            this.activeParams[field.key] = finalVal;
            valBadge.textContent = isLength ? `${shownVal.toFixed(3)} ${displayUnit}` : fmtVal(shownVal);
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
          input.step = displayStep !== undefined ? String(displayStep) : '1.0';
          if (displayMin !== undefined) input.min = String(displayMin);
          if (displayMax !== undefined) input.max = String(displayMax);
          input.value = displayVal;
          input.addEventListener('input', (e) => {
            const shown = field.type === 'number' ? (parseFloat(e.target.value) || 0) : e.target.value;
            const canonical = field.type === 'number' && isLength ? displayToMillimeters(shown, displayUnit) : shown;
            this.activeParams[field.key] = canonical;
            this.onParamChange(field.key, canonical, this.activeParams);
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
    let commitInFlight = false;
    commitBtn.type = 'button';
    commitBtn.onclick = async () => {
      if (commitInFlight || commitBtn.dataset.committed === '1') return;
      const payload = this.getFormData(schema);
      // Preserve the command's original label across validation failures and
      // retries. Sketch uses the same Commit Operation label through its lifecycle.
      const originalLabel = commitBtn.textContent || 'Commit Operation';
      commitInFlight = true;
      commitBtn.dataset.inFlight = '1';
      commitBtn.disabled = true;
      commitBtn.textContent = 'Committing…';
      try {
        // Await the full GUI -> API -> document -> DAG response. A successful
        // operation is a completed transaction, not a terminal state for the
        // tool form. Keep the form alive so the operator can change selection
        // or parameters and commit the next operation from the same pane.
        this.lastExecution = { command: tool?.command || tool?.id || '', params: payload };
        const result = await Promise.resolve(this.onExecute(payload));
        if (result && result.status === 'continue') {
          commitBtn.disabled = !!result.disabled;
          if (result.disabled) commitBtn.dataset.waitingForSetup = '1';
          commitBtn.textContent = String(result.buttonLabel || 'Commit Operation');
        } else if (result && (result.status === 'error' || result.error)) {
          commitBtn.disabled = false;
          commitBtn.textContent = tool?.command === 'ANIMATION_EXPORT_VIDEO' ? 'Start Recording' : 'Commit Operation';
        } else {
          this.resetCommitButton();
        }
      } catch (error) {
        this.resetCommitButton();
        if (tool?.command === 'ANIMATION_EXPORT_VIDEO') this.setCommitButtonLabel('Start Recording');
        this.showStatus(tool, String(error?.message || error || 'Operation failed.'), 'error');
      } finally {
        commitInFlight = false;
        commitBtn.dataset.inFlight = '0';
        if (!commitBtn.dataset.waitingForSetup || commitBtn.dataset.waitingForSetup === '0') {
          commitBtn.disabled = false;
        }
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

    // A through-all hole has no user-controlled blind depth. Keep the field
    // visible for context, but disable it while the through-all option is on.
    if (['FEATURE_HOLE', 'FEATURE_POCKET'].includes(tool?.command || tool?.id)) {
      const throughAll = form.querySelector('#input-through_all');
      const depthInput = form.querySelector('#input-depth_mm');
      const depthRow = depthInput?.closest('.form-row');
      const syncDepthState = () => {
        if (!depthInput || !throughAll) return;
        depthInput.disabled = !!throughAll.checked;
        if (depthRow) depthRow.style.opacity = throughAll.checked ? '0.45' : '1';
      };
      throughAll?.addEventListener('change', syncDepthState);
      syncDepthState();
    }
  }

  setCommitButtonLabel(label) {
    const button = this.container?.querySelector('.btn-action-commit');
    if (!button || button.dataset.inFlight === '1') return false;
    button.textContent = String(label || 'Commit Operation');
    return true;
  }

  setCommitButtonEnabled(enabled) {
    const button = this.container?.querySelector('.btn-action-commit');
    if (!button || button.dataset.inFlight === '1') return false;
    button.disabled = !enabled;
    button.dataset.waitingForSetup = enabled ? '0' : '1';
    return true;
  }

  resetCommitButton() {
    const button = this.container?.querySelector('.btn-action-commit');
    if (!button) return false;
    button.dataset.committed = '0';
    button.dataset.waitingForSetup = '0';
    button.disabled = false;
    button.textContent = 'Commit Operation';
    return true;
  }

  // Kept for compatibility with existing sketch handlers; successful commits
  // no longer permanently disable the shared Commit Operation control.
  markCommitComplete() {
    return this.resetCommitButton();
  }

  _pythonApiTranscript() {
    const execution = this.lastExecution;
    if (!execution?.command) return null;
    const py = (value) => {
      if (value === null || value === undefined) return 'None';
      if (value === true) return 'True';
      if (value === false) return 'False';
      if (typeof value === 'number') return Number.isFinite(value) ? String(value) : 'None';
      if (typeof value === 'string') return JSON.stringify(value);
      if (Array.isArray(value)) return `[${value.map(py).join(', ')}]`;
      if (typeof value === 'object') return `{${Object.entries(value).map(([k, v]) => `${JSON.stringify(k)}: ${py(v)}`).join(', ')}}`;
      return 'None';
    };
    const base = `${window.location.origin}${String(window.location.pathname || '').replace(/\/$/, '')}`;
    const payload = { command: execution.command, params: execution.params || {} };
    return [
      '# Re-run this GeoParametric3D toolbar operation against the active server.',
      'import json',
      'from urllib.request import Request, urlopen',
      '',
      `BASE_URL = ${JSON.stringify(base)}`,
      `payload = ${py(payload)}`,
      'request = Request(',
      '    f"{BASE_URL}/api/toolbar/execute",',
      '    data=json.dumps(payload).encode("utf-8"),',
      '    headers={"Content-Type": "application/json"},',
      '    method="POST",',
      ')',
      'with urlopen(request, timeout=120) as response:',
      '    result = json.loads(response.read().decode("utf-8"))',
      'print(result.get("message", result))',
    ].join('\n');
  }

  showStatus(toolOrTitle, message, level = 'info') {
    if (!this.container) return;
    this._activatePane({ subtitle: typeof toolOrTitle === 'string' ? toolOrTitle : (toolOrTitle?.label || toolOrTitle?.command || 'CAD operation'), stateLabel: level === 'error' ? 'Error' : (level === 'success' ? 'Complete' : 'Active'), level: level === 'info' ? 'active' : level });
    this.paneView?.setStatus?.(message, level === 'info' ? 'active' : level);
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

  showResult({ title, message, metrics = null, codeText = null, downloadName = null, stdout = '', stderr = '', status = 'success' }) {
    if (!this.container) return;
    const failed = status === 'error';
    this._activatePane({
      subtitle: failed ? (title || 'Operation failed') : `${title || this.activeTool?.label || 'Operation'} · Ready for next operation`,
      stateLabel: failed ? 'Error' : 'Ready',
      level: failed ? 'error' : 'active',
    });
    this.paneView?.setStatus?.(message || (failed ? 'Operation failed.' : 'Operation completed. You can commit another operation.'), failed ? 'error' : 'active');
    this.onRequestOpen(this.activeTool);
    // A completed modeling command remains reusable. The result and Python
    // transcript stay in the pane while the button returns to Commit Operation.
    // Recorder is the sole exception because its next action is Start Recording.
    if (this.activeTool?.command !== 'ANIMATION_EXPORT_VIDEO') this.resetCommitButton();
    let rowsHtml = '';
    if (metrics && typeof metrics === 'object') {
      rowsHtml = '<div style="display:grid;grid-template-columns:1fr auto;gap:4px 10px;margin-top:6px;font-size:11px;">' +
        Object.entries(metrics).filter(([, v]) => v !== null && v !== undefined).map(([k, v]) =>
          `<span style="color:var(--text-muted);">${this._escapeHtml(k)}</span><span style="font-family:ui-monospace,monospace;text-align:right;color:var(--accent-color);">${this._escapeHtml(v)}</span>`
        ).join('') +
        '</div>';
    }
    if (!codeText) codeText = this._pythonApiTranscript();
    const hasTranscript = !!(codeText || stdout || stderr);
    let transcriptHtml = '';
    if (hasTranscript) {
      const block = (label, value, color = 'var(--text-main)') => value
        ? `<div style="margin-top:7px;"><div style="font-size:9px;letter-spacing:.06em;color:var(--text-muted);margin-bottom:3px;">${label}</div><pre style="margin:0;max-height:130px;overflow:auto;padding:7px;border-radius:4px;background:rgba(0,0,0,.3);border:1px solid rgba(255,255,255,.08);font-size:10px;color:${color};font-family:ui-monospace,SFMono-Regular,Menlo,monospace;white-space:pre-wrap;overflow-wrap:anywhere;">${this._escapeHtml(value)}</pre></div>`
        : '';
      transcriptHtml = `<details open class="gp3d-python-transcript" style="margin-top:8px;border-top:1px solid var(--border-panel);padding-top:7px;"><summary style="cursor:pointer;font-size:10px;color:var(--accent-color);font-weight:600;">Python / Execution Transcript</summary>${block('COMMAND', codeText)}${block('STDOUT', stdout, '#a7f3d0')}${block('STDERR', stderr, '#fca5a5')}</details>`;
    }
    const card = document.createElement('div');
    card.style.cssText = `margin-top:6px;padding:8px 10px;border-radius:5px;border:1px solid ${failed ? 'rgba(239,68,68,.45)' : 'rgba(16,185,129,.4)'};background:${failed ? 'rgba(239,68,68,.07)' : 'rgba(16,185,129,.08)'};font-size:11px;`;
    card.innerHTML = `<strong style="display:block;color:${failed ? '#fca5a5' : '#6ee7b7'};margin-bottom:2px;">${this._escapeHtml(title || 'Result')}</strong>` +
      (message ? `<div style="line-height:1.35;">${this._escapeHtml(message)}</div>` : '') +
      rowsHtml + transcriptHtml;

    if (codeText) {
      const copyBtn = document.createElement('button');
      copyBtn.textContent = 'Copy Python Command';
      copyBtn.className = 'btn-action-cancel';
      copyBtn.style.marginTop = '7px';
      copyBtn.onclick = async () => {
        try { await navigator.clipboard.writeText(codeText); copyBtn.textContent = 'Copied'; }
        catch (_) { copyBtn.textContent = 'Clipboard unavailable'; }
      };
      card.appendChild(copyBtn);
    }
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
    this.paneView?.activate?.({ title: 'CAD / MODELING', subtitle: 'Ready', stateLabel: 'Idle', level: 'idle' });
    if (this.container) {
      this.container.innerHTML = '<div class="pane-placeholder">No Active Tool Operation</div>';
    }
  }

  updateFromGizmoDelta(paramKey, value) {
    if (!this.activeTool) return;
    const el = this.container?.querySelector(`#input-${paramKey}`);
    if (el) {
      const scale = this._fieldUnitScales?.[paramKey] || 1.0;
      const shown = typeof value === 'number' ? value / scale : value;
      el.value = typeof shown === 'number' ? shown.toFixed(3) : shown;
      this.activeParams[paramKey] = value;
    }
  }

  getFormData(schema) {
    const data = {};
    if (!Array.isArray(schema)) return this.activeParams;
    schema.forEach((f) => {
      const el = this.container?.querySelector(`#input-${f.key}`);
      if (!el) {
        data[f.key] = this.activeParams[f.key] ?? f.default;
      } else if (f.type === 'boolean') {
        data[f.key] = el.checked;
      } else if (f.type === 'number' || f.type === 'range') {
        const parsed = parseFloat(el.value);
        const value = Number.isFinite(parsed) ? parsed : 0;
        data[f.key] = value * (this._fieldUnitScales?.[f.key] || 1.0);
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
          { key: 'distance_mm', label: 'Chamfer Distance (mm)', type: 'number', default: 5.0, step: 0.5 },
        ];
      case 'FEATURE_SHELL':
      case 'btn-feat-shell':
        return [
          { key: 'thickness_mm', label: 'Wall Thickness (mm)', type: 'number', default: 3.0, step: 0.5 },
        ];
      case 'FEATURE_HOLE':
      case 'btn-feat-hole':
        return [
          { key: 'diameter_mm', label: 'Hole Diameter (mm)', type: 'number', default: 12.0, step: 1.0 },
          { key: 'depth_mm', label: 'Depth (mm)', type: 'number', default: 30.0, step: 5.0 },
          { key: 'through_all', label: 'Through All', type: 'boolean', default: false },
        ];
      case 'FEATURE_POCKET':
      case 'btn-feat-pocket':
        return [
          { key: 'target_part_id', label: 'Target Body', type: 'select', options: [], default: '' },
          { key: 'sketch_id', label: 'Profile Sketch', type: 'select', options: [], default: '' },
          { key: 'depth_mm', label: 'Pocket Depth (mm)', type: 'number', default: 20.0, min: 0.1, step: 1.0 },
          { key: 'through_all', label: 'Through All', type: 'boolean', default: false },
          { key: 'reverse_direction', label: 'Reverse Direction', type: 'boolean', default: false },
        ];
      default:
        return [];
    }
  }
}

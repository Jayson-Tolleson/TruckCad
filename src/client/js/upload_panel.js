/**
 * GeoParametric3D file upload / import panel.
 * Supports single-file Open, multi-file batch Import, chunked 500 MB+ uploads,
 * and live stage-by-stage progress bar + activity log.
 */
export class UploadPanel {
  constructor(options = {}) {
    this.basePath = options.basePath || '';
    this.onImported = options.onImported || (() => {});
    this.endpoint = options.endpoint || `${this.basePath}/api/importers/occt`;
    this.mode = 'import';
    this.files = [];
    this.logLines = [];
    this.root = document.createElement('div');
    this.root.id = 'gp3d-upload-panel';
    this.root.className = 'upload-panel-backdrop';
    this.root.hidden = true;
    this.root.innerHTML = `
      <section class="upload-panel" role="dialog" aria-modal="true" aria-labelledby="gp3d-upload-title">
        <header class="upload-panel-header">
          <div><h2 id="gp3d-upload-title">Import CAD / Mesh</h2><p id="gp3d-upload-subtitle">Add one or more models to the current document.</p></div>
          <button type="button" class="upload-close" data-upload-close aria-label="Close upload panel">×</button>
        </header>
        <div class="upload-dropzone" id="gp3d-upload-dropzone" tabindex="0" role="button" aria-label="Choose or drop model files">
          <span class="upload-drop-icon">⇧</span>
          <strong id="gp3d-upload-filename">Drop model file(s) here</strong>
          <span id="gp3d-upload-hint">or choose one or more files from your computer</span>
          <button type="button" class="upload-secondary" id="gp3d-upload-choose">Choose File(s)</button>
        </div>
        <input type="file" id="gp3d-upload-file" accept=".xbf,.step,.stp,.iges,.igs,.stl,.obj,.ply,.off,.glb,.gltf,.dae" multiple hidden />
        <div class="upload-supported">Supported: XBF, STEP/STP, IGES/IGS, STL, OBJ, PLY, OFF, GLB/GLTF, DAE</div>
        <div style="margin-top: 10px; height: 6px; width: 100%; background: rgba(255,255,255,0.09); border-radius: 3px; overflow: hidden;">
          <div id="gp3d-upload-bar" style="height: 100%; width: 0%; background: var(--accent-color, #58a6ff); transition: width 0.2s ease;"></div>
        </div>
        <div id="gp3d-upload-status" class="upload-status" role="status" aria-live="polite">Select file(s) to begin.</div>
        <div id="gp3d-upload-log" style="margin-top: 6px; max-height: 110px; overflow-y: auto; font-family: monospace; font-size: 10px; line-height: 1.45; color: var(--text-muted, #8a9ba8); background: rgba(0,0,0,0.22); border: 1px solid rgba(255,255,255,0.08); border-radius: 4px; padding: 6px 8px; display: none;"></div>
        <div class="upload-actions">
          <button type="button" class="upload-secondary" data-upload-close>Cancel</button>
          <button type="button" class="upload-primary" id="gp3d-upload-submit" disabled>Upload & Import</button>
        </div>
      </section>`;
    document.body.appendChild(this.root);

    this.input = this.root.querySelector('#gp3d-upload-file');
    this.filename = this.root.querySelector('#gp3d-upload-filename');
    this.hint = this.root.querySelector('#gp3d-upload-hint');
    this.chooseBtn = this.root.querySelector('#gp3d-upload-choose');
    this.status = this.root.querySelector('#gp3d-upload-status');
    this.progressBar = this.root.querySelector('#gp3d-upload-bar');
    this.logBox = this.root.querySelector('#gp3d-upload-log');
    this.submit = this.root.querySelector('#gp3d-upload-submit');
    this.dropzone = this.root.querySelector('#gp3d-upload-dropzone');

    this.root.querySelectorAll('[data-upload-close]').forEach((button) => {
      button.addEventListener('click', () => this.close());
    });
    this.chooseBtn.addEventListener('click', () => this.input.click());
    this.dropzone.addEventListener('click', (event) => {
      if (event.target.closest('button')) return;
      this.input.click();
    });
    this.dropzone.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        this.input.click();
      }
    });
    this.input.addEventListener('change', () => this.setFiles(this.input.files));
    ['dragenter', 'dragover'].forEach((eventName) => this.dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      this.dropzone.classList.add('drag-over');
    }));
    ['dragleave', 'drop'].forEach((eventName) => this.dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      this.dropzone.classList.remove('drag-over');
    }));
    this.dropzone.addEventListener('drop', (event) => this.setFiles(event.dataTransfer && event.dataTransfer.files));
    this.submit.addEventListener('click', () => this.upload());
    this.root.addEventListener('click', (event) => {
      if (event.target === this.root) this.close();
    });
    window.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && !this.root.hidden) this.close();
    });
  }

  open(mode = 'import') {
    this.mode = mode === 'open' ? 'open' : 'import';
    const isMulti = this.mode === 'import';
    this.input.multiple = isMulti;

    this.root.querySelector('#gp3d-upload-title').textContent = isMulti ? 'Import CAD / Mesh' : 'Open CAD Document';
    this.root.querySelector('#gp3d-upload-subtitle').textContent = isMulti
      ? 'Select one or more models to add as parts in the current document.'
      : 'Replace the current document with the selected model.';
    this.chooseBtn.textContent = isMulti ? 'Choose File(s)' : 'Choose File';
    this.hint.textContent = isMulti
      ? 'or choose one or more files from your computer'
      : 'or choose a file from your computer';
    this.submit.textContent = isMulti ? 'Upload & Import' : 'Open Document';
    this.root.hidden = false;
    this.clearLog();
    this.setProgress(0);
    this.setStatus(isMulti ? 'Select one or more files to begin.' : 'Select a file to begin.', '');
    this.setFiles([]);
    this.input.value = '';
  }

  close() {
    this.root.hidden = true;
  }

  clearLog() {
    this.logLines = [];
    this.logBox.innerHTML = '';
    this.logBox.style.display = 'none';
  }

  appendLog(text) {
    if (!text) return;
    if (this.logLines.length > 0 && this.logLines[this.logLines.length - 1] === text) return;
    this.logLines.push(text);
    this.logBox.style.display = 'block';
    const div = document.createElement('div');
    const stamp = new Date().toLocaleTimeString([], { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' });
    div.textContent = `[${stamp}] ${text}`;
    this.logBox.appendChild(div);
    this.logBox.scrollTop = this.logBox.scrollHeight;
  }

  setProgress(pct) {
    const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
    this.progressBar.style.width = `${clamped}%`;
  }

  setFile(file) {
    this.setFiles(file ? [file] : []);
  }

  setFiles(fileList) {
    const arr = fileList ? Array.from(fileList).filter(Boolean) : [];
    this.files = this.mode === 'open' ? arr.slice(0, 1) : arr;

    if (this.files.length === 0) {
      this.filename.textContent = this.mode === 'open' ? 'Drop a model file here' : 'Drop model file(s) here';
      this.submit.disabled = true;
      return;
    }

    const totalSize = this.files.reduce((sum, f) => sum + (f.size || 0), 0);
    if (this.files.length === 1) {
      const f = this.files[0];
      this.filename.textContent = `${f.name} (${this.formatSize(f.size)})`;
      this.submit.textContent = this.mode === 'open' ? 'Open Document' : 'Upload & Import';
      this.setStatus(`Ready to ${this.mode === 'open' ? 'open' : 'import'} ${f.name}.`, '');
    } else {
      const previewNames = this.files.slice(0, 3).map((f) => f.name).join(', ');
      const extra = this.files.length > 3 ? ` +${this.files.length - 3} more` : '';
      this.filename.textContent = `${this.files.length} files selected (${this.formatSize(totalSize)})`;
      this.submit.textContent = `Upload & Import (${this.files.length})`;
      this.setStatus(`Ready to import: ${previewNames}${extra}`, '');
    }
    this.submit.disabled = false;
  }

  setStatus(message, kind = '') {
    this.status.textContent = message;
    this.status.className = `upload-status${kind ? ` ${kind}` : ''}`;
  }

  formatSize(bytes) {
    if (!Number.isFinite(bytes)) return 'unknown size';
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  _startJobPoller(jobId, prefix, fileName) {
    let active = true;
    const poll = async () => {
      while (active) {
        try {
          const resp = await fetch(`${this.basePath}/api/jobs/${encodeURIComponent(jobId)}`);
          if (resp.ok) {
            const j = await resp.json();
            if (j && j.stage && j.stage !== 'Waiting') {
              const label = j.detail ? `${j.stage} — ${j.detail}` : j.stage;
              this.setStatus(`${prefix}${label} (${j.percent || 0}%)`, j.error ? 'error' : 'working');
              this.setProgress(j.percent || 0);
              if (Array.isArray(j.history)) {
                j.history.forEach((line) => this.appendLog(`${prefix}${line}`));
              }
              if (j.done) break;
            }
          }
        } catch (_) {
          // Non-fatal; keep polling until request completes
        }
        await new Promise((r) => setTimeout(r, 350));
      }
    };
    poll();
    return () => { active = false; };
  }

  async upload() {
    if (!this.files || this.files.length === 0) {
      this.input.click();
      return;
    }

    const queue = this.files.slice();
    const total = queue.length;
    this.submit.disabled = true;
    this.clearLog();
    this.setProgress(0);

    let loadedCount = 0;
    let totalVerts = 0;
    const errors = [];

    // A multi-file selection is sent as one request, committed as one undo step,
    // and streamed to the viewport once. Large files retain the existing chunked path.
    const batchBytes = queue.reduce((sum, file) => sum + (file.size || 0), 0);
    const BATCH_LIMIT = 48 * 1024 * 1024;
    if (this.mode === 'import' && total > 1 && batchBytes <= BATCH_LIMIT) {
      const jobId = `batch_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
      let stopPolling = () => {};
      try {
        const form = new FormData();
        form.append('mode', 'import');
        form.append('job_id', jobId);
        for (const file of queue) form.append('files', file, file.name);
        this.appendLog(`Submitting ${total} files as one assembly import (${this.formatSize(batchBytes)})…`);
        this.setStatus(`Importing ${total} parts together…`, 'working');
        this.setProgress(3);
        stopPolling = this._startJobPoller(jobId, '[Batch] ', `${total} files`);
        const response = await fetch(`${this.basePath}/api/importers/occt/batch`, { method: 'POST', body: form });
        let payload = {};
        try { payload = await response.json(); } catch (_) {}
        if (!response.ok || payload.status === 'error' || payload.error) {
          throw new Error(payload.error || `Batch import failed (HTTP ${response.status})`);
        }
        stopPolling(); stopPolling = () => {};
        const added = Array.isArray(payload.added) ? payload.added : [];
        const batchErrors = Array.isArray(payload.errors) ? payload.errors : [];
        if (!payload.document || !payload.parts_geometry || !added.length) {
          throw new Error('The server did not return the complete updated document for this batch.');
        }
        this.onImported(payload, 'import');
        loadedCount = added.length;
        totalVerts = Number(payload.vertex_count || 0);
        added.forEach((part) => this.appendLog(`Added ${part.filename || part.name} as ${part.part_id} (${Number(part.vertex_count || 0).toLocaleString()} vertices)`));
        batchErrors.forEach((item) => {
          errors.push(`${item.filename}: ${item.error}`);
          this.appendLog(`ERROR ${item.filename}: ${item.error}`);
        });
        this.setProgress(100);
        this.filename.textContent = `${loadedCount} parts — loaded`;
        this.setStatus(
          batchErrors.length
            ? `Imported ${loadedCount}/${total}; ${batchErrors.length} file(s) rejected: ${batchErrors.map((e) => e.filename).join(', ')}`
            : `Imported ${loadedCount} parts together (${totalVerts.toLocaleString()} vertices).`,
          batchErrors.length ? 'error' : 'success'
        );
        this.input.value = '';
        this.files = [];
        this.submit.textContent = 'Choose More File(s)';
        this.submit.disabled = false;
        return;
      } catch (error) {
        stopPolling();
        console.error('[UploadPanel] Batch import failed:', error);
        this.appendLog(`BATCH ERROR: ${error.message}`);
        this.setStatus(`Batch import failed: ${error.message}`, 'error');
        this.submit.disabled = false;
        return;
      }
    }

    for (let i = 0; i < total; i++) {
      const file = queue[i];
      const fileMode = (this.mode === 'open' && i === 0) ? 'replace' : 'import';
      const jobId = `j_${Date.now()}_${i}_${Math.random().toString(36).slice(2, 8)}`;
      const prefix = total > 1 ? `[${i + 1}/${total}] ` : '';

      this.appendLog(`${prefix}Queued ${file.name} (${this.formatSize(file.size)})`);
      this.setStatus(`${prefix}Starting upload of ${file.name}…`, 'working');
      this.setProgress(2);

      let stopPolling = () => {};
      try {
        const CHUNK_THRESHOLD = 32 * 1024 * 1024;
        const CHUNK_SIZE = 8 * 1024 * 1024;
        let payload = {};

        if (file.size > CHUNK_THRESHOLD) {
          const chunkEndpoint = `${this.basePath}/api/importers/chunk`;
          const totalChunks = Math.ceil(file.size / CHUNK_SIZE);

          for (let c = 0; c < totalChunks; c++) {
            const start = c * CHUNK_SIZE;
            const end = Math.min(file.size, start + CHUNK_SIZE);
            const blob = file.slice(start, end);
            const uploadPct = Math.round((end / file.size) * 100);
            const isFinal = (c + 1 === totalChunks);

            this.setStatus(
              `${prefix}Uploading ${file.name}: ${uploadPct}% (${this.formatSize(end)} / ${this.formatSize(file.size)})`,
              'working'
            );
            this.setProgress(uploadPct);
            if (isFinal) {
              this.appendLog(`${prefix}Upload complete (100%). Starting server conversion…`);
              stopPolling = this._startJobPoller(jobId, prefix, file.name);
            }

            let lastErr = null;
            for (let attempt = 1; attempt <= 3; attempt++) {
              try {
                const cForm = new FormData();
                cForm.append('upload_id', jobId);
                cForm.append('job_id', jobId);
                cForm.append('filename', file.name);
                cForm.append('mode', fileMode);
                cForm.append('chunk_index', String(c));
                cForm.append('total_chunks', String(totalChunks));
                cForm.append('chunk', blob, `${file.name}.part${c}`);
                const cResp = await fetch(chunkEndpoint, { method: 'POST', body: cForm });
                let cPayload = {};
                try { cPayload = await cResp.json(); } catch (_) {}
                if (!cResp.ok || cPayload.status === 'error' || cPayload.error) {
                  throw new Error(cPayload.error || `HTTP ${cResp.status}`);
                }
                payload = cPayload;
                lastErr = null;
                break;
              } catch (err) {
                lastErr = err;
                if (attempt < 3) {
                  this.appendLog(`${prefix}Chunk ${c + 1}/${totalChunks} retry ${attempt}/2…`);
                  await new Promise((r) => setTimeout(r, 500 * attempt));
                }
              }
            }
            if (lastErr) {
              throw new Error(`Chunk ${c + 1}/${totalChunks} failed after 3 attempts: ${lastErr.message}`);
            }
          }
        } else {
          const form = new FormData();
          form.append('file', file, file.name);
          form.append('mode', fileMode);
          form.append('job_id', jobId);
          stopPolling = this._startJobPoller(jobId, prefix, file.name);
          const response = await fetch(this.endpoint, { method: 'POST', body: form });
          try { payload = await response.json(); } catch (_) {}
          if (!response.ok || payload.status === 'error' || payload.error) {
            throw new Error(payload.error || payload.message || `Server returned HTTP ${response.status}`);
          }
        }

        stopPolling();
        if (!payload.document || !payload.parts_geometry) {
          throw new Error('The server did not return an updated CAD document and geometry manifest.');
        }
        this.appendLog(`${prefix}Rendering ${file.name} in viewport (${Number(payload.vertex_count || 0).toLocaleString()} vertices)`);
        this.onImported(payload, this.mode);
        loadedCount++;
        totalVerts += Number(payload.vertex_count || 0);
        this.setProgress(100);
        this.appendLog(`${prefix}Done: ${file.name}`);
      } catch (error) {
        stopPolling();
        console.error(`[UploadPanel] Upload/import failed for ${file.name}:`, error);
        this.appendLog(`${prefix}ERROR: ${error.message}`);
        errors.push(`${file.name}: ${error.message}`);
      }
    }

    this.input.value = '';
    this.files = [];

    if (errors.length === 0) {
      const msg = total === 1
        ? `Loaded ${queue[0].name}: ${totalVerts.toLocaleString()} vertices.`
        : `Imported ${loadedCount} of ${total} files (${totalVerts.toLocaleString()} vertices total).`;
      this.setStatus(msg, 'success');
      this.filename.textContent = total === 1 ? `${queue[0].name} — loaded` : `${loadedCount} files — loaded`;
    } else if (loadedCount > 0) {
      this.setStatus(`Imported ${loadedCount}/${total}. Failed: ${errors.join(' | ')}`, 'error');
      this.filename.textContent = `${loadedCount} loaded, ${errors.length} failed`;
    } else {
      this.setStatus(`Upload failed: ${errors.join(' | ')}`, 'error');
    }

    this.submit.textContent = this.mode === 'open' ? 'Choose Another File' : 'Choose More File(s)';
    this.submit.disabled = false;
  }
}

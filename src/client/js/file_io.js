/**
 * GeoParametric3D Native File System Access & Polymorphic Export Bridge.
 * Utilizes window.showSaveFilePicker with automatic fallback to programmatic DOM anchor downloads.
 */

export async function saveOrExportModel(filename, format, bufferData, defaultExt) {
  const extension = (defaultExt || format || 'xbf').toLowerCase().replace(/^\./, '');
  const cleanBase = (filename || 'model').replace(/\.[^/.]+$/, '');
  const suggestedName = `${cleanBase}.${extension}`;

  // Convert array buffer views or raw data to Blob if needed
  let blob;
  if (bufferData instanceof Blob) {
    blob = bufferData;
  } else if (typeof bufferData === 'string') {
    blob = new Blob([bufferData], { type: 'text/plain;charset=utf-8' });
  } else if (bufferData && bufferData.buffer instanceof ArrayBuffer) {
    blob = new Blob([bufferData.buffer], { type: 'application/octet-stream' });
  } else if (bufferData instanceof ArrayBuffer) {
    blob = new Blob([bufferData], { type: 'application/octet-stream' });
  } else {
    blob = new Blob([bufferData || ''], { type: 'application/octet-stream' });
  }

  // 1. Modern File System Access API (Chromium / WebKit)
  if ('showSaveFilePicker' in window) {
    try {
      const mimeTypes = {
        xbf: 'application/octet-stream',
        stl: 'application/octet-stream',
        step: 'model/step',
        stp: 'model/step',
        obj: 'text/plain',
        gcode: 'text/plain',
        ngc: 'text/plain'
      };
      const mime = mimeTypes[extension] || 'application/octet-stream';
      const handle = await window.showSaveFilePicker({
        suggestedName: suggestedName,
        types: [{
          description: `${format.toUpperCase()} CAD Model (*.${extension})`,
          accept: { [mime]: [`.${extension}`] }
        }]
      });
      const writable = await handle.createWritable();
      await writable.write(blob);
      await writable.close();
      return { status: 'success', path: handle.name, native: true };
    } catch (err) {
      if (err.name === 'AbortError') {
        return { status: 'cancelled' };
      }
      console.warn('[FileIO] Native file picker failed, switching to blob anchor fallback:', err);
    }
  }

  // 2. Programmatic DOM Anchor Fallback
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = suggestedName;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return { status: 'success', path: suggestedName, native: false, fallback: true };
}

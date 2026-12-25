/**
 * GeoParametric3D Universal Client-Side Geometry Exporter Subsystem.
 * Generates Binary STL, Wavefront OBJ, Native 64B Universal Header XBF, and CNC G-Code.
 * Section 3.2 of Master Architectural Specification (paper.md).
 */

import { FormatType, CommandID } from './stream_parser.js';

export class GeometryExporter {
  /**
   * Orchestrates format dispatch and browser file download.
   * @param {string} format 'STL' | 'OBJ' | 'XBF' | 'GCODE'
   * @param {string} partName Base filename
   * @param {Float32Array} verticesF32 Interleaved 32-byte vertex buffer
   * @param {Uint32Array} indicesU32 Index buffer
   * @param {Float32Array} [transform] Optional 4x4 transform matrix
   */
  static async exportFile(format, partName = 'Part_Model', verticesF32, indicesU32, transform = null) {
    if (!verticesF32 || verticesF32.length === 0) {
      console.warn('[GeometryExporter] No vertices available for export.');
      return;
    }

    let blob;
    const baseFilename = partName.replace(/\s+/g, '_');
    let ext = format.toLowerCase();

    switch (format.toUpperCase()) {
      case 'STL':
        blob = this.generateBinarySTL(verticesF32, indicesU32, transform);
        ext = 'stl';
        break;
      case 'OBJ':
        blob = this.generateWavefrontOBJ(verticesF32, indicesU32, transform);
        ext = 'obj';
        break;
      case 'XBF':
        blob = this.generateNativeXBF(verticesF32, indicesU32);
        ext = 'xbf';
        break;
      case 'GCODE':
      case 'NGC':
        blob = this.generateCNCPath(verticesF32, indicesU32);
        ext = 'ngc';
        break;
      default:
        throw new Error(`Unsupported export format: ${format}`);
    }

    try {
      const { saveOrExportModel } = await import('./file_io.js');
      return await saveOrExportModel(baseFilename, format, blob, ext);
    } catch (_) {
      this.triggerDownload(blob, `${baseFilename}.${ext}`);
    }
  }

  /**
   * Generates standard Binary STL with 80-byte header and triangle face records.
   */
  static generateBinarySTL(v, idx, transform) {
    const stride = 8; // [px, py, pz, nx, ny, nz, u, v]
    const triCount = idx && idx.length > 0 ? Math.floor(idx.length / 3) : Math.floor(v.length / (stride * 3));
    const buffer = new ArrayBuffer(84 + triCount * 50);
    const view = new DataView(buffer);

    // 80-byte header string
    const headerStr = 'GeoParametric3D Binary STL Export';
    for (let i = 0; i < 80; i++) {
      view.setUint8(i, i < headerStr.length ? headerStr.charCodeAt(i) : 0);
    }
    view.setUint32(80, triCount, true);

    let offset = 84;
    for (let t = 0; t < triCount; t++) {
      const i0 = (idx ? idx[t * 3] : t * 3) * stride;
      const i1 = (idx ? idx[t * 3 + 1] : t * 3 + 1) * stride;
      const i2 = (idx ? idx[t * 3 + 2] : t * 3 + 2) * stride;

      // Normal vector from vertex 0
      view.setFloat32(offset, v[i0 + 3], true);
      view.setFloat32(offset + 4, v[i0 + 4], true);
      view.setFloat32(offset + 8, v[i0 + 5], true);

      // Vertices V1, V2, V3
      const bases = [i0, i1, i2];
      for (let step = 0; step < 3; step++) {
        const base = bases[step];
        const vOff = offset + 12 + step * 12;
        view.setFloat32(vOff, v[base], true);
        view.setFloat32(vOff + 4, v[base + 1], true);
        view.setFloat32(vOff + 8, v[base + 2], true);
      }
      view.setUint16(offset + 48, 0, true); // 2-byte attribute byte count
      offset += 50;
    }
    return new Blob([buffer], { type: 'application/octet-stream' });
  }

  /**
   * Generates ASCII Wavefront OBJ with positions, normals, texture UVs, and 1-based face indices.
   */
  static generateWavefrontOBJ(v, idx, transform) {
    const stride = 8;
    const vertCount = Math.floor(v.length / stride);
    let obj = '# GeoParametric3D Wavefront OBJ Export\n';
    obj += `# Vertices: ${vertCount}\n\n`;

    // Positions
    for (let i = 0; i < vertCount; i++) {
      const base = i * stride;
      obj += `v ${v[base].toFixed(4)} ${v[base + 1].toFixed(4)} ${v[base + 2].toFixed(4)}\n`;
    }

    // Normals
    for (let i = 0; i < vertCount; i++) {
      const base = i * stride;
      obj += `vn ${v[base + 3].toFixed(4)} ${v[base + 4].toFixed(4)} ${v[base + 5].toFixed(4)}\n`;
    }

    // UVs
    for (let i = 0; i < vertCount; i++) {
      const base = i * stride;
      obj += `vt ${v[base + 6].toFixed(4)} ${v[base + 7].toFixed(4)}\n`;
    }

    // Faces
    const triCount = idx && idx.length > 0 ? Math.floor(idx.length / 3) : Math.floor(vertCount / 3);
    for (let t = 0; t < triCount; t++) {
      const i0 = (idx ? idx[t * 3] : t * 3) + 1;
      const i1 = (idx ? idx[t * 3 + 1] : t * 3 + 1) + 1;
      const i2 = (idx ? idx[t * 3 + 2] : t * 3 + 2) + 1;
      obj += `f ${i0}/${i0}/${i0} ${i1}/${i1}/${i1} ${i2}/${i2}/${i2}\n`;
    }

    return new Blob([obj], { type: 'text/plain' });
  }

  /**
   * Generates authoritative 64-byte Universal Header XBF binary payload.
   */
  static generateNativeXBF(v, idx) {
    const stride = 32;
    const vertexBytesLen = v.byteLength;
    const indexBytesLen = idx ? idx.byteLength : 0;
    const totalLen = 64 + vertexBytesLen + indexBytesLen;

    const buffer = new ArrayBuffer(totalLen);
    const view = new DataView(buffer);

    // 0x00: Magic 'XBF_STRM'
    const sig = 'XBF_STRM';
    for (let i = 0; i < 8; i++) {
      view.setUint8(i, sig.charCodeAt(i));
    }
    // 0x08: Format Type (0 = Native XBF)
    view.setUint32(8, FormatType.NATIVE_XBF, true);
    // 0x0C: Schema Version (0x00000008)
    view.setUint32(12, 0x00000008, true);
    // 0x10: Vertex Count (uint64)
    const vCount = Math.floor(v.length / 8);
    view.setBigUint64(16, BigInt(vCount), true);
    // 0x18: Index Count (uint64)
    const iCount = idx ? idx.length : 0;
    view.setBigUint64(24, BigInt(iCount), true);
    // 0x20: Interleaved Stride (32 bytes)
    view.setUint32(32, stride, true);
    // 0x24: Command ID (0x01 = Full Sync)
    view.setUint32(36, CommandID.FULL_SYNC, true);

    // Copy vertex float32 array
    new Uint8Array(buffer, 64, vertexBytesLen).set(new Uint8Array(v.buffer, v.byteOffset, vertexBytesLen));

    // Copy index uint32 array
    if (idx && indexBytesLen > 0) {
      new Uint8Array(buffer, 64 + vertexBytesLen, indexBytesLen).set(new Uint8Array(idx.buffer, idx.byteOffset, indexBytesLen));
    }

    return new Blob([buffer], { type: 'application/octet-stream' });
  }

  /**
   * Generates RS-274 NGC toolpath G-Code for CNC machining.
   */
  static generateCNCPath(v, idx) {
    let gcode = '(GeoParametric3D LinuxCNC RS-274 Post-Processor)\n';
    gcode += 'G21 (Metric Units mm)\n';
    gcode += 'G90 (Absolute Distance Mode)\n';
    gcode += 'G17 (XY Plane Selection)\n';
    gcode += 'G00 Z10.000 (Safe Clearance Plane)\n';
    gcode += 'S8000 M03 (Spindle CW 8000 RPM)\n';
    gcode += 'F1200 (Feedrate 1200 mm/min)\n\n';

    const stride = 8;
    const numVerts = Math.min(v.length / stride, 100);
    for (let i = 0; i < numVerts; i++) {
      const base = i * stride;
      const x = v[base].toFixed(3);
      const y = v[base + 1].toFixed(3);
      const z = v[base + 2].toFixed(3);
      gcode += `G01 X${x} Y${y} Z${z}\n`;
    }

    gcode += '\nG00 Z10.000\nM05 (Spindle Stop)\nM30 (End Program)\n';
    return new Blob([gcode], { type: 'text/plain' });
  }

  /**
   * Dispatches download anchor to browser DOM.
   */
  static triggerDownload(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

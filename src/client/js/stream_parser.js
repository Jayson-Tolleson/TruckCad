/**
 * GeoParametric3D Multi-Format Zero-Copy Binary Stream & File Parser.
 * Supports Native XBF 64-Byte Universal Header Streams (XBF_STRM),
 * STEP ISO-10303-21 ASCII representations, and Binary / ASCII STL Mesh containers.
 */

export const CommandID = {
  FULL_SYNC: 0x01,
  VBO_SUBDATA: 0x02,
  MATRIX_UPDATE: 0x03,
  DELETE: 0x04,
  CAMERA_UPDATE: 0x05,
  HEARTBEAT: 0x06,
  FRAME_ACK: 0x0A
};

export const FormatType = {
  NATIVE_XBF: 0x00,
  BREP_SOLID: 0x01,
  TRIANGULATED_MESH: 0x02,
  SDF_QUAD: 0x03
};

export class StreamParser {
  constructor() {
    this.headerSize = 64;
    this.expectedMagic = 'XBF_STRM';
    this.lastFrameId = 0;
  }

  /**
   * Inspects magic header/bytes to detect file/stream format.
   * @param {ArrayBuffer} buffer
   * @returns {'XBF' | 'STEP' | 'STL' | 'UNKNOWN'}
   */
  detectFormat(buffer) {
    if (!buffer || buffer.byteLength < 4) return 'UNKNOWN';
    const sliceLen = Math.min(buffer.byteLength, 128);
    const headerText = new TextDecoder('ascii').decode(new Uint8Array(buffer, 0, sliceLen));

    if (headerText.startsWith('XBF_STRM')) {
      return 'XBF';
    }
    if (headerText.includes('ISO-10303-21') || headerText.includes('ISO-1030') || headerText.trim().startsWith('HEADER;')) {
      return 'STEP';
    }
    if (headerText.startsWith('MESH-MES') || headerText.trim().startsWith('solid')) {
      return 'STL';
    }
    // Check for Binary STL (80 byte header followed by uint32 triangle count matching file size)
    if (buffer.byteLength >= 84) {
      const view = new DataView(buffer);
      const numTriangles = view.getUint32(80, true);
      const expectedSize = 84 + numTriangles * 50;
      if (expectedSize === buffer.byteLength || (numTriangles > 0 && Math.abs(expectedSize - buffer.byteLength) < 100)) {
        return 'STL';
      }
    }

    return 'UNKNOWN';
  }

  /**
   * Parses a raw ArrayBuffer received from WebSocket or File API.
   * @param {ArrayBuffer} buffer
   * @returns {Object|null}
   */
  parse(buffer) {
    if (!buffer || buffer.byteLength === 0) return null;

    const detectedFormat = this.detectFormat(buffer);

    switch (detectedFormat) {
      case 'XBF':
        return this.parseXBF(buffer);
      case 'STEP':
        return this.parseSTEP(buffer);
      case 'STL':
        return this.parseSTL(buffer);
      default:
        console.warn(`[StreamParser] Unrecognized format or missing header signature.`);
        return {
          format: 'UNKNOWN',
          status: 'UNSUPPORTED',
          payload: buffer
        };
    }
  }

  /**
   * Parses native 64-byte Universal Header XBF payload.
   */
  parseXBF(buffer) {
    if (buffer.byteLength < this.headerSize) {
      console.warn('StreamParser: Buffer shorter than 64-byte universal header');
      return null;
    }

    const dataView = new DataView(buffer);
    const formatType = dataView.getUint32(8, true);
    const schemaVersion = dataView.getUint32(12, true);
    const vertexCount = Number(dataView.getBigUint64(16, true));
    const indexCount = Number(dataView.getBigUint64(24, true));
    const stride = dataView.getUint32(32, true) || 32;
    const commandId = dataView.getUint32(36, true);

    this.lastFrameId = (this.lastFrameId + 1) & 0xFFFFFFFF;

    const vertexBytesLen = vertexCount * stride;
    const indexBytesLen = indexCount * 4;

    let float32View = null;
    let uint32Indices = null;
    let transformMatrix = null;

    if (commandId === CommandID.MATRIX_UPDATE && buffer.byteLength >= 64 + 64) {
      transformMatrix = new Float32Array(buffer, 64, 16);
    } else if (vertexBytesLen > 0 && buffer.byteLength >= 64 + vertexBytesLen) {
      const floatCount = vertexBytesLen / 4;
      float32View = new Float32Array(buffer, 64, floatCount);

      if (indexCount > 0 && buffer.byteLength >= 64 + vertexBytesLen + indexBytesLen) {
        uint32Indices = new Uint32Array(buffer, 64 + vertexBytesLen, indexCount);
      }
    }

    return {
      format: 'XBF',
      status: 'READY',
      formatType,
      schemaVersion,
      vertexCount,
      indexCount,
      stride,
      commandId,
      frameId: this.lastFrameId,
      float32View,
      uint32Indices,
      transformMatrix,
      payload: buffer,
      rawBuffer: buffer
    };
  }

  /**
   * Parses or packages ASCII STEP ISO 10303-21 data for downstream / backend conversion.
   */
  parseSTEP(buffer) {
    const text = new TextDecoder('latin1').decode(buffer);
    return {
      format: 'STEP',
      status: 'NEEDS_BACKEND_CONVERSION',
      payload: text,
      rawBuffer: buffer,
      vertexCount: 0,
      indexCount: 0
    };
  }

  /**
   * Parses Binary or ASCII STL files into standard interleaved 32-byte Float32Array.
   */
  parseSTL(buffer) {
    const textPreview = new TextDecoder('ascii').decode(new Uint8Array(buffer, 0, Math.min(buffer.byteLength, 80)));
    if (textPreview.trim().startsWith('solid')) {
      return this.parseAsciiSTL(buffer);
    } else {
      return this.parseBinarySTL(buffer);
    }
  }

  parseBinarySTL(buffer) {
    if (buffer.byteLength < 84) return null;
    const dataView = new DataView(buffer);
    const triCount = dataView.getUint32(80, true);
    const stride = 8; // [px, py, pz, nx, ny, nz, u, v]
    const totalVerts = triCount * 3;
    const vbo = new Float32Array(totalVerts * stride);
    const indices = new Uint32Array(totalVerts);

    let offset = 84;
    let vIdx = 0;

    for (let t = 0; t < triCount; t++) {
      if (offset + 50 > buffer.byteLength) break;
      const nx = dataView.getFloat32(offset, true);
      const ny = dataView.getFloat32(offset + 4, true);
      const nz = dataView.getFloat32(offset + 8, true);
      offset += 12;

      for (let v = 0; v < 3; v++) {
        const px = dataView.getFloat32(offset, true);
        const py = dataView.getFloat32(offset + 4, true);
        const pz = dataView.getFloat32(offset + 8, true);
        offset += 12;

        const base = vIdx * stride;
        vbo[base + 0] = px;
        vbo[base + 1] = py;
        vbo[base + 2] = pz;
        vbo[base + 3] = nx;
        vbo[base + 4] = ny;
        vbo[base + 5] = nz;
        vbo[base + 6] = 0.0;
        vbo[base + 7] = 0.0;

        indices[vIdx] = vIdx;
        vIdx++;
      }
      offset += 2; // Skip 2-byte attribute byte count
    }

    return {
      format: 'STL',
      status: 'READY',
      formatType: FormatType.TRIANGULATED_MESH,
      schemaVersion: 0x00000008,
      vertexCount: vIdx,
      indexCount: vIdx,
      stride: 32,
      commandId: CommandID.FULL_SYNC,
      frameId: ++this.lastFrameId,
      float32View: vbo.subarray(0, vIdx * stride),
      uint32Indices: indices.subarray(0, vIdx),
      payload: buffer
    };
  }

  parseAsciiSTL(buffer) {
    const text = new TextDecoder('latin1').decode(buffer);
    const lines = text.split(/\r?\n/);
    const positions = [];
    const normals = [];
    let curNorm = [0, 0, 1];

    for (let line of lines) {
      line = line.trim();
      if (line.startsWith('facet normal')) {
        const parts = line.split(/\s+/);
        curNorm = [parseFloat(parts[2]) || 0, parseFloat(parts[3]) || 0, parseFloat(parts[4]) || 0];
      } else if (line.startsWith('vertex')) {
        const parts = line.split(/\s+/);
        positions.push([parseFloat(parts[1]) || 0, parseFloat(parts[2]) || 0, parseFloat(parts[3]) || 0]);
        normals.push([...curNorm]);
      }
    }

    const vertCount = positions.length;
    const stride = 8;
    const vbo = new Float32Array(vertCount * stride);
    const indices = new Uint32Array(vertCount);

    for (let i = 0; i < vertCount; i++) {
      const base = i * stride;
      vbo[base + 0] = positions[i][0];
      vbo[base + 1] = positions[i][1];
      vbo[base + 2] = positions[i][2];
      vbo[base + 3] = normals[i][0];
      vbo[base + 4] = normals[i][1];
      vbo[base + 5] = normals[i][2];
      vbo[base + 6] = 0.0;
      vbo[base + 7] = 0.0;
      indices[i] = i;
    }

    return {
      format: 'STL',
      status: 'READY',
      formatType: FormatType.TRIANGULATED_MESH,
      schemaVersion: 0x00000008,
      vertexCount: vertCount,
      indexCount: vertCount,
      stride: 32,
      commandId: CommandID.FULL_SYNC,
      frameId: ++this.lastFrameId,
      float32View: vbo,
      uint32Indices: indices,
      payload: buffer
    };
  }

  /**
   * Sends backpressure frame acknowledgement token (0x0A) to server.
   * @param {WebSocket} ws
   * @param {number} [frameId]
   */
  sendAck(ws, frameId = 0) {
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    const ackBuf = new ArrayBuffer(4);
    const view = new DataView(ackBuf);
    view.setUint32(0, frameId || this.lastFrameId, true);
    ws.send(ackBuf);
  }
}

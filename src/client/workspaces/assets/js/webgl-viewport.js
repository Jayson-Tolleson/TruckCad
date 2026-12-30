/* Lightweight native WebGL mill viewport. No third-party 3D framework. */
const VERTEX_SHADER = `
attribute vec3 aPosition;
attribute vec3 aColor;
uniform mat4 uMvp;
uniform float uPointSize;
varying vec3 vColor;
void main() {
  gl_Position = uMvp * vec4(aPosition, 1.0);
  gl_PointSize = uPointSize;
  vColor = aColor;
}`;
const FRAGMENT_SHADER = `
precision mediump float;
varying vec3 vColor;
void main() {
  gl_FragColor = vec4(vColor, 1.0);
}`;

function vec3Normalize(v) {
  const n = Math.hypot(v[0], v[1], v[2]) || 1;
  return [v[0] / n, v[1] / n, v[2] / n];
}
function vec3Cross(a, b) {
  return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
}
function vec3Dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
function mat4Multiply(a, b) {
  const out = new Float32Array(16);
  for (let col = 0; col < 4; col++) {
    for (let row = 0; row < 4; row++) {
      out[col * 4 + row] =
        a[0 * 4 + row] * b[col * 4 + 0] +
        a[1 * 4 + row] * b[col * 4 + 1] +
        a[2 * 4 + row] * b[col * 4 + 2] +
        a[3 * 4 + row] * b[col * 4 + 3];
    }
  }
  return out;
}
function perspective(fovy, aspect, near, far) {
  const f = 1 / Math.tan(fovy / 2);
  const nf = 1 / (near - far);
  const out = new Float32Array(16);
  out[0] = f / aspect;
  out[5] = f;
  out[10] = (far + near) * nf;
  out[11] = -1;
  out[14] = 2 * far * near * nf;
  return out;
}
function lookAt(eye, center, up) {
  const z = vec3Normalize([eye[0] - center[0], eye[1] - center[1], eye[2] - center[2]]);
  const x = vec3Normalize(vec3Cross(up, z));
  const y = vec3Cross(z, x);
  const out = new Float32Array(16);
  out[0] = x[0]; out[1] = y[0]; out[2] = z[0]; out[3] = 0;
  out[4] = x[1]; out[5] = y[1]; out[6] = z[1]; out[7] = 0;
  out[8] = x[2]; out[9] = y[2]; out[10] = z[2]; out[11] = 0;
  out[12] = -vec3Dot(x, eye); out[13] = -vec3Dot(y, eye); out[14] = -vec3Dot(z, eye); out[15] = 1;
  return out;
}
function rgb(hex) {
  const raw = hex.replace('#', '');
  return [parseInt(raw.slice(0, 2), 16) / 255, parseInt(raw.slice(2, 4), 16) / 255, parseInt(raw.slice(4, 6), 16) / 255];
}
function scaleColor(color, factor) { return color.map(channel => Math.max(0, Math.min(1, channel * factor))); }

export class WebGLCncViewport {
  constructor(canvas) {
    this.canvas = canvas;
    this.gl = canvas.getContext('webgl', { antialias: true, alpha: false, powerPreference: 'high-performance' });
    this.ready = false;
    this.yaw = -0.82;
    this.pitch = 0.53;
    this.radius = 980;
    this.target = [0, 0, -25];
    this.drag = null;
    this.program = null;
    this.buffers = {};
    if (!this.gl) return;
    try {
      this.program = this.createProgram(VERTEX_SHADER, FRAGMENT_SHADER);
      this.buffers = {
        triangles: this.gl.createBuffer(),
        lines: this.gl.createBuffer(),
        points: this.gl.createBuffer()
      };
      this.locations = {
        position: this.gl.getAttribLocation(this.program, 'aPosition'),
        color: this.gl.getAttribLocation(this.program, 'aColor'),
        mvp: this.gl.getUniformLocation(this.program, 'uMvp'),
        pointSize: this.gl.getUniformLocation(this.program, 'uPointSize')
      };
      this.gl.enable(this.gl.DEPTH_TEST);
      this.gl.depthFunc(this.gl.LEQUAL);
      this.gl.clearColor(0.035, 0.075, 0.11, 1);
      this.attachControls();
      this.ready = true;
    } catch (error) {
      console.warn('[CNC viewport] WebGL setup failed; using canvas fallback.', error);
    }
  }

  createProgram(vertexSource, fragmentSource) {
    const gl = this.gl;
    const compile = (type, source) => {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
        const message = gl.getShaderInfoLog(shader);
        gl.deleteShader(shader);
        throw new Error(message || 'Shader compile failure');
      }
      return shader;
    };
    const program = gl.createProgram();
    gl.attachShader(program, compile(gl.VERTEX_SHADER, vertexSource));
    gl.attachShader(program, compile(gl.FRAGMENT_SHADER, fragmentSource));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
    return program;
  }

  resetCamera() {
    this.yaw = -0.82;
    this.pitch = 0.53;
    this.radius = 980;
    this.target = [0, 0, -25];
    this.lastScene?.();
  }

  attachControls() {
    this.canvas.style.touchAction = 'none';
    this.canvas.addEventListener('pointerdown', event => {
      this.drag = { x: event.clientX, y: event.clientY, button: event.button, shift: event.shiftKey || event.button === 2 };
      this.canvas.setPointerCapture?.(event.pointerId);
    });
    this.canvas.addEventListener('pointermove', event => {
      if (!this.drag) return;
      const dx = event.clientX - this.drag.x;
      const dy = event.clientY - this.drag.y;
      this.drag.x = event.clientX; this.drag.y = event.clientY;
      if (this.drag.shift) {
        const pan = this.radius * 0.0015;
        this.target[0] += dx * pan;
        this.target[1] -= dy * pan;
      } else {
        this.yaw += dx * 0.008;
        this.pitch = Math.max(0.08, Math.min(1.42, this.pitch + dy * 0.006));
      }
      this.lastScene?.();
    });
    const stop = () => { this.drag = null; };
    this.canvas.addEventListener('pointerup', stop);
    this.canvas.addEventListener('pointercancel', stop);
    this.canvas.addEventListener('contextmenu', event => event.preventDefault());
    this.canvas.addEventListener('wheel', event => {
      event.preventDefault();
      this.radius = Math.max(240, Math.min(5000, this.radius * (event.deltaY > 0 ? 1.09 : 0.92)));
      this.lastScene?.();
    }, { passive: false });
  }

  addVertex(list, point, color) {
    list.push(point[0], point[1], point[2], color[0], color[1], color[2]);
  }

  addTriangle(list, a, b, c, color) {
    this.addVertex(list, a, color); this.addVertex(list, b, color); this.addVertex(list, c, color);
  }

  addQuad(list, a, b, c, d, color) {
    this.addTriangle(list, a, b, c, color);
    this.addTriangle(list, a, c, d, color);
  }

  addBox(list, x, y, z, w, d, h, colorHex) {
    const c = rgb(colorHex);
    const v = [
      [x, y, z], [x + w, y, z], [x + w, y + d, z], [x, y + d, z],
      [x, y, z + h], [x + w, y, z + h], [x + w, y + d, z + h], [x, y + d, z + h]
    ];
    this.addQuad(list, v[4], v[5], v[6], v[7], scaleColor(c, 1.2));
    this.addQuad(list, v[0], v[3], v[2], v[1], scaleColor(c, 0.55));
    this.addQuad(list, v[0], v[1], v[5], v[4], scaleColor(c, 0.82));
    this.addQuad(list, v[1], v[2], v[6], v[5], scaleColor(c, 0.66));
    this.addQuad(list, v[2], v[3], v[7], v[6], scaleColor(c, 0.72));
    this.addQuad(list, v[3], v[0], v[4], v[7], scaleColor(c, 0.9));
  }

  addLine(list, a, b, colorHex) {
    const c = rgb(colorHex);
    this.addVertex(list, a, c); this.addVertex(list, b, c);
  }

  addCylinderX(list, cx, cy, cz, radius, length, colorHex, segments = 28) {
    const c = rgb(colorHex);
    for (let i = 0; i < segments; i++) {
      const a0 = i / segments * Math.PI * 2;
      const a1 = (i + 1) / segments * Math.PI * 2;
      const y0 = cy + Math.cos(a0) * radius, z0 = cz + Math.sin(a0) * radius;
      const y1 = cy + Math.cos(a1) * radius, z1 = cz + Math.sin(a1) * radius;
      const p0 = [cx - length / 2, y0, z0], p1 = [cx + length / 2, y0, z0];
      const p2 = [cx + length / 2, y1, z1], p3 = [cx - length / 2, y1, z1];
      this.addQuad(list, p0, p1, p2, p3, scaleColor(c, 0.72 + 0.28 * Math.abs(Math.cos((a0 + a1) / 2))));
      this.addTriangle(list, [cx - length / 2, cy, cz], p3, p0, scaleColor(c, 0.85));
      this.addTriangle(list, [cx + length / 2, cy, cz], p1, p2, scaleColor(c, 1.12));
    }
  }

  addCylinderZ(list, cx, cy, z0, radius, height, colorHex, segments = 24) {
    const c = rgb(colorHex);
    for (let i = 0; i < segments; i++) {
      const a0 = i / segments * Math.PI * 2;
      const a1 = (i + 1) / segments * Math.PI * 2;
      const p0 = [cx + Math.cos(a0) * radius, cy + Math.sin(a0) * radius, z0];
      const p1 = [cx + Math.cos(a1) * radius, cy + Math.sin(a1) * radius, z0];
      const p2 = [p1[0], p1[1], z0 + height];
      const p3 = [p0[0], p0[1], z0 + height];
      const shade = 0.72 + 0.28 * Math.abs(Math.cos((a0 + a1) / 2));
      this.addQuad(list, p0, p1, p2, p3, scaleColor(c, shade));
      this.addTriangle(list, [cx, cy, z0], p1, p0, scaleColor(c, 0.72));
      this.addTriangle(list, [cx, cy, z0 + height], p3, p2, scaleColor(c, 1.12));
    }
  }

  addConeZ(list, cx, cy, tipZ, radius, height, colorHex, segments = 24) {
    const c = rgb(colorHex);
    const tip = [cx, cy, tipZ];
    for (let i = 0; i < segments; i++) {
      const a0 = i / segments * Math.PI * 2;
      const a1 = (i + 1) / segments * Math.PI * 2;
      const p0 = [cx + Math.cos(a0) * radius, cy + Math.sin(a0) * radius, tipZ + height];
      const p1 = [cx + Math.cos(a1) * radius, cy + Math.sin(a1) * radius, tipZ + height];
      this.addTriangle(list, tip, p0, p1, scaleColor(c, 0.72 + 0.28 * Math.abs(Math.cos((a0 + a1) / 2))));
      this.addTriangle(list, [cx, cy, tipZ + height], p1, p0, scaleColor(c, 0.8));
    }
  }

  addSphere(list, cx, cy, cz, radius, colorHex, segments = 18, rings = 8) {
    const c = rgb(colorHex);
    for (let ring = 0; ring < rings; ring++) {
      const v0 = -Math.PI / 2 + ring / rings * Math.PI;
      const v1 = -Math.PI / 2 + (ring + 1) / rings * Math.PI;
      for (let seg = 0; seg < segments; seg++) {
        const u0 = seg / segments * Math.PI * 2;
        const u1 = (seg + 1) / segments * Math.PI * 2;
        const point = (u, v) => [
          cx + radius * Math.cos(v) * Math.cos(u),
          cy + radius * Math.cos(v) * Math.sin(u),
          cz + radius * Math.sin(v)
        ];
        const p00 = point(u0, v0), p10 = point(u1, v0);
        const p11 = point(u1, v1), p01 = point(u0, v1);
        this.addQuad(list, p00, p10, p11, p01, scaleColor(c, 0.78 + 0.22 * Math.max(0, Math.sin((v0 + v1) / 2 + 0.7))));
      }
    }
  }

  buildScene(machine) {
    const triangles = [];
    const lines = [];
    const points = [];
    const cfg = machine.config;
    const stock = machine.stock;
    const tool = machine.activeTool || cfg.tool;
    const tx = cfg.travelX, ty = cfg.travelY, tz = cfg.travelZ;
    const x0 = -tx / 2, y0 = -ty / 2;
    const baseZ = stock.baseZ - 90;
    const px = Math.max(-tx / 2, Math.min(tx / 2, machine.position.x));
    const py = Math.max(-ty / 2, Math.min(ty / 2, machine.position.y));
    const pz = Math.max(-tz + 5, Math.min(tz - 15, machine.position.z));

    // Welded base, bed and T-slot table.
    this.addBox(triangles, -tx / 2 - 100, -ty / 2 - 95, baseZ, tx + 200, ty + 190, 78, '#344a5d');
    this.addBox(triangles, x0 - 15, y0 - 15, stock.baseZ - 28, tx + 30, ty + 30, 28, '#708696');
    for (let x = x0 + 12; x < tx / 2; x += 25) {
      this.addLine(lines, [x, y0, stock.baseZ + 0.8], [x, -y0, stock.baseZ + 0.8], '#334e60');
    }

    // Gantry columns, guide rails and moving bridge.
    this.addBox(triangles, -tx / 2 - 58, -ty / 2 - 45, baseZ + 78, 48, ty + 90, tz + 85, '#435c70');
    this.addBox(triangles, tx / 2 + 10, -ty / 2 - 45, baseZ + 78, 48, ty + 90, tz + 85, '#435c70');
    this.addBox(triangles, -tx / 2 - 65, -ty / 2 - 54, tz + 60, tx + 130, 46, 42, '#60798c');
    this.addBox(triangles, -tx / 2 - 65, ty / 2 + 8, tz + 60, tx + 130, 46, 42, '#60798c');
    this.addBox(triangles, -tx / 2 - 60, py - 45, tz + 28, tx + 120, 90, 58, '#7e95a5');
    this.addBox(triangles, px - 48, py - 47, tz + 18, 96, 94, 66, '#93a7b4');
    this.addBox(triangles, px - 30, py - 31, pz + 90, 60, 62, 75, '#516b7f');
    this.addBox(triangles, px - 21, py - 21, pz + 49, 42, 42, 50, '#c2ced5');
    this.addCylinderZ(triangles, px, py, pz + 34, 15, 20, '#aebec8', 24);
    this.addCylinderZ(triangles, px, py, pz + 54, 20, 12, '#708695', 24);
    // Rotating index marks make spindle-on / spindle-off state visible in the 3D viewport.
    const spin = machine.spindleAngle || 0;
    for (let mark = 0; mark < 3; mark++) {
      const angle = spin + mark * Math.PI * 2 / 3;
      this.addLine(lines,
        [px + Math.cos(angle) * 12, py + Math.sin(angle) * 12, pz + 45],
        [px + Math.cos(angle) * 18, py + Math.sin(angle) * 18, pz + 45], '#f1d59b');
    }
    const toolRadius = Math.max(0.5, Number(tool.diameter) / 2);
    if (tool.type === 'vbit' || tool.type === 'drill') {
      const included = Math.max(10, Math.min(170, Number(tool.includedAngle) || 90)) * Math.PI / 180;
      const tipHeight = Math.max(2, toolRadius / Math.max(0.08, Math.tan(included / 2)));
      this.addConeZ(triangles, px, py, pz, toolRadius, tipHeight, tool.type === 'drill' ? '#bdc9d1' : '#d0dbe2');
      this.addCylinderZ(triangles, px, py, pz + tipHeight, toolRadius * 0.9, Math.max(5, 34 - tipHeight), '#dce5ea');
    } else {
      this.addCylinderZ(triangles, px, py, pz + (tool.type === 'ball' ? toolRadius : 0), toolRadius, Math.max(8, 32 - toolRadius), '#dce5ea');
      if (tool.type === 'ball') this.addSphere(triangles, px, py, pz + toolRadius, toolRadius, '#e7eef2', 18, 7);
    }

    // Tool changer bank: six holder pockets, active pocket highlighted.
    for (let slot = 0; slot < 6; slot++) {
      const x = -tx / 2 - 82 + slot * 25;
      const active = slot + 1 === Number(tool.number || 1);
      this.addBox(triangles, x, -ty / 2 - 83, tz + 5, 17, 22, 24, active ? '#d6a35f' : '#435d70');
      this.addCylinderX(triangles, x + 8.5, -ty / 2 - 72, tz + 35, 5, 25, active ? '#e7c184' : '#91a5b2', 12);
    }

    // Workholding is a separate machine fixture, not fused into the CAD source.
    if (cfg.workholding === 'Machine vise') {
      this.addBox(triangles, -stock.sizeX / 2 - 18, -stock.sizeY / 2 - 42, stock.baseZ - 18, stock.sizeX + 36, 26, 18, '#536c7d');
      this.addBox(triangles, -stock.sizeX / 2 - 14, -stock.sizeY / 2 - 18, stock.baseZ, stock.sizeX + 28, 12, 30, '#8297a5');
      this.addBox(triangles, -stock.sizeX / 2 - 14, stock.sizeY / 2 + 6, stock.baseZ, stock.sizeX + 28, 12, 30, '#8297a5');
    } else if (cfg.workholding === 'Fixture plate') {
      this.addBox(triangles, -stock.sizeX / 2 - 32, -stock.sizeY / 2 - 32, stock.baseZ - 15, stock.sizeX + 64, stock.sizeY + 64, 15, '#536c7d');
    } else if (cfg.workholding === 'Low-profile clamps') {
      for (const sxSign of [-1, 1]) for (const sySign of [-1, 1]) {
        this.addBox(triangles, sxSign * (stock.sizeX / 2 + 10) - 14, sySign * (stock.sizeY / 2 + 10) - 14, stock.baseZ - 5, 28, 28, 8, '#899ca8');
      }
    }

    // Optional A-axis rotary attachment with jaws rotated by the programmed A coordinate.
    if (cfg.fourthAxis) {
      const z = stock.baseZ + stock.thickness / 2;
      const cxLeft = -stock.sizeX / 2 - 32;
      const cxRight = stock.sizeX / 2 + 32;
      this.addCylinderX(triangles, cxLeft, 0, z, 23, 48, '#80939e');
      this.addCylinderX(triangles, cxRight, 0, z, 23, 48, '#80939e');
      const angle0 = machine.position.a * Math.PI / 180;
      for (let jaw = 0; jaw < 3; jaw++) {
        const angle = angle0 + jaw * Math.PI * 2 / 3;
        const yy = Math.cos(angle) * 17;
        const zz = z + Math.sin(angle) * 17;
        this.addBox(triangles, cxLeft - 6, yy - 4, zz - 4, 12, 8, 8, '#d0d9de');
        this.addBox(triangles, cxRight - 6, yy - 4, zz - 4, 12, 8, 8, '#d0d9de');
      }
      this.addCylinderX(triangles, 0, 0, z, 10, stock.sizeX, '#9caeb8', 24);
    }

    // Separate raw stock and its height-field top surface.
    const materialColors = {
      '6061-T6 Aluminum': [0.69, 0.76, 0.81], '7075-T6 Aluminum': [0.63, 0.72, 0.78],
      '1018 Steel': [0.48, 0.54, 0.59], 'Stainless 316': [0.74, 0.79, 0.83],
      'Brass': [0.76, 0.59, 0.31], 'ABS': [0.28, 0.48, 0.61],
      'PLA': [0.62, 0.36, 0.47], 'Wood': [0.64, 0.45, 0.27]
    };
    const materialColor = materialColors[cfg.stockMaterial] || [0.69, 0.76, 0.81];
    const rotaryBlank = cfg.fourthAxis && cfg.workholding === 'Rotary chuck';
    if (rotaryBlank) {
      this.addCylinderX(triangles, 0, 0, -stock.thickness / 2, Math.min(stock.sizeY, stock.thickness) / 2, stock.sizeX, '#b88f62', 48);
    }
    for (let j = 0; !rotaryBlank && j < stock.ny; j++) {
      for (let i = 0; i < stock.nx; i++) {
        const h = stock.heights[j * stock.nx + i];
        const x = -stock.sizeX / 2 + i * stock.cellX;
        const y = -stock.sizeY / 2 + j * stock.cellY;
        const depth = Math.max(0, -h);
        const col = [
          Math.max(0.12, materialColor[0] - depth / 280),
          Math.max(0.10, materialColor[1] - depth / 330),
          Math.max(0.08, materialColor[2] - depth / 390)
        ];
        this.addQuad(triangles,
          [x, y, h], [x + stock.cellX, y, h], [x + stock.cellX, y + stock.cellY, h], [x, y + stock.cellY, h], col);
      }
    }
    // Stock perimeter walls down to the blank's bottom plane.
    const sx = stock.sizeX, sy = stock.sizeY, bz = stock.baseZ;
    if (!rotaryBlank) this.addQuad(triangles, [-sx/2,-sy/2,bz], [sx/2,-sy/2,bz], [sx/2,-sy/2,0], [-sx/2,-sy/2,0], rgb('#80603f'));
    if (!rotaryBlank) {
      this.addQuad(triangles, [sx/2,-sy/2,bz], [sx/2,sy/2,bz], [sx/2,sy/2,0], [sx/2,-sy/2,0], rgb('#98724b'));
      this.addQuad(triangles, [sx/2,sy/2,bz], [-sx/2,sy/2,bz], [-sx/2,sy/2,0], [sx/2,sy/2,0], rgb('#80603f'));
      this.addQuad(triangles, [-sx/2,sy/2,bz], [-sx/2,-sy/2,bz], [-sx/2,-sy/2,0], [-sx/2,sy/2,0], rgb('#98724b'));
    }

    if (cfg.coolant) {
      this.addLine(lines, [px + 42, py - 34, pz + 74], [px + 18, py - 12, pz + 10], '#68b8d4');
    }

    // Floor grid and XYZ axes.
    const extent = Math.max(tx, ty) * 0.72;
    for (let n = -8; n <= 8; n++) {
      const k = n * extent / 8;
      this.addLine(lines, [k, -extent, baseZ - 3], [k, extent, baseZ - 3], '#213b4d');
      this.addLine(lines, [-extent, k, baseZ - 3], [extent, k, baseZ - 3], '#213b4d');
    }
    this.addLine(lines, [0, 0, 0], [90, 0, 0], '#e46e6e');
    this.addLine(lines, [0, 0, 0], [0, 90, 0], '#70c994');
    this.addLine(lines, [0, 0, 0], [0, 0, 90], '#6caceb');

    // Planned toolpath; rapids and feed moves are visually distinct.
    for (const segment of machine.program?.segments || []) {
      this.addLine(lines, [segment.from.x, segment.from.y, segment.from.z], [segment.to.x, segment.to.y, segment.to.z],
        segment.rapid ? '#4c9ce9' : segment.spindleOn ? '#ff9a4e' : '#6fc4b2');
    }

    // Cutting chips are particle points in the same world coordinate system.
    for (const chip of machine.chips) {
      const c = [0.96, 0.78, 0.45];
      this.addVertex(points, [chip.x, chip.y, chip.z], c);
    }
    return { triangles: new Float32Array(triangles), lines: new Float32Array(lines), points: new Float32Array(points) };
  }

  drawBuffer(data, buffer, mode, pointSize = 1) {
    const gl = this.gl;
    if (!data.length) return;
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW);
    gl.enableVertexAttribArray(this.locations.position);
    gl.enableVertexAttribArray(this.locations.color);
    gl.vertexAttribPointer(this.locations.position, 3, gl.FLOAT, false, 24, 0);
    gl.vertexAttribPointer(this.locations.color, 3, gl.FLOAT, false, 24, 12);
    gl.uniform1f(this.locations.pointSize, pointSize);
    gl.drawArrays(mode, 0, data.length / 6);
  }

  render(machine) {
    if (!this.ready) return;
    const gl = this.gl;
    const w = this.canvas.width, h = this.canvas.height;
    gl.viewport(0, 0, w, h);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.useProgram(this.program);

    const cfg = machine.config;
    const focus = [0, 0, -Math.max(5, cfg.stockZ / 2)];
    const target = this.target;
    target[2] = focus[2] + (target[2] - focus[2]) * 0.985;
    const cosPitch = Math.cos(this.pitch);
    const eye = [
      target[0] + this.radius * cosPitch * Math.cos(this.yaw),
      target[1] + this.radius * cosPitch * Math.sin(this.yaw),
      target[2] + this.radius * Math.sin(this.pitch)
    ];
    const proj = perspective(Math.PI / 4, w / Math.max(1, h), 1, 12000);
    const view = lookAt(eye, target, [0, 0, 1]);
    const mvp = mat4Multiply(proj, view);
    gl.uniformMatrix4fv(this.locations.mvp, false, mvp);

    const scene = this.buildScene(machine);
    this.drawBuffer(scene.triangles, this.buffers.triangles, gl.TRIANGLES, 1);
    this.drawBuffer(scene.lines, this.buffers.lines, gl.LINES, 1);
    gl.disable(gl.DEPTH_TEST);
    this.drawBuffer(scene.points, this.buffers.points, gl.POINTS, 4);
    gl.enable(gl.DEPTH_TEST);
    this.lastScene = () => this.render(machine);
  }

  dispose() {
    if (!this.gl) return;
    for (const buffer of Object.values(this.buffers)) this.gl.deleteBuffer(buffer);
    if (this.program) this.gl.deleteProgram(this.program);
  }
}

import { formatDuration } from './gcode-engine.js';
import { WebGLCncViewport } from './webgl-viewport.js';

function clamp(value, min, max) { return Math.max(min, Math.min(max, value)); }
function mix(a, b, t) { return a + (b - a) * t; }

const BUILTIN_TOOLS = [
  { number: 1, name: '6 mm Flat End Mill', type: 'flat', diameter: 6, includedAngle: 90 },
  { number: 2, name: '6 mm Ball Nose', type: 'ball', diameter: 6, includedAngle: 90 },
  { number: 3, name: '90° V-bit', type: 'vbit', diameter: 12, includedAngle: 90 },
  { number: 4, name: '6 mm Drill', type: 'drill', diameter: 6, includedAngle: 118 },
  { number: 5, name: '20 mm Face Mill', type: 'flat', diameter: 20, includedAngle: 90 },
  { number: 6, name: '3 mm Flat End Mill', type: 'flat', diameter: 3, includedAngle: 90 }
];

class HeightFieldStock {
  constructor(config = {}) { this.configure(config); }

  configure(config = {}) {
    this.sizeX = Math.max(10, Number(config.sizeX) || 160);
    this.sizeY = Math.max(10, Number(config.sizeY) || 100);
    this.thickness = Math.max(1, Number(config.thickness) || 20);
    this.nx = clamp(Math.round(Number(config.resolutionX) || 48), 12, 120);
    this.ny = clamp(Math.round(Number(config.resolutionY) || 36), 12, 120);
    this.cellX = this.sizeX / this.nx;
    this.cellY = this.sizeY / this.ny;
    this.baseZ = -this.thickness;
    this.heights = new Float32Array(this.nx * this.ny);
    this.heights.fill(0);
  }

  reset() { this.heights.fill(0); }

  cutSegment(from, to, tool) {
    const dx = to.x - from.x;
    const dy = to.y - from.y;
    const distance = Math.hypot(dx, dy, to.z - from.z);
    const step = Math.max(0.5, Math.min(this.cellX, this.cellY) * 0.42);
    const count = Math.max(1, Math.ceil(distance / step));
    const radius = Math.max(0.25, (Number(tool?.diameter) || 6) / 2);
    const toolType = tool?.type || 'flat';
    const angle = (Number(tool?.includedAngle) || 90) * Math.PI / 180;
    const tanHalf = Math.max(0.05, Math.tan(angle / 2));

    for (let s = 0; s <= count; s++) {
      const t = s / count;
      const x = from.x + dx * t;
      const y = from.y + dy * t;
      const z = from.z + (to.z - from.z) * t;
      const minI = clamp(Math.floor((x - radius + this.sizeX / 2) / this.cellX), 0, this.nx - 1);
      const maxI = clamp(Math.floor((x + radius + this.sizeX / 2) / this.cellX), 0, this.nx - 1);
      const minJ = clamp(Math.floor((y - radius + this.sizeY / 2) / this.cellY), 0, this.ny - 1);
      const maxJ = clamp(Math.floor((y + radius + this.sizeY / 2) / this.cellY), 0, this.ny - 1);
      for (let j = minJ; j <= maxJ; j++) {
        const py = -this.sizeY / 2 + (j + 0.5) * this.cellY;
        for (let i = minI; i <= maxI; i++) {
          const px = -this.sizeX / 2 + (i + 0.5) * this.cellX;
          const radial = Math.hypot(px - x, py - y);
          if (radial > radius) continue;
          let cutZ = z;
          if (toolType === 'ball') {
            cutZ = z + radius - Math.sqrt(Math.max(0, radius * radius - radial * radial));
          } else if (toolType === 'vbit') {
            cutZ = z + radial / tanHalf;
          } else if (toolType === 'drill') {
            const tipLength = radius / tanHalf;
            cutZ = z + Math.min(tipLength, radial / tanHalf);
          }
          const index = j * this.nx + i;
          this.heights[index] = Math.max(this.baseZ, Math.min(this.heights[index], cutZ));
        }
      }
    }
  }

  get(x, y) {
    const i = clamp(Math.floor((x + this.sizeX / 2) / this.cellX), 0, this.nx - 1);
    const j = clamp(Math.floor((y + this.sizeY / 2) / this.cellY), 0, this.ny - 1);
    return this.heights[j * this.nx + i];
  }

  getRemovedVolumeApprox() {
    let volume = 0;
    for (const height of this.heights) volume += (0 - height) * this.cellX * this.cellY;
    return volume;
  }
}

export class CncMachineSimulator {
  constructor(canvas, options = {}) {
    this.canvas = canvas;
    this.webgl = new WebGLCncViewport(canvas);
    this.ctx = this.webgl.ready ? null : canvas.getContext('2d');
    this.options = options;
    this.config = {
      travelX: 600, travelY: 400, travelZ: 300,
      spindleRpm: 12000, spindlePower: 2.2,
      fourthAxis: false, coolant: false,
      chips: true, simulationSpeed: 12,
      stockX: 160, stockY: 100, stockZ: 20,
      tool: { number: 1, name: '6 mm Flat End Mill', type: 'flat', diameter: 6, includedAngle: 90 }
    };
    this.stock = new HeightFieldStock({ sizeX: this.config.stockX, sizeY: this.config.stockY, thickness: this.config.stockZ });
    this.program = null;
    this.activeTool = { ...this.config.tool };
    this.segmentIndex = 0;
    this.segmentProgress = 0;
    this.position = { x: 0, y: 0, z: 30, a: 0 };
    this.playing = false;
    this.finished = false;
    this.lastFrame = 0;
    this.raf = 0;
    this.chips = [];
    this.pathHistory = [];
    this.spindleAngle = 0;
    this.resizeObserver = typeof ResizeObserver !== 'undefined'
      ? new ResizeObserver(() => this.resize()) : null;
    this.resizeObserver?.observe(canvas);
    this.resize();
    this.render();
    this.loop = this.loop.bind(this);
  }

  resize() {
    const rect = this.canvas.getBoundingClientRect();
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    this.canvas.width = Math.max(640, Math.round(rect.width * dpr));
    this.canvas.height = Math.max(420, Math.round(rect.height * dpr));
    if (this.ctx) this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.viewWidth = rect.width || 960;
    this.viewHeight = rect.height || 620;
    this.render();
  }

  updateConfig(next = {}) {
    this.config = { ...this.config, ...next, tool: { ...this.config.tool, ...(next.tool || {}) } };
    this.selectTool(this.config.tool.number);
    const stockChanged = ['stockX', 'stockY', 'stockZ'].some(key => next[key] !== undefined);
    if (stockChanged) {
      this.stock.configure({
        sizeX: this.config.stockX,
        sizeY: this.config.stockY,
        thickness: this.config.stockZ
      });
      this.pathHistory = [];
    }
    this.render();
  }

  setProgram(parsed) {
    this.pause();
    this.program = parsed;
    this.toolTable = parsed?.toolTable || {};
    this.segmentIndex = 0;
    this.segmentProgress = 0;
    this.finished = false;
    this.position = parsed?.segments?.[0]?.from ? { ...parsed.segments[0].from } : { x: 0, y: 0, z: 30, a: 0 };
    this.selectTool(parsed?.segments?.[0]?.tool || this.config.tool.number);
    this.stock.reset();
    this.pathHistory = [];
    this.chips = [];
    this.render();
    this.report();
  }

  play() {
    if (!this.program?.segments?.length || this.finished) {
      if (this.finished) this.reset();
      if (!this.program?.segments?.length) return;
    }
    this.playing = true;
    this.lastFrame = 0;
    if (!this.raf) this.raf = requestAnimationFrame(this.loop);
    this.report();
  }

  pause() {
    this.playing = false;
    if (this.raf) cancelAnimationFrame(this.raf);
    this.raf = 0;
    this.render();
    this.report();
  }

  reset() {
    this.pause();
    this.segmentIndex = 0;
    this.segmentProgress = 0;
    this.finished = false;
    this.position = this.program?.segments?.[0]?.from ? { ...this.program.segments[0].from } : { x: 0, y: 0, z: 30, a: 0 };
    this.selectTool(this.program?.segments?.[0]?.tool || this.config.tool.number);
    this.stock.reset();
    this.pathHistory = [];
    this.chips = [];
    this.render();
    this.report();
  }

  step() {
    if (!this.program?.segments?.length || this.finished) return;
    this.pause();
    const segment = this.program.segments[this.segmentIndex];
    if (this.options.beforeSegment?.(segment, this.segmentIndex) === true) {
      this.report();
      return;
    }
    this.applySegment(segment);
    this.segmentIndex += 1;
    if (this.segmentIndex >= this.program.segments.length) this.finished = true;
    this.render();
    this.report();
  }

  resolveTool(number) {
    const toolNumber = Math.max(1, Math.round(Number(number) || this.config.tool.number || 1));
    const custom = this.toolTable?.[toolNumber];
    if (custom) return {
      ...custom,
      number: toolNumber,
      name: custom.name || `Tool T${toolNumber}`,
      type: custom.type || 'flat',
      diameter: Number(custom.diameter) > 0 ? Number(custom.diameter) : 6,
      includedAngle: Number(custom.includedAngle) || 90
    };
    if (toolNumber === Number(this.config.tool.number)) return { ...this.config.tool, number: toolNumber };
    const preset = BUILTIN_TOOLS.find(tool => tool.number === toolNumber);
    return preset ? { ...preset } : { ...this.config.tool, number: toolNumber, name: `${this.config.tool.name} (T${toolNumber})` };
  }

  selectTool(number) {
    const next = this.resolveTool(number);
    if (this.activeTool?.number === next.number && this.activeTool?.type === next.type &&
        this.activeTool?.diameter === next.diameter && this.activeTool?.includedAngle === next.includedAngle) return;
    this.activeTool = next;
    this.render();
  }

  applySegment(segment) {
    this.selectTool(segment.tool);
    const start = { ...segment.from };
    const end = { ...segment.to };
    this.position = end;
    this.pathHistory.push({ from: start, to: end, rapid: segment.rapid, spindleOn: segment.spindleOn });
    if (!segment.rapid && segment.spindleOn && end.z < 0) {
      this.stock.cutSegment(start, end, this.activeTool || this.config.tool);
      if (this.config.chips) this.spawnChips(end, Math.max(3, Math.min(16, Math.ceil(segment.length / 8))));
    }
  }

  spawnChips(position, amount) {
    for (let i = 0; i < amount; i++) {
      this.chips.push({
        x: position.x + (Math.random() - 0.5) * 8,
        y: position.y + (Math.random() - 0.5) * 8,
        z: position.z + 1 + Math.random() * 2,
        vx: (Math.random() - 0.5) * 70,
        vy: (Math.random() - 0.5) * 70,
        vz: 20 + Math.random() * 80,
        life: 0.35 + Math.random() * 0.8
      });
    }
    if (this.chips.length > 800) this.chips.splice(0, this.chips.length - 800);
  }

  loop(timestamp) {
    this.raf = 0;
    if (!this.playing) return;
    const dt = this.lastFrame ? Math.min(0.08, (timestamp - this.lastFrame) / 1000) : 0.016;
    this.lastFrame = timestamp;
    const segment = this.program?.segments?.[this.segmentIndex];
    if (segment && this.options.beforeSegment?.(segment, this.segmentIndex) === true) {
      this.playing = false;
      this.report();
      return;
    }
    if (!segment) {
      this.playing = false;
      this.finished = true;
      this.render();
      this.report();
      return;
    }
    this.selectTool(segment.tool);

    const feed = segment.rapid ? 6500 : Math.max(20, segment.feed || 600);
    const distance = feed / 60 * dt * Math.max(0.25, Number(this.config.simulationSpeed) || 1);
    const remaining = Math.max(0, segment.length * (1 - this.segmentProgress));
    const fraction = segment.length < 1e-8 ? 1 : Math.min(1, distance / Math.max(1e-8, remaining));
    const nextProgress = Math.min(1, this.segmentProgress + (1 - this.segmentProgress) * fraction);
    const oldPosition = { ...this.position };
    this.segmentProgress = nextProgress;
    this.position = {
      x: mix(segment.from.x, segment.to.x, nextProgress),
      y: mix(segment.from.y, segment.to.y, nextProgress),
      z: mix(segment.from.z, segment.to.z, nextProgress),
      a: mix(segment.from.a, segment.to.a, nextProgress)
    };
    if (!segment.rapid && segment.spindleOn && this.position.z < 0) {
      this.stock.cutSegment(oldPosition, this.position, this.activeTool || this.config.tool);
      if (this.config.chips && Math.random() < 0.45) this.spawnChips(this.position, 2);
    }
    if (segment.spindleOn) this.spindleAngle += (segment.spindle || this.config.spindleRpm) * Math.PI * 2 / 60 * dt;
    this.updateChips(dt);

    if (this.segmentProgress >= 0.999999) {
      this.position = { ...segment.to };
      this.pathHistory.push({ from: { ...segment.from }, to: { ...segment.to }, rapid: segment.rapid, spindleOn: segment.spindleOn });
      this.segmentIndex += 1;
      this.segmentProgress = 0;
      if (this.segmentIndex >= this.program.segments.length) {
        this.playing = false;
        this.finished = true;
      }
    }
    this.render();
    if (this.options.onProgress) this.options.onProgress(this.getProgress());
    if (this.playing) this.raf = requestAnimationFrame(this.loop);
    else this.report();
  }

  updateChips(dt) {
    for (const chip of this.chips) {
      chip.x += chip.vx * dt;
      chip.y += chip.vy * dt;
      chip.z += chip.vz * dt;
      chip.vz -= 140 * dt;
      chip.life -= dt;
    }
    this.chips = this.chips.filter(chip => chip.life > 0 && chip.z > this.stock.baseZ);
  }

  getProgress() {
    const total = this.program?.segments?.length || 0;
    return {
      current: Math.min(total, this.segmentIndex + (this.segmentProgress > 0 ? this.segmentProgress : 0)),
      total,
      percent: total ? Math.min(100, (this.segmentIndex + this.segmentProgress) / total * 100) : 0,
      finished: this.finished,
      playing: this.playing,
      position: { ...this.position },
      removedVolume: this.stock.getRemovedVolumeApprox()
    };
  }

  report() { if (this.options.onProgress) this.options.onProgress(this.getProgress()); }

  project(x, y, z) {
    const scale = this.sceneScale || 0.65;
    const ox = this.viewWidth * 0.5;
    const oy = this.viewHeight * 0.72;
    return {
      x: ox + (x - y) * 0.866 * scale,
      y: oy + (x + y) * 0.5 * scale - z * scale,
      depth: x + y - z * 0.7
    };
  }

  polygon(points, fill, stroke = 'rgba(6,12,20,.65)', width = 1) {
    const ctx = this.ctx;
    ctx.beginPath();
    points.forEach((point, index) => {
      const p = this.project(point[0], point[1], point[2]);
      if (index === 0) ctx.moveTo(p.x, p.y); else ctx.lineTo(p.x, p.y);
    });
    ctx.closePath();
    ctx.fillStyle = fill;
    ctx.fill();
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = width; ctx.stroke(); }
  }

  drawBox(x, y, z, w, d, h, color = '#5b7184') {
    const top = [[x, y, z + h], [x + w, y, z + h], [x + w, y + d, z + h], [x, y + d, z + h]];
    const front = [[x, y + d, z], [x + w, y + d, z], [x + w, y + d, z + h], [x, y + d, z + h]];
    const right = [[x + w, y, z], [x + w, y + d, z], [x + w, y + d, z + h], [x + w, y, z + h]];
    this.polygon(front, this.shade(color, 0.72));
    this.polygon(right, this.shade(color, 0.54));
    this.polygon(top, this.shade(color, 1.2));
  }

  shade(hex, factor) {
    const raw = hex.replace('#', '');
    const r = parseInt(raw.slice(0, 2), 16), g = parseInt(raw.slice(2, 4), 16), b = parseInt(raw.slice(4, 6), 16);
    return `rgb(${clamp(Math.round(r * factor), 0, 255)},${clamp(Math.round(g * factor), 0, 255)},${clamp(Math.round(b * factor), 0, 255)})`;
  }

  drawGrid() {
    const ctx = this.ctx;
    const extent = Math.max(this.config.travelX, this.config.travelY) * 0.72;
    ctx.lineWidth = 1;
    ctx.strokeStyle = 'rgba(121,150,171,.11)';
    for (let i = -8; i <= 8; i++) {
      const a = this.project(i * extent / 8, -extent, -this.config.travelZ * 0.55);
      const b = this.project(i * extent / 8, extent, -this.config.travelZ * 0.55);
      const c = this.project(-extent, i * extent / 8, -this.config.travelZ * 0.55);
      const d = this.project(extent, i * extent / 8, -this.config.travelZ * 0.55);
      ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.moveTo(c.x, c.y); ctx.lineTo(d.x, d.y); ctx.stroke();
    }
  }

  drawMachine() {
    const tool = this.activeTool || this.config.tool;
    const tx = this.config.travelX, ty = this.config.travelY, tz = this.config.travelZ;
    const x0 = -tx / 2, y0 = -ty / 2;
    const baseZ = this.stock.baseZ - 35;
    this.drawBox(-tx / 2 - 95, -ty / 2 - 90, baseZ - 72, tx + 190, ty + 180, 72, '#34495b');
    this.drawBox(x0 - 18, y0 - 18, this.stock.baseZ - 25, tx + 36, ty + 36, 25, '#697d8c');
    this.drawBox(-tx / 2 - 34, -ty / 2 - 40, baseZ + 70, 44, ty + 80, tz + 80, '#435c70');
    this.drawBox(tx / 2 - 10, -ty / 2 - 40, baseZ + 70, 44, ty + 80, tz + 80, '#435c70');
    this.drawBox(-tx / 2 - 48, -ty / 2 - 53, tz + 10, tx + 96, ty + 106, 42, '#60798c');
    this.drawBox(-tx / 2 - 45, -ty / 2 - 22, tz - 6, tx + 90, 18, 12, '#9db1bf');
    this.drawBox(-tx / 2 - 45, ty / 2 + 4, tz - 6, tx + 90, 18, 12, '#9db1bf');

    const px = clamp(this.position.x, -tx / 2, tx / 2);
    const py = clamp(this.position.y, -ty / 2, ty / 2);
    const pz = clamp(this.position.z, -tz + 5, tz - 20);
    this.drawBox(px - 42, py - 48, tz - 5, 84, 96, 44, '#748b9d');
    this.drawBox(px - 31, py - 33, pz + 72, 62, 66, 100, '#9fb2bf');
    this.drawBox(px - 24, py - 25, pz + 52, 48, 50, 28, '#516c80');
    this.drawBox(px - 7, py - 7, pz + 10, 14, 14, 48, '#c1ccd3');
    this.drawBox(px - Math.max(2, tool.diameter / 2), py - Math.max(2, tool.diameter / 2), pz, Math.max(4, tool.diameter), Math.max(4, tool.diameter), 14, '#d9e1e6');

    // Spindle nose and tool rotation marks.
    const center = this.project(px, py, pz + 16);
    const ctx = this.ctx;
    ctx.save();
    ctx.strokeStyle = '#f1f7fa'; ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(center.x, center.y, 5, this.spindleAngle, this.spindleAngle + Math.PI * 1.25);
    ctx.stroke();
    ctx.restore();

    if (this.config.fourthAxis) {
      const z = this.stock.baseZ + 18;
      this.drawBox(-this.stock.sizeX / 2 - 38, -18, z, 32, 36, 38, '#8b9ba6');
      this.drawBox(this.stock.sizeX / 2 + 6, -18, z, 32, 36, 38, '#8b9ba6');
      const chuck = this.project(-this.stock.sizeX / 2 - 18, 0, z + 19);
      ctx.save(); ctx.strokeStyle = '#d5e0e6'; ctx.lineWidth = 4; ctx.beginPath(); ctx.arc(chuck.x, chuck.y, 12, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
    }
  }

  drawStock() {
    const stock = this.stock;
    const ctx = this.ctx;
    // Visible stock side walls.
    this.drawBox(-stock.sizeX / 2, -stock.sizeY / 2, stock.baseZ, stock.sizeX, stock.sizeY, 2, '#536b7b');
    for (let j = 0; j < stock.ny; j++) {
      for (let i = 0; i < stock.nx; i++) {
        const height = stock.heights[j * stock.nx + i];
        const x = -stock.sizeX / 2 + i * stock.cellX;
        const y = -stock.sizeY / 2 + j * stock.cellY;
        const depth = Math.max(0, -height);
        const color = depth < 0.05 ? '#b98a58' : `rgb(${Math.round(180 - depth * 1.8)},${Math.round(132 - depth * 1.1)},${Math.round(78 - depth * 0.6)})`;
        this.polygon([[x, y, height], [x + stock.cellX, y, height], [x + stock.cellX, y + stock.cellY, height], [x, y + stock.cellY, height]], color, 'rgba(55,39,28,.35)', 0.45);
      }
    }
    // Draw stock boundary and a small top highlight.
    const corners = [
      this.project(-stock.sizeX / 2, -stock.sizeY / 2, 0),
      this.project(stock.sizeX / 2, -stock.sizeY / 2, 0),
      this.project(stock.sizeX / 2, stock.sizeY / 2, 0),
      this.project(-stock.sizeX / 2, stock.sizeY / 2, 0)
    ];
    ctx.beginPath(); corners.forEach((p, i) => i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)); ctx.closePath();
    ctx.strokeStyle = 'rgba(255,220,174,.85)'; ctx.lineWidth = 1.3; ctx.stroke();
  }

  drawPath() {
    const ctx = this.ctx;
    const segments = this.program?.segments || [];
    ctx.save();
    for (const segment of segments) {
      const a = this.project(segment.from.x, segment.from.y, segment.from.z);
      const b = this.project(segment.to.x, segment.to.y, segment.to.z);
      ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y);
      ctx.strokeStyle = segment.rapid ? 'rgba(91,172,255,.58)' : segment.spindleOn ? 'rgba(255,156,75,.92)' : 'rgba(93,203,180,.72)';
      ctx.lineWidth = segment.rapid ? 1 : 2.2;
      if (segment.rapid) ctx.setLineDash([5, 5]); else ctx.setLineDash([]);
      ctx.stroke();
    }
    ctx.setLineDash([]);
    ctx.restore();
  }

  drawChips() {
    const ctx = this.ctx;
    ctx.save();
    ctx.fillStyle = '#f5d28a';
    for (const chip of this.chips) {
      const p = this.project(chip.x, chip.y, chip.z);
      ctx.globalAlpha = clamp(chip.life / 0.8, 0.12, 0.95);
      ctx.fillRect(p.x, p.y, 2.5, 2.5);
    }
    ctx.restore();
  }

  drawOverlay() {
    const ctx = this.ctx;
    ctx.save();
    ctx.fillStyle = 'rgba(5,12,19,.76)';
    ctx.strokeStyle = 'rgba(116,151,176,.25)';
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.roundRect(14, 14, 205, 76, 10); ctx.fill(); ctx.stroke();
    ctx.fillStyle = '#d8e6ef'; ctx.font = '600 12px system-ui'; ctx.fillText('VIRTUAL CNC • 3 AXIS', 27, 36);
    ctx.fillStyle = '#94aabb'; ctx.font = '11px ui-monospace, monospace';
    ctx.fillText(`X ${this.position.x.toFixed(2)}   Y ${this.position.y.toFixed(2)}`, 27, 56);
    ctx.fillText(`Z ${this.position.z.toFixed(2)}   A ${this.position.a.toFixed(1)}°`, 27, 74);
    ctx.restore();
  }

  render() {
    if (this.webgl?.ready) { this.webgl.render(this); return; }
    if (!this.ctx || !this.viewWidth || !this.viewHeight) return;
    const ctx = this.ctx;
    ctx.clearRect(0, 0, this.viewWidth, this.viewHeight);
    const extent = this.config.travelX + this.config.travelY + this.config.travelZ;
    this.sceneScale = Math.min(this.viewWidth / (extent * 1.65), this.viewHeight / (extent * 1.3)) * 1.75;
    this.sceneScale = clamp(this.sceneScale, 0.28, 1.25);
    const gradient = ctx.createLinearGradient(0, 0, 0, this.viewHeight);
    gradient.addColorStop(0, '#172737'); gradient.addColorStop(1, '#09131d');
    ctx.fillStyle = gradient; ctx.fillRect(0, 0, this.viewWidth, this.viewHeight);
    this.drawGrid();
    this.drawMachine();
    this.drawStock();
    this.drawPath();
    this.drawChips();
    this.drawOverlay();
  }

  dispose() {
    this.pause();
    this.resizeObserver?.disconnect();
    this.webgl?.dispose();
  }
}

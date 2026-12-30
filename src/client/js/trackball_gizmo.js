/**
 * GeoParametric3D Viridian Spherical Arcball Gizmo Subsystem.
 * Renders a 3D viridian-tinted (#1b4d3e / #40826d) spherical trackball orientation widget
 * with high-contrast amber/gold outline (#ffb703), cardinal orthogonal rings, and projected orientation hotspots.
 */

export class TrackballGizmo {
  constructor(canvas, onOrientationSelected) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.onSelect = onOrientationSelected || (() => {});

    this.theme = {
      viridianDark: '#133926',
      viridianBase: '#1b4d3e',
      viridianLight: '#2d6a4f',
      borderAccent: '#ffb703',
      axisX: '#ff3b30',
      axisY: '#34c759',
      axisZ: '#007aff',
      labelColor: '#ffffff'
    };

    this.poles = [
      { name: 'TOP', dir: [0, 1, 0], theta: 0, phi: 0.001 },
      { name: 'BTM', dir: [0, -1, 0], theta: 0, phi: Math.PI - 0.001 },
      { name: 'FRT', dir: [0, 0, 1], theta: 0, phi: Math.PI / 2 },
      { name: 'BAK', dir: [0, 0, -1], theta: Math.PI, phi: Math.PI / 2 },
      { name: 'RGT', dir: [1, 0, 0], theta: Math.PI / 2, phi: Math.PI / 2 },
      { name: 'LFT', dir: [-1, 0, 0], theta: -Math.PI / 2, phi: Math.PI / 2 },
    ];

    this.renderedPoles = [];
    this._initEvents();
  }

  _initEvents() {
    this.canvas.addEventListener('click', (e) => {
      const rect = this.canvas.getBoundingClientRect();
      const x = e.clientX - rect.left - this.canvas.width / 2;
      const y = e.clientY - rect.top - this.canvas.height / 2;

      for (const pole of this.renderedPoles || []) {
        const dist = Math.hypot(x - pole.screenX, y - pole.screenY);
        if (dist <= pole.radius + 3) {
          this.onSelect(pole);
          return;
        }
      }
    });
  }

  render(cameraViewMatrix) {
    const ctx = this.ctx;
    const w = this.canvas.width;
    const h = this.canvas.height;
    const cx = w / 2;
    const cy = h / 2;
    const r = (w / 2) * 0.72;

    ctx.clearRect(0, 0, w, h);

    // 1. Outer Contrasting Outline Glow (Amber/Gold #ffb703)
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, r + 2.5, 0, Math.PI * 2);
    ctx.strokeStyle = this.theme.borderAccent;
    ctx.lineWidth = 2.5;
    ctx.shadowColor = this.theme.borderAccent;
    ctx.shadowBlur = 6;
    ctx.stroke();
    ctx.restore();

    // 2. Viridian Radial Shaded Spherical Body
    const grad = ctx.createRadialGradient(cx - r * 0.3, cy - r * 0.3, r * 0.1, cx, cy, r);
    grad.addColorStop(0.0, this.theme.viridianLight);
    grad.addColorStop(0.7, this.theme.viridianBase);
    grad.addColorStop(1.0, this.theme.viridianDark);

    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fillStyle = grad;
    ctx.fill();

    // 3. Projected Coordinate Great Circles (X=Red, Y=Green, Z=Blue)
    this._renderEquatorialRing(ctx, cameraViewMatrix, cx, cy, r, [1, 0, 0], this.theme.axisX);
    this._renderEquatorialRing(ctx, cameraViewMatrix, cx, cy, r, [0, 1, 0], this.theme.axisY);
    this._renderEquatorialRing(ctx, cameraViewMatrix, cx, cy, r, [0, 0, 1], this.theme.axisZ);

    // Small positive-axis labels make the gizmo's RGB convention explicit.
    // They are projected with the same camera basis as the orientation rings.
    const axisLabels = [
      { label: 'X', dir: [1, 0, 0], color: this.theme.axisX },
      { label: 'Y', dir: [0, 1, 0], color: this.theme.axisY },
      { label: 'Z', dir: [0, 0, 1], color: this.theme.axisZ },
    ];
    axisLabels.forEach(({ label, dir, color }) => {
      const tx = dir[0] * cameraViewMatrix[0] + dir[1] * cameraViewMatrix[4] + dir[2] * cameraViewMatrix[8];
      const ty = dir[0] * cameraViewMatrix[1] + dir[1] * cameraViewMatrix[5] + dir[2] * cameraViewMatrix[9];
      const tz = dir[0] * cameraViewMatrix[2] + dir[1] * cameraViewMatrix[6] + dir[2] * cameraViewMatrix[10];
      if (tz < -0.18) return;
      const px = cx + tx * r * 0.78;
      const py = cy - ty * r * 0.78;
      ctx.save();
      ctx.beginPath();
      ctx.arc(px, py, 2.1, 0, Math.PI * 2);
      ctx.fillStyle = color;
      ctx.fill();
      ctx.font = 'bold 9px sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.lineJoin = 'round';
      ctx.lineWidth = 2.5;
      ctx.strokeStyle = 'rgba(15, 23, 42, 0.95)';
      ctx.strokeText(label, px + tx * 7, py - ty * 7);
      ctx.fillStyle = color;
      ctx.fillText(label, px + tx * 7, py - ty * 7);
      ctx.restore();
    });

    // 4. Projected Cardinal Orientation Hotspots
    this.renderedPoles = [];
    this.poles.forEach((pole) => {
      const vx = pole.dir[0], vy = pole.dir[1], vz = pole.dir[2];
      const tx = vx * cameraViewMatrix[0] + vy * cameraViewMatrix[4] + vz * cameraViewMatrix[8];
      const ty = vx * cameraViewMatrix[1] + vy * cameraViewMatrix[5] + vz * cameraViewMatrix[9];
      const tz = vx * cameraViewMatrix[2] + vy * cameraViewMatrix[6] + vz * cameraViewMatrix[10];

      if (tz > -0.2) {
        const px = tx * r;
        const py = -ty * r;
        const dotRadius = tz > 0.5 ? 10 : 8;

        ctx.beginPath();
        ctx.arc(cx + px, cy + py, dotRadius, 0, Math.PI * 2);
        ctx.fillStyle = tz > 0.6 ? this.theme.borderAccent : 'rgba(255, 255, 255, 0.85)';
        ctx.fill();
        ctx.strokeStyle = '#000000';
        ctx.lineWidth = 1.2;
        ctx.stroke();

        ctx.fillStyle = '#000000';
        ctx.font = 'bold 8px sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(pole.name, cx + px, cy + py);

        this.renderedPoles.push({ ...pole, screenX: px, screenY: py, radius: dotRadius });
      }
    });
  }

  _renderEquatorialRing(ctx, mat, cx, cy, r, normalVec, strokeStyle) {
    ctx.beginPath();
    let first = true;
    for (let i = 0; i <= 48; i++) {
      const angle = (i * Math.PI * 2) / 48;
      let vx = 0, vy = 0, vz = 0;
      if (normalVec[0]) { vy = Math.cos(angle); vz = Math.sin(angle); }
      else if (normalVec[1]) { vx = Math.cos(angle); vz = Math.sin(angle); }
      else { vx = Math.cos(angle); vy = Math.sin(angle); }

      const tx = vx * mat[0] + vy * mat[4] + vz * mat[8];
      const ty = vx * mat[1] + vy * mat[5] + vz * mat[9];
      const tz = vx * mat[2] + vy * mat[6] + vz * mat[10];

      if (tz >= -0.1) {
        const px = cx + tx * r;
        const py = cy - ty * r;
        if (first) { ctx.moveTo(px, py); first = false; }
        else { ctx.lineTo(px, py); }
      } else {
        first = true;
      }
    }
    ctx.strokeStyle = strokeStyle;
    ctx.lineWidth = 1.3;
    ctx.stroke();
  }
}

import { Matrix4 } from './matrix.js';

export class SnapOverlay2D {
  constructor(canvas2D, inputController) {
    this.canvas = canvas2D;
    this.ctx = canvas2D.getContext('2d');
    this.controller = inputController;
    
    this.hoverHit = null;
    this.selectedHits = [];

    this.resize();
    window.addEventListener('resize', () => this.resize());
    
    // Bind event hooks from InputController
    const origHover = this.controller.onHoverChange;
    this.controller.onHoverChange = (hit) => {
      if (origHover) origHover(hit);
      this.hoverHit = hit;
      this.render();
    };

    const origSelect = this.controller.onSelectionChange;
    this.controller.onSelectionChange = (hits, currentHit, payload) => {
      if (origSelect) origSelect(hits, currentHit, payload);
      this.selectedHits = hits;
      this.render();
    };
  }

  resize() {
    const dpr = window.devicePixelRatio || 1;
    const rect = this.canvas.parentElement.getBoundingClientRect();
    this.canvas.width = rect.width * dpr;
    this.canvas.height = rect.height * dpr;
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.render();
  }

  worldToScreen(point3D) {
    const view = this.controller.viewMatrix;
    const proj = this.controller.projMatrix;
    if (!view || !proj) return null;

    const pv = new Float32Array(16);
    Matrix4.multiply(pv, proj, view);

    const v4 = [point3D[0], point3D[1], point3D[2], 1.0];
    const clip = [0, 0, 0, 0];
    Matrix4.transformVec4(clip, v4, pv);

    if (clip[3] <= 0) return null; // Behind camera near plane

    const ndcX = clip[0] / clip[3];
    const ndcY = clip[1] / clip[3];

    const rect = this.canvas.getBoundingClientRect();
    const x = ((ndcX + 1.0) / 2.0) * rect.width;
    const y = ((1.0 - ndcY) / 2.0) * rect.height;

    return { x, y };
  }

  getTriangleVertices(subIndex, hit = null) {
    const pos = hit && hit.positions ? hit.positions : this.controller.geometryPositions;
    const indices = hit && hit.indices ? hit.indices : this.controller.geometryIndices;
    if (!pos || subIndex < 0) return null;

    const stride = 8;
    const i0 = (indices ? indices[subIndex * 3] : subIndex * 3) * stride;
    const i1 = (indices ? indices[subIndex * 3 + 1] : subIndex * 3 + 1) * stride;
    const i2 = (indices ? indices[subIndex * 3 + 2] : subIndex * 3 + 2) * stride;

    return [
      [pos[i0], pos[i0 + 1], pos[i0 + 2]],
      [pos[i1], pos[i1 + 1], pos[i1 + 2]],
      [pos[i2], pos[i2 + 1], pos[i2 + 2]]
    ];
  }

  render() {
    const rect = this.canvas.getBoundingClientRect();
    this.ctx.clearRect(0, 0, rect.width, rect.height);

    // 1. Render persistent selections
    if (Array.isArray(this.selectedHits)) {
      this.selectedHits.forEach(hit => {
        this.drawPrimitiveOverlay(hit, '#00e5ff', true);
      });
    }

    // 2. Render active hover marker
    if (this.hoverHit) {
      this.drawPrimitiveOverlay(this.hoverHit, '#ffea00', false);
    }
  }

  drawPrimitiveOverlay(hit, color, isSelected) {
    if (!hit) return;

    switch (hit.type) {
      case 'vertex': {
        const screenPt = this.worldToScreen(hit.point);
        if (screenPt) this.drawBullseye(screenPt.x, screenPt.y, color, isSelected);
        break;
      }

      case 'line':
      case 'edge': {
        if (!hit.edgeVertices || hit.edgeVertices.length < 2) break;
        const p0 = this.worldToScreen(hit.edgeVertices[0]);
        const p1 = this.worldToScreen(hit.edgeVertices[1]);
        if (p0 && p1) this.drawLineHighlight(p0, p1, color, isSelected);
        break;
      }

      case 'face': {
        const tris = hit.faceTriangles || [hit.subIndex];
        tris.forEach((tIdx) => {
          const triVerts = this.getTriangleVertices(tIdx, hit);
          if (triVerts) {
            const pts = triVerts.map((v) => this.worldToScreen(v));
            if (pts.every((p) => p !== null)) {
              this.drawFaceHighlight(pts, color, isSelected);
            }
          }
        });
        if (hit.boundaryEdges && hit.boundaryEdges.length > 0) {
          hit.boundaryEdges.forEach(([p0, p1]) => {
            const s0 = this.worldToScreen(p0);
            const s1 = this.worldToScreen(p1);
            if (s0 && s1) this.drawLineHighlight(s0, s1, color, isSelected);
          });
        }
        break;
      }

      case 'part':
        // Full object highlights remain handled by WebGL shaders
        break;
    }
  }

  // --- PRIMITIVE DRAWING UTILITIES ---

  // Vertex: Bullseye Target (Circle with center dot)
  drawBullseye(x, y, color, isSelected) {
    const ctx = this.ctx;
    ctx.save();

    // Outer Circle
    ctx.beginPath();
    ctx.arc(x, y, isSelected ? 9 : 7, 0, Math.PI * 2);
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.0;
    ctx.shadowColor = color;
    ctx.shadowBlur = 8;
    ctx.stroke();

    // Inner Dot
    ctx.beginPath();
    ctx.arc(x, y, 2.5, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();

    // Crosshair Lines on Selection
    if (isSelected) {
      ctx.beginPath();
      ctx.moveTo(x - 14, y); ctx.lineTo(x - 10, y);
      ctx.moveTo(x + 10, y); ctx.lineTo(x + 14, y);
      ctx.moveTo(x, y - 14); ctx.lineTo(x, y - 10);
      ctx.moveTo(x, y + 10); ctx.lineTo(x, y + 14);
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.5;
      ctx.stroke();
    }

    ctx.restore();
  }

  // Line / Edge Highlight
  drawLineHighlight(p0, p1, color, isSelected) {
    const ctx = this.ctx;
    ctx.save();

    ctx.beginPath();
    ctx.moveTo(p0.x, p0.y);
    ctx.lineTo(p1.x, p1.y);

    ctx.strokeStyle = color;
    ctx.lineWidth = isSelected ? 3.5 : 2.5;
    ctx.shadowColor = color;
    ctx.shadowBlur = isSelected ? 10 : 5;
    ctx.lineCap = 'round';
    ctx.stroke();

    [p0, p1].forEach(p => {
      ctx.beginPath();
      ctx.arc(p.x, p.y, isSelected ? 3.5 : 2.5, 0, Math.PI * 2);
      ctx.fillStyle = color;
      ctx.fill();
    });

    ctx.restore();
  }

  // Face Polygon Overlay
  drawFaceHighlight(points, color, isSelected) {
    const ctx = this.ctx;
    ctx.save();

    ctx.beginPath();
    ctx.moveTo(points[0].x, points[0].y);
    ctx.lineTo(points[1].x, points[1].y);
    ctx.lineTo(points[2].x, points[2].y);
    ctx.closePath();

    ctx.fillStyle = isSelected ? 'rgba(0, 229, 255, 0.25)' : 'rgba(255, 234, 0, 0.18)';
    ctx.fill();

    ctx.strokeStyle = color;
    ctx.lineWidth = isSelected ? 2.0 : 1.5;
    ctx.shadowColor = color;
    ctx.shadowBlur = isSelected ? 8 : 4;
    ctx.stroke();

    ctx.restore();
  }
}

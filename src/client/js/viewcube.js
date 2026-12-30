/**
 * GeoParametric3D Interactive ViewCube Widget & Orientation Trihedron.
 * Renders a 3D isometric reference cube and projects face clicks to canonical standard views.
 */

export class ViewCubeWidget {
  constructor(canvas, onOrientationSelected) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.onSelect = onOrientationSelected || (() => {});
    
    this.faces = [
      { name: 'TOP', normal: [0, 1, 0], theta: 0, phi: 0.001 },
      { name: 'FRONT', normal: [0, 0, 1], theta: 0, phi: Math.PI / 2 },
      { name: 'RIGHT', normal: [1, 0, 0], theta: Math.PI / 2, phi: Math.PI / 2 },
      { name: 'BACK', normal: [0, 0, -1], theta: Math.PI, phi: Math.PI / 2 },
      { name: 'LEFT', normal: [-1, 0, 0], theta: -Math.PI / 2, phi: Math.PI / 2 },
      { name: 'BOTTOM', normal: [0, -1, 0], theta: 0, phi: Math.PI - 0.001 },
    ];

    this.facePolygons = [];
    this._initEvents();
  }

  _initEvents() {
    this.canvas.addEventListener('click', (e) => {
      const rect = this.canvas.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;

      // Hit test front-most visible faces
      for (let i = this.facePolygons.length - 1; i >= 0; i--) {
        const item = this.facePolygons[i];
        if (this._pointInPoly([x, y], item.points)) {
          this.onSelect(item.face);
          break;
        }
      }
    });
  }

  _pointInPoly(pt, poly) {
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const xi = poly[i][0], yi = poly[i][1];
      const xj = poly[j][0], yj = poly[j][1];
      const intersect = ((yi > pt[1]) !== (yj > pt[1])) &&
        (pt[0] < (xj - xi) * (pt[1] - yi) / (yj - yi) + xi);
      if (intersect) inside = !inside;
    }
    return inside;
  }

  render(cameraViewMatrix) {
    const ctx = this.ctx;
    const w = this.canvas.width;
    const h = this.canvas.height;
    ctx.clearRect(0, 0, w, h);

    const cx = w / 2;
    const cy = h / 2;
    const s = 34;

    // Unit Cube 8 Vertices
    const baseVerts = [
      [-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1], // Back: 0,1,2,3
      [-1, -1,  1], [1, -1,  1], [1, 1,  1], [-1, 1,  1]  // Front: 4,5,6,7
    ];

    // Face definitions with 4 corner vertex indices
    const faceIndices = {
      'FRONT':  [4, 5, 6, 7],
      'BACK':   [1, 0, 3, 2],
      'TOP':    [7, 6, 2, 3],
      'BOTTOM': [0, 1, 5, 4],
      'RIGHT':  [5, 1, 2, 6],
      'LEFT':   [0, 4, 7, 3]
    };

    // Transform vertices by Camera Rotation Sub-matrix
    const transformed = baseVerts.map(v => {
      const x = v[0] * cameraViewMatrix[0] + v[1] * cameraViewMatrix[4] + v[2] * cameraViewMatrix[8];
      const y = v[0] * cameraViewMatrix[1] + v[1] * cameraViewMatrix[5] + v[2] * cameraViewMatrix[9];
      const z = v[0] * cameraViewMatrix[2] + v[1] * cameraViewMatrix[6] + v[2] * cameraViewMatrix[10];
      return [cx + x * s, cy - y * s, z];
    });

    // Calculate face depths and sort back-to-front
    const sorted = this.faces.map(face => {
      const zDepth = face.normal[0] * cameraViewMatrix[2] +
                     face.normal[1] * cameraViewMatrix[6] +
                     face.normal[2] * cameraViewMatrix[10];
      return { face, zDepth };
    }).sort((a, b) => a.zDepth - b.zDepth);

    this.facePolygons = [];

    sorted.forEach(({ face, zDepth }) => {
      if (zDepth > -0.05) {
        const idxs = faceIndices[face.name];
        const pts = idxs.map(i => [transformed[i][0], transformed[i][1]]);
        this.facePolygons.push({ face, points: pts });

        ctx.beginPath();
        ctx.moveTo(pts[0][0], pts[0][1]);
        for (let i = 1; i < pts.length; i++) {
          ctx.lineTo(pts[i][0], pts[i][1]);
        }
        ctx.closePath();

        ctx.fillStyle = zDepth > 0.6 ? 'rgba(59, 130, 246, 0.85)' : 'rgba(30, 41, 59, 0.85)';
        ctx.fill();
        ctx.strokeStyle = '#60a5fa';
        ctx.lineWidth = 1.5;
        ctx.stroke();

        // Draw label
        const avgX = (pts[0][0] + pts[1][0] + pts[2][0] + pts[3][0]) / 4;
        const avgY = (pts[0][1] + pts[1][1] + pts[2][1] + pts[3][1]) / 4;
        ctx.fillStyle = '#ffffff';
        ctx.font = 'bold 9px sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(face.name, avgX, avgY);
      }
    });
  }
}

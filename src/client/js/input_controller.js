// Standalone Matrix4 utilities for WebGPU/Vanilla JS Raycasting
const Matrix4 = {
  multiply(out, a, b) {
    const a00 = a[0], a01 = a[1], a02 = a[2], a03 = a[3];
    const a10 = a[4], a11 = a[5], a12 = a[6], a13 = a[7];
    const a20 = a[8], a21 = a[9], a22 = a[10], a23 = a[11];
    const a30 = a[12], a31 = a[13], a32 = a[14], a33 = a[15];

    let b0 = b[0], b1 = b[1], b2 = b[2], b3 = b[3];
    out[0] = b0 * a00 + b1 * a10 + b2 * a20 + b3 * a30;
    out[1] = b0 * a01 + b1 * a11 + b2 * a21 + b3 * a31;
    out[2] = b0 * a02 + b1 * a12 + b2 * a22 + b3 * a32;
    out[3] = b0 * a03 + b1 * a13 + b2 * a23 + b3 * a33;

    b0 = b[4]; b1 = b[5]; b2 = b[6]; b3 = b[7];
    out[4] = b0 * a00 + b1 * a10 + b2 * a20 + b3 * a30;
    out[5] = b0 * a01 + b1 * a11 + b2 * a21 + b3 * a31;
    out[6] = b0 * a02 + b1 * a12 + b2 * a22 + b3 * a32;
    out[7] = b0 * a03 + b1 * a13 + b2 * a23 + b3 * a33;

    b0 = b[8]; b1 = b[9]; b2 = b[10]; b3 = b[11];
    out[8] = b0 * a00 + b1 * a10 + b2 * a20 + b3 * a30;
    out[9] = b0 * a01 + b1 * a11 + b2 * a21 + b3 * a31;
    out[10] = b0 * a02 + b1 * a12 + b2 * a22 + b3 * a32;
    out[11] = b0 * a03 + b1 * a13 + b2 * a23 + b3 * a33;

    b0 = b[12]; b1 = b[13]; b2 = b[14]; b3 = b[15];
    out[12] = b0 * a00 + b1 * a10 + b2 * a20 + b3 * a30;
    out[13] = b0 * a01 + b1 * a11 + b2 * a21 + b3 * a31;
    out[14] = b0 * a02 + b1 * a12 + b2 * a22 + b3 * a32;
    out[15] = b0 * a03 + b1 * a13 + b2 * a23 + b3 * a33;
    return out;
  },

  invert(out, a) {
    const a00 = a[0], a01 = a[1], a02 = a[2], a03 = a[3];
    const a10 = a[4], a11 = a[5], a12 = a[6], a13 = a[7];
    const a20 = a[8], a21 = a[9], a22 = a[10], a23 = a[11];
    const a30 = a[12], a31 = a[13], a32 = a[14], a33 = a[15];

    const b00 = a00 * a11 - a01 * a10;
    const b01 = a00 * a12 - a02 * a10;
    const b02 = a00 * a13 - a03 * a10;
    const b03 = a01 * a12 - a02 * a11;
    const b04 = a01 * a13 - a03 * a11;
    const b05 = a02 * a13 - a03 * a12;
    const b06 = a20 * a31 - a21 * a30;
    const b07 = a20 * a32 - a22 * a30;
    const b08 = a20 * a33 - a23 * a30;
    const b09 = a21 * a32 - a22 * a31;
    const b10 = a21 * a33 - a23 * a31;
    const b11 = a22 * a33 - a23 * a32;

    let det = b00 * b11 - b01 * b10 + b02 * b09 + b03 * b08 - b04 * b07 + b05 * b06;
    if (!det) return false;
    det = 1.0 / det;

    out[0] = (a11 * b11 - a12 * b10 + a13 * b09) * det;
    out[1] = (a02 * b10 - a01 * b11 - a03 * b09) * det;
    out[2] = (a31 * b05 - a32 * b04 + a33 * b03) * det;
    out[3] = (a22 * b04 - a21 * b05 - a23 * b03) * det;
    out[4] = (a12 * b08 - a10 * b11 - a13 * b07) * det;
    out[5] = (a00 * b11 - a02 * b08 + a03 * b07) * det;
    out[6] = (a32 * b01 - a30 * b05 - a33 * b02) * det;
    out[7] = (a20 * b05 - a22 * b01 + a23 * b02) * det;
    out[8] = (a10 * b10 - a11 * b08 + a13 * b06) * det;
    out[9] = (a01 * b08 - a00 * b10 - a03 * b06) * det;
    out[10] = (a30 * b04 - a31 * b02 + a33 * b00) * det;
    out[11] = (a21 * b02 - a20 * b04 - a23 * b00) * det;
    out[12] = (a11 * b07 - a10 * b09 - a12 * b06) * det;
    out[13] = (a00 * b09 - a01 * b07 + a02 * b06) * det;
    out[14] = (a31 * b01 - a30 * b03 - a32 * b00) * det;
    out[15] = (a20 * b03 - a21 * b01 + a22 * b00) * det;
    return true;
  },

  transformVec4(out, v, m) {
    const x = v[0], y = v[1], z = v[2], w = v[3];
    out[0] = m[0] * x + m[4] * y + m[8] * z + m[12] * w;
    out[1] = m[1] * x + m[5] * y + m[9] * z + m[13] * w;
    out[2] = m[2] * x + m[6] * y + m[10] * z + m[14] * w;
    out[3] = m[3] * x + m[7] * y + m[11] * z + m[15] * w;
    return out;
  }
};

export class InputController {
  constructor(canvas, camera, options = {}) {
    this.canvas = canvas;
    this.camera = camera;
    
    this.onSelectionChange = options.onSelectionChange || null;
    this.onFilterChange = options.onFilterChange || null;
    this.onHoverChange = options.onHoverChange || null;
    this.onViewChange = options.onViewChange || null;

    this.spherical = { radius: 500, theta: Math.PI / 4, phi: Math.PI / 3 };
    this.target = [0, 0, 0];
    
    this.isDragging = false;
    this.isPanning = false;
    this.lastMouseX = 0;
    this.lastMouseY = 0;

    this.geometryPositions = null;
    this.geometryIndices = null;
    this.renderPartsMap = new Map();
    this.faceGroups = [];
    this.triToFaceMap = new Map();
    this.faceGroupCache = new Map();
    this.currentFilter = 'part';
    this.csnapEnabled = true;
    this.smartSnapRadiusPx = 14;
    this.lastSmartSnap = null;
    this._smartSnapCache = new WeakMap();
    this.selectedEntities = [];
    
    this.viewMatrix = new Float32Array(16);
    this.projMatrix = new Float32Array(16);

    this.initEvents();
    this.updateCamera();
  }

  setRenderParts(renderPartsMap) {
    this.renderPartsMap = renderPartsMap;
    // Discard cached topology for removed parts to prevent stale picks and memory growth.
    for (const partId of this.faceGroupCache.keys()) {
      if (!renderPartsMap.has(partId)) this.faceGroupCache.delete(partId);
    }
  }

  clearSelection() {
    this.selectedEntities = [];
    if (this.onSelectionChange) {
      this.onSelectionChange([], null, { part_id: null, sub_entity: null, multi_select: false });
    }
  }

  setGeometryData(positions, indices, faceGroups = null, partId = 'part_001') {
    this.geometryPositions = positions;
    this.geometryIndices = indices;
    this.faceGroups = faceGroups || this.buildCoplanarFaceGroups(positions, indices);
    this.triToFaceMap.clear();
    if (this.faceGroups) {
      this.faceGroups.forEach((fg) => {
        if (Array.isArray(fg.triangle_indices)) {
          fg.triangle_indices.forEach((tIdx) => this.triToFaceMap.set(tIdx, fg));
        }
      });
    }
  }

  buildCoplanarFaceGroups(pos, indices) {
    if (!pos || pos.length === 0) return [];
    const stride = 8;
    const triCount = indices ? Math.floor(indices.length / 3) : Math.floor(pos.length / (stride * 3));
    const bins = new Map();
    const triData = (t) => {
      const vIds = [
        indices ? indices[t * 3] : t * 3,
        indices ? indices[t * 3 + 1] : t * 3 + 1,
        indices ? indices[t * 3 + 2] : t * 3 + 2
      ];
      const v = vIds.map((id) => [pos[id * stride], pos[id * stride + 1], pos[id * stride + 2]]);
      const e1 = [v[1][0] - v[0][0], v[1][1] - v[0][1], v[1][2] - v[0][2]];
      const e2 = [v[2][0] - v[0][0], v[2][1] - v[0][1], v[2][2] - v[0][2]];
      let n = [
        e1[1] * e2[2] - e1[2] * e2[1],
        e1[2] * e2[0] - e1[0] * e2[2],
        e1[0] * e2[1] - e1[1] * e2[0]
      ];
      const length = Math.hypot(...n) || 1;
      n = n.map((value) => value / length);
      const d = n[0] * v[0][0] + n[1] * v[0][1] + n[2] * v[0][2];
      return { vIds, v, normal: n, dist: d };
    };

    // Plane bins avoid the previous all-pairs triangle comparison, which became
    // quadratic on larger imported meshes.
    for (let t = 0; t < triCount; t++) {
      const tri = triData(t);
      const key = `${Math.round(tri.normal[0] * 100)}:${Math.round(tri.normal[1] * 100)}:${Math.round(tri.normal[2] * 100)}:${Math.round(tri.dist * 10)}`;
      if (!bins.has(key)) bins.set(key, { normal: tri.normal, dist: tri.dist, triangle_indices: [], edgeCount: new Map(), edgeVerts: new Map() });
      const group = bins.get(key);
      group.triangle_indices.push(t);
      for (let e = 0; e < 3; e++) {
        const a = tri.vIds[e], b = tri.vIds[(e + 1) % 3];
        const edgeKey = a < b ? `${a}_${b}` : `${b}_${a}`;
        group.edgeCount.set(edgeKey, (group.edgeCount.get(edgeKey) || 0) + 1);
        if (!group.edgeVerts.has(edgeKey)) group.edgeVerts.set(edgeKey, [tri.v[e], tri.v[(e + 1) % 3]]);
      }
    }

    const groups = [];
    for (const entry of bins.values()) {
      const boundaryEdges = [];
      for (const [edgeKey, count] of entry.edgeCount.entries()) {
        if (count === 1) boundaryEdges.push(entry.edgeVerts.get(edgeKey));
      }
      groups.push({
        face_id: groups.length,
        is_planar: true,
        normal: entry.normal,
        triangle_indices: entry.triangle_indices,
        boundary_edges: boundaryEdges
      });
    }
    return groups;
  }

  _getFaceTopology(partId, positions, indices) {
    const cached = this.faceGroupCache.get(partId);
    if (cached && cached.positions === positions && cached.indices === indices) return cached;
    const groups = this.buildCoplanarFaceGroups(positions, indices);
    const triToFace = new Map();
    groups.forEach((group) => group.triangle_indices.forEach((triIndex) => triToFace.set(triIndex, group)));
    const value = { positions, indices, groups, triToFace };
    this.faceGroupCache.set(partId, value);
    return value;
  }

  setFilter(filterMode) {
    this.currentFilter = String(filterMode || 'part').toLowerCase();
    if (this.onFilterChange) this.onFilterChange(this.currentFilter);
  }

  setSelectedEntities(entities) {
    this.selectedEntities = Array.isArray(entities) ? entities.filter(Boolean) : [];
    if (!this.onSelectionChange) return;
    const hit = this.selectedEntities.length
      ? this.selectedEntities[this.selectedEntities.length - 1]
      : null;
    const statePayload = hit ? {
      part_id: hit.entityId || null,
      sub_entity: {
        type: String(hit.type || 'part').toUpperCase(),
        index: Number.isInteger(hit.subIndex) && hit.subIndex >= 0 ? hit.subIndex : 0,
        coordinates: Array.isArray(hit.point) ? hit.point : [0, 0, 0],
      },
      multi_select: this.selectedEntities.length > 1,
    } : { part_id: null, sub_entity: null, multi_select: false };
    this.onSelectionChange(this.selectedEntities, hit, statePayload);
  }

  _projectPointForMarquee(point, width, height, pv = null) {
    if (!Array.isArray(point) || point.length < 3) return null;
    const clip = [Number(point[0]), Number(point[1]), Number(point[2]), 1];
    const activePV = pv || new Float32Array(16);
    if (!pv) Matrix4.multiply(activePV, this.projMatrix, this.viewMatrix);
    Matrix4.transformVec4(clip, clip, activePV);
    const w = clip[3];
    if (!Number.isFinite(w) || w <= 1e-7) return null;
    if (clip[2] < -w || clip[2] > w) return null;
    const ndcX = clip[0] / w;
    const ndcY = clip[1] / w;
    return [((ndcX * 0.5) + 0.5) * width, (0.5 - (ndcY * 0.5)) * height];
  }

  getMarqueeSelection(rect, isCrossing, width, height) {
    const mode = String(this.currentFilter || 'part').toLowerCase();
    if (!['face', 'edge', 'vertex'].includes(mode)) return [];
    const minX = Math.min(Number(rect.minX), Number(rect.maxX));
    const maxX = Math.max(Number(rect.minX), Number(rect.maxX));
    const minY = Math.min(Number(rect.minY), Number(rect.maxY));
    const maxY = Math.max(Number(rect.minY), Number(rect.maxY));
    const pv = new Float32Array(16);
    Matrix4.multiply(pv, this.projMatrix, this.viewMatrix);
    const pointInside = (p) => !!p && p[0] >= minX && p[0] <= maxX && p[1] >= minY && p[1] <= maxY;
    const orient = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
    const segmentsIntersect = (a, b, c, d) => {
      if (!a || !b || !c || !d) return false;
      const epsilon = 1e-7;
      const onSegment = (p, q, r) =>
        q[0] >= Math.min(p[0], r[0]) - epsilon
        && q[0] <= Math.max(p[0], r[0]) + epsilon
        && q[1] >= Math.min(p[1], r[1]) - epsilon
        && q[1] <= Math.max(p[1], r[1]) + epsilon;
      const o1 = orient(a, b, c), o2 = orient(a, b, d);
      const o3 = orient(c, d, a), o4 = orient(c, d, b);
      if (((o1 > epsilon && o2 < -epsilon) || (o1 < -epsilon && o2 > epsilon))
          && ((o3 > epsilon && o4 < -epsilon) || (o3 < -epsilon && o4 > epsilon))) return true;
      if (Math.abs(o1) <= epsilon && onSegment(a, c, b)) return true;
      if (Math.abs(o2) <= epsilon && onSegment(a, d, b)) return true;
      if (Math.abs(o3) <= epsilon && onSegment(c, a, d)) return true;
      if (Math.abs(o4) <= epsilon && onSegment(c, b, d)) return true;
      return false;
    };
    const segmentTouchesRect = (a, b) => {
      if (!a || !b) return false;
      if (pointInside(a) || pointInside(b)) return true;
      const r0 = [minX, minY], r1 = [maxX, minY], r2 = [maxX, maxY], r3 = [minX, maxY];
      return segmentsIntersect(a, b, r0, r1)
        || segmentsIntersect(a, b, r1, r2)
        || segmentsIntersect(a, b, r2, r3)
        || segmentsIntersect(a, b, r3, r0);
    };
    const pointInTriangle = (p, a, b, c) => {
      const d1 = orient(p, a, b), d2 = orient(p, b, c), d3 = orient(p, c, a);
      const hasNeg = d1 < -1e-7 || d2 < -1e-7 || d3 < -1e-7;
      const hasPos = d1 > 1e-7 || d2 > 1e-7 || d3 > 1e-7;
      return !(hasNeg && hasPos);
    };
    const triangleTouchesRect = (tri) => {
      if (!tri || tri.length !== 3 || tri.some((p) => !p)) return false;
      if (tri.some(pointInside)) return true;
      if (segmentTouchesRect(tri[0], tri[1])
          || segmentTouchesRect(tri[1], tri[2])
          || segmentTouchesRect(tri[2], tri[0])) return true;
      const corners = [[minX, minY], [maxX, minY], [maxX, maxY], [minX, maxY]];
      return corners.some((corner) => pointInTriangle(corner, tri[0], tri[1], tri[2]));
    };

    const selected = [];
    const stride = 8;
    for (const [partId, part] of this.renderPartsMap.entries()) {
      if (!part || part.visible === false || !part.positions || part.positions.length < stride) continue;
      const positions = part.positions;
      const indices = part.indices;
      const vertexCount = Math.floor(positions.length / stride);
      const pointAt = (index) => [positions[index * stride], positions[index * stride + 1], positions[index * stride + 2]];

      if (mode === 'vertex') {
        for (let i = 0; i < vertexCount; i++) {
          const point = pointAt(i);
          const screen = this._projectPointForMarquee(point, width, height, pv);
          if (!pointInside(screen)) continue;
          selected.push({
            type: 'vertex', primitiveType: 'vertex', entityId: partId,
            subEntityId: `vtx_${i}`, subIndex: i, point,
            distance: 0, positions, indices,
          });
        }
        continue;
      }

      const topology = this._getFaceTopology(partId, positions, indices);
      if (mode === 'edge') {
        // Match _raycastBuffer's boundary-edge construction and ordering so
        // an edge selected by a box has the same subIndex as a click-picked edge.
        const candidates = [];
        const unique = new Set();
        (topology.groups || []).forEach((group) => {
          (group.boundary_edges || []).forEach(([p0, p1]) => {
            const a = p0.map((v) => Math.round(v * 1000)).join(',');
            const b = p1.map((v) => Math.round(v * 1000)).join(',');
            const key = a < b ? `${a}|${b}` : `${b}|${a}`;
            if (!unique.has(key)) { unique.add(key); candidates.push([p0, p1]); }
          });
        });
        // Match click picking's fallback for meshes that do not expose
        // coplanar face boundary groups: use unique triangle edges.
        if (!candidates.length) {
          const triCount = indices ? Math.floor(indices.length / 3) : Math.floor(vertexCount / 3);
          for (let triIndex = 0; triIndex < triCount; triIndex++) {
            const ids = [0, 1, 2].map((corner) => indices
              ? indices[triIndex * 3 + corner] : triIndex * 3 + corner);
            for (let edge = 0; edge < 3; edge++) {
              const p0 = pointAt(ids[edge]);
              const p1 = pointAt(ids[(edge + 1) % 3]);
              const a = p0.map((v) => Math.round(v * 1000)).join(',');
              const b = p1.map((v) => Math.round(v * 1000)).join(',');
              const key = a < b ? `${a}|${b}` : `${b}|${a}`;
              if (!unique.has(key)) { unique.add(key); candidates.push([p0, p1]); }
            }
          }
        }
        candidates.forEach(([p0, p1], edgeIndex) => {
          const s0 = this._projectPointForMarquee(p0, width, height, pv);
          const s1 = this._projectPointForMarquee(p1, width, height, pv);
          const selectedByBox = isCrossing
            ? segmentTouchesRect(s0, s1)
            : pointInside(s0) && pointInside(s1);
          if (!selectedByBox) return;
          selected.push({
            type: 'edge', primitiveType: 'edge', entityId: partId,
            subEntityId: `edge_${edgeIndex}`, subIndex: edgeIndex,
            point: p0.map((value, axis) => (value + p1[axis]) * 0.5),
            edgeVertices: [p0, p1], distance: 0, positions, indices,
          });
        });
        continue;
      }

      // Face mode uses the same coplanar triangle groups as click picking.
      // Window mode requires every unique face vertex to be enclosed; crossing
      // mode tests the actual projected triangles against the marquee rectangle.
      const triCount = indices ? Math.floor(indices.length / 3) : Math.floor(vertexCount / 3);
      for (const face of topology.groups || []) {
        const vertexIds = new Set();
        for (const triIndex of face.triangle_indices || []) {
          if (triIndex < 0 || triIndex >= triCount) continue;
          for (let corner = 0; corner < 3; corner++) {
            vertexIds.add(indices ? indices[triIndex * 3 + corner] : triIndex * 3 + corner);
          }
        }
        const projectedVertices = Array.from(vertexIds, (vertexId) =>
          this._projectPointForMarquee(pointAt(vertexId), width, height, pv));
        const fullyInside = projectedVertices.length > 0
          && projectedVertices.every((screen) => pointInside(screen));
        let crosses = false;
        if (isCrossing) {
          for (const triIndex of face.triangle_indices || []) {
            const ids = [0, 1, 2].map((corner) => indices
              ? indices[triIndex * 3 + corner] : triIndex * 3 + corner);
            const tri = ids.map((id) => this._projectPointForMarquee(pointAt(id), width, height, pv));
            if (triangleTouchesRect(tri)) { crosses = true; break; }
          }
        }
        if (!(isCrossing ? crosses : fullyInside)) continue;
        const firstTri = (face.triangle_indices || [0])[0];
        const firstIds = [0, 1, 2].map((corner) => indices
          ? indices[firstTri * 3 + corner] : firstTri * 3 + corner);
        const triPoints = firstIds.map(pointAt);
        const point = [0, 1, 2].map((axis) => triPoints.reduce((sum, p) => sum + p[axis], 0) / 3);
        selected.push({
          type: 'face', primitiveType: 'face', entityId: partId,
          subEntityId: `face_${face.face_id}`, subIndex: firstTri,
          faceId: face.face_id, faceTriangles: face.triangle_indices,
          boundaryEdges: face.boundary_edges, point,
          normal: face.normal || [0, 0, 1], distance: 0, positions, indices, partId,
        });
      }
    }
    return selected;
  }

  setMatrices(viewMatrix, projMatrix) {
    this.viewMatrix.set(viewMatrix);
    this.projMatrix.set(projMatrix);
  }

  updateCamera() {
    this.spherical.phi = Math.max(0.01, Math.min(Math.PI - 0.01, this.spherical.phi));
    this.spherical.radius = Math.max(1, this.spherical.radius);

    const sinPhi = Math.sin(this.spherical.phi);
    const px = this.target[0] + this.spherical.radius * sinPhi * Math.sin(this.spherical.theta);
    const py = this.target[1] + this.spherical.radius * Math.cos(this.spherical.phi);
    const pz = this.target[2] + this.spherical.radius * sinPhi * Math.cos(this.spherical.theta);

    if (this.camera && this.camera.position) {
      this.camera.position.set(px, py, pz);
      this.camera.lookAt(...this.target);
    }

    if (this.onViewChange) {
      this.onViewChange(this, this.spherical, this.target, [px, py, pz]);
    }
  }

  _getCameraBasis() {
    const sinPhi = Math.sin(this.spherical.phi);
    const cosPhi = Math.cos(this.spherical.phi);
    const sinTheta = Math.sin(this.spherical.theta);
    const cosTheta = Math.cos(this.spherical.theta);
    // Vector from target to camera (unit)
    const offset = [sinPhi * sinTheta, cosPhi, sinPhi * cosTheta];
    // Camera forward vector (looking from camera toward target)
    const fwd = [-offset[0], -offset[1], -offset[2]];
    // World up = +Y; right = normalize(cross(fwd, worldUp))
    let rx = -fwd[2];
    let ry = 0;
    let rz = fwd[0];
    const rLen = Math.hypot(rx, ry, rz);
    if (rLen < 1e-6) {
      rx = cosTheta; ry = 0; rz = -sinTheta;
    } else {
      rx /= rLen; rz /= rLen;
    }
    // Screen up = cross(right, fwd)
    const ux = ry * fwd[2] - rz * fwd[1];
    const uy = rz * fwd[0] - rx * fwd[2];
    const uz = rx * fwd[1] - ry * fwd[0];
    const uLen = Math.hypot(ux, uy, uz) || 1;
    return {
      offset,
      forward: fwd,
      right: [rx, ry, rz],
      up: [ux / uLen, uy / uLen, uz / uLen]
    };
  }

  panScreen(rightDelta, upDelta) {
    const { right, up } = this._getCameraBasis();
    this.target[0] += right[0] * rightDelta + up[0] * upDelta;
    this.target[1] += right[1] * rightDelta + up[1] * upDelta;
    this.target[2] += right[2] * rightDelta + up[2] * upDelta;
    this.updateCamera();
  }

  setPivotPreserveCamera(newTarget) {
    if (!Array.isArray(newTarget) || newTarget.length < 3) return;
    const sinPhi = Math.sin(this.spherical.phi);
    const camX = this.target[0] + this.spherical.radius * sinPhi * Math.sin(this.spherical.theta);
    const camY = this.target[1] + this.spherical.radius * Math.cos(this.spherical.phi);
    const camZ = this.target[2] + this.spherical.radius * sinPhi * Math.cos(this.spherical.theta);

    const nx = Number(newTarget[0]), ny = Number(newTarget[1]), nz = Number(newTarget[2]);
    if (!Number.isFinite(nx) || !Number.isFinite(ny) || !Number.isFinite(nz)) return;

    this.target = [nx, ny, nz];
    const dx = camX - nx;
    const dy = camY - ny;
    const dz = camZ - nz;
    const r = Math.max(0.5, Math.hypot(dx, dy, dz));
    this.spherical.radius = r;
    this.spherical.phi = Math.max(0.01, Math.min(Math.PI - 0.01, Math.acos(Math.max(-1, Math.min(1, dy / r)))));
    this.spherical.theta = Math.atan2(dx, dz);
    this.updateCamera();
  }

  setStandardView(viewType) {
    switch (viewType) {
      case 'iso':
        this.spherical.theta = Math.PI / 4;
        this.spherical.phi = Math.PI / 3;
        break;
      case 'top':
        this.spherical.theta = 0;
        this.spherical.phi = 0.001;
        break;
      case 'front':
        this.spherical.theta = 0;
        this.spherical.phi = Math.PI / 2;
        break;
      case 'right':
        this.spherical.theta = Math.PI / 2;
        this.spherical.phi = Math.PI / 2;
        break;
    }
    this.updateCamera();
  }

  zoomToFit(partId = null) {
    let minX = Infinity, minY = Infinity, minZ = Infinity;
    let maxX = -Infinity, maxY = -Infinity, maxZ = -Infinity;
    let found = false;

    if (this.renderPartsMap && this.renderPartsMap.size > 0) {
      for (const [pid, part] of this.renderPartsMap.entries()) {
        if (partId && pid !== partId) continue;
        if (!part || part.visible === false || !part.positions || part.positions.length < 8) continue;
        const pos = part.positions;
        for (let i = 0; i < pos.length; i += 8) {
          const x = pos[i], y = pos[i + 1], z = pos[i + 2];
          if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) continue;
          if (x < minX) minX = x;
          if (y < minY) minY = y;
          if (z < minZ) minZ = z;
          if (x > maxX) maxX = x;
          if (y > maxY) maxY = y;
          if (z > maxZ) maxZ = z;
          found = true;
        }
      }
      // If specific partId had no positions, fall back to fitting all visible parts
      if (!found && partId) {
        return this.zoomToFit(null);
      }
    }

    if (found) {
      const cx = (minX + maxX) * 0.5;
      const cy = (minY + maxY) * 0.5;
      const cz = (minZ + maxZ) * 0.5;
      const dx = maxX - minX;
      const dy = maxY - minY;
      const dz = maxZ - minZ;
      const diag = Math.hypot(dx, dy, dz);
      const radius = Math.max(0.5, diag * 1.15);
      this.target = [cx, cy, cz];
      this.spherical.radius = radius;
    } else {
      this.target = [0, 0, 0];
      this.spherical.radius = 500;
    }
    this.updateCamera();
  }

  zoomIn(factor = 0.8) {
    this.spherical.radius = Math.max(1.0, this.spherical.radius * factor);
    this.updateCamera();
  }

  zoomOut(factor = 1.25) {
    this.spherical.radius = Math.min(2000000.0, this.spherical.radius * factor);
    this.updateCamera();
  }

  initEvents() {
    let downX = 0;
    let downY = 0;
    let downEvent = null;
    let didDrag = false;
    const DRAG_THRESHOLD_PX = 4;

    this.canvas.addEventListener('mousedown', (e) => {
      this.lastMouseX = e.clientX;
      this.lastMouseY = e.clientY;
      downX = e.clientX;
      downY = e.clientY;
      downEvent = e;
      didDrag = false;

      if (e.button === 0) {
        this.isDragging = true;
      } else if (e.button === 2 || e.button === 1) {
        this.isPanning = true;
      }
    });

    this.canvas.addEventListener('dblclick', (e) => {
      const hit = this.performRaycast(e);
      if (hit && hit.point) {
        this.setPivotPreserveCamera(hit.point);
      } else {
        this.zoomToFit();
      }
    });

    window.addEventListener('mousemove', (e) => {
      const dx = e.clientX - this.lastMouseX;
      const dy = e.clientY - this.lastMouseY;

      if (this.isDragging || this.isPanning) {
        if (Math.hypot(e.clientX - downX, e.clientY - downY) >= DRAG_THRESHOLD_PX) {
          didDrag = true;
        }
      }

      if (this.isDragging) {
        this.spherical.theta -= dx * 0.005;
        this.spherical.phi -= dy * 0.005;
        this.updateCamera();
      } else if (this.isPanning) {
        const panSpeed = Math.max(0.05, this.spherical.radius * 0.0012);
        this.panScreen(-dx * panSpeed, dy * panSpeed);
      } else {
        this.raycastHover(e);
      }

      this.lastMouseX = e.clientX;
      this.lastMouseY = e.clientY;
    });

    window.addEventListener('mouseup', (e) => {
      if (this.isDragging && !didDrag && downEvent && downEvent.button === 0) {
        if (e.altKey) {
          const hit = this.performRaycast(downEvent);
          if (hit && hit.point) this.setPivotPreserveCamera(hit.point);
        } else {
          this.raycastSelect(downEvent);
        }
      }
      this.isDragging = false;
      this.isPanning = false;
      downEvent = null;
    });

    this.canvas.addEventListener('wheel', (e) => {
      e.preventDefault();
      // Proportional zoom feels consistent on both 5 mm and 5,000 mm assemblies
      const scale = Math.exp(Math.max(-300, Math.min(300, e.deltaY)) * 0.0012);
      this.spherical.radius = Math.max(0.5, Math.min(2000000.0, this.spherical.radius * scale));
      this.updateCamera();
    }, { passive: false });

    this.canvas.addEventListener('contextmenu', (e) => e.preventDefault());

    // Multi-modal Keyboard Navigation Hotkeys:
    // Shift+Arrows: Orbit | Ctrl+Arrows: Screen-Space Pan | R: Iso | F: Fit to Model
    window.addEventListener('keydown', (e) => {
      if (e.target.tagName === 'INPUT' || e.target.tagName === 'SELECT' || e.target.tagName === 'TEXTAREA') return;
      const orbitStep = (5.0 * Math.PI) / 180.0;
      const panStep = Math.max(0.1, this.spherical.radius * 0.06);
      const pickModes = { '1': 'part', '2': 'face', '3': 'edge', '4': 'vertex' };
      if (!e.ctrlKey && !e.metaKey && !e.altKey && pickModes[e.key]) {
        this.setFilter(pickModes[e.key]);
        e.preventDefault();
        return;
      }

      if (e.shiftKey) {
        if (e.key === 'ArrowLeft') { this.spherical.theta -= orbitStep; this.updateCamera(); e.preventDefault(); }
        else if (e.key === 'ArrowRight') { this.spherical.theta += orbitStep; this.updateCamera(); e.preventDefault(); }
        else if (e.key === 'ArrowUp') { this.spherical.phi = Math.max(0.01, this.spherical.phi - orbitStep); this.updateCamera(); e.preventDefault(); }
        else if (e.key === 'ArrowDown') { this.spherical.phi = Math.min(Math.PI - 0.01, this.spherical.phi + orbitStep); this.updateCamera(); e.preventDefault(); }
      } else if (e.ctrlKey || e.metaKey) {
        if (e.key === 'ArrowLeft') { this.panScreen(-panStep, 0); e.preventDefault(); }
        else if (e.key === 'ArrowRight') { this.panScreen(panStep, 0); e.preventDefault(); }
        else if (e.key === 'ArrowUp') { this.panScreen(0, panStep); e.preventDefault(); }
        else if (e.key === 'ArrowDown') { this.panScreen(0, -panStep); e.preventDefault(); }
      } else if (e.key === 'r' || e.key === 'R') {
        this.setStandardView('iso');
      } else if (e.key === 'f' || e.key === 'F') {
        this.zoomToFit();
      }
    });

    // Multi-Modal Touch & Gesture Gestures (1-Finger Orbit, 2-Finger Pinch Zoom & Camera-Relative Pan)
    let touchStartDist = 0;
    let touchStartCenter = [0, 0];
    this.canvas.addEventListener('touchstart', (e) => {
      if (e.touches.length === 1) {
        this.isDragging = true;
        this.lastMouseX = e.touches[0].clientX;
        this.lastMouseY = e.touches[0].clientY;
      } else if (e.touches.length === 2) {
        this.isDragging = false;
        this.isPanning = true;
        const dx = e.touches[0].clientX - e.touches[1].clientX;
        const dy = e.touches[0].clientY - e.touches[1].clientY;
        touchStartDist = Math.hypot(dx, dy);
        touchStartCenter = [(e.touches[0].clientX + e.touches[1].clientX) / 2, (e.touches[0].clientY + e.touches[1].clientY) / 2];
      }
    }, { passive: false });

    this.canvas.addEventListener('touchmove', (e) => {
      e.preventDefault();
      if (e.touches.length === 1 && this.isDragging) {
        const dx = e.touches[0].clientX - this.lastMouseX;
        const dy = e.touches[0].clientY - this.lastMouseY;
        this.spherical.theta -= dx * 0.005;
        this.spherical.phi -= dy * 0.005;
        this.updateCamera();
        this.lastMouseX = e.touches[0].clientX;
        this.lastMouseY = e.touches[0].clientY;
      } else if (e.touches.length === 2 && this.isPanning) {
        const dx = e.touches[0].clientX - e.touches[1].clientX;
        const dy = e.touches[0].clientY - e.touches[1].clientY;
        const curDist = Math.hypot(dx, dy);
        const pinchDelta = curDist - touchStartDist;
        const scale = Math.exp(-pinchDelta * 0.004);
        this.spherical.radius = Math.max(0.5, Math.min(2000000.0, this.spherical.radius * scale));
        touchStartDist = curDist;

        const curCenter = [(e.touches[0].clientX + e.touches[1].clientX) / 2, (e.touches[0].clientY + e.touches[1].clientY) / 2];
        const panDx = curCenter[0] - touchStartCenter[0];
        const panDy = curCenter[1] - touchStartCenter[1];
        const panSpeed = Math.max(0.05, this.spherical.radius * 0.0012);
        this.panScreen(-panDx * panSpeed, panDy * panSpeed);
        touchStartCenter = curCenter;
      }
    }, { passive: false });

    this.canvas.addEventListener('touchend', () => {
      this.isDragging = false;
      this.isPanning = false;
    });
  }

  raycastSelect(e) {
    if (!this.onSelectionChange) return;
    const hit = this.performRaycast(e);
    const isMulti = e.shiftKey || e.ctrlKey || e.metaKey;
    
    if (!hit) {
      if (!isMulti) {
        this.selectedEntities = [];
        this.onSelectionChange([], null, { part_id: null, sub_entity: null, multi_select: false });
      }
      return;
    }

    if (isMulti) {
      const idx = this.selectedEntities.findIndex(
        item => item.entityId === hit.entityId && item.subIndex === hit.subIndex && item.type === hit.type
      );
      if (idx >= 0) {
        this.selectedEntities.splice(idx, 1);
      } else {
        this.selectedEntities.push(hit);
      }
    } else {
      this.selectedEntities = [hit];
    }

    const statePayload = {
      part_id: hit.entityId || 'part_001',
      sub_entity: {
        type: hit.type.toUpperCase(),
        index: hit.subIndex >= 0 ? hit.subIndex : 0,
        coordinates: hit.point || [0, 0, 0]
      },
      multi_select: this.selectedEntities.length > 1
    };

    this.onSelectionChange(this.selectedEntities, hit, statePayload);
  }

  raycastHover(e) {
    const hit = this.performRaycast(e);
    if (this.onHoverChange) {
      this.onHoverChange(hit);
    }
  }

  performRaycast(e) {
    const rect = this.canvas.getBoundingClientRect();
    const clientX = e.clientX - rect.left;
    const clientY = e.clientY - rect.top;
    const w = rect.width || this.canvas.width;
    const h = rect.height || this.canvas.height;

    const xNdc = (2.0 * clientX) / w - 1.0;
    const yNdc = -(2.0 * clientY) / h + 1.0;

    const pv = new Float32Array(16);
    const invPV = new Float32Array(16);
    Matrix4.multiply(pv, this.projMatrix, this.viewMatrix);
    if (!Matrix4.invert(invPV, pv)) return null;

    // Matrix4.perspective() uses the OpenGL clip-depth convention [-1, +1].
    // Starting the ray at z=0 clipped away the near half of the frustum and
    // caused picks on much of the visible model to miss.
    const nearPt4 = [xNdc, yNdc, -1.0, 1.0];
    const farPt4 = [xNdc, yNdc, 1.0, 1.0];
    Matrix4.transformVec4(nearPt4, nearPt4, invPV);
    Matrix4.transformVec4(farPt4, farPt4, invPV);

    if (nearPt4[3] === 0 || farPt4[3] === 0) return null;
    const pNear = [nearPt4[0] / nearPt4[3], nearPt4[1] / nearPt4[3], nearPt4[2] / nearPt4[3]];
    const pFar = [farPt4[0] / farPt4[3], farPt4[1] / farPt4[3], farPt4[2] / farPt4[3]];

    const rayDir = [pFar[0] - pNear[0], pFar[1] - pNear[1], pFar[2] - pNear[2]];
    const len = Math.hypot(...rayDir);
    if (len < 1e-6) return null;
    rayDir[0] /= len; rayDir[1] /= len; rayDir[2] /= len;
    const rayOrigin = pNear;

    // Test all registered render parts if present
    if (this.renderPartsMap && this.renderPartsMap.size > 0) {
      let bestHit = null;
      let minDistance = Infinity;
      for (const [pid, part] of this.renderPartsMap.entries()) {
        if (part.visible === false || !part.positions) continue;
        const hit = this._raycastBuffer(rayOrigin, rayDir, part.positions, part.indices, pid);
        if (hit && hit.distance < minDistance) {
          minDistance = hit.distance;
          bestHit = hit;
        }
      }
      const smartSnap = this.csnapEnabled
        ? this._findSmartSnap(clientX, clientY, rayOrigin, rayDir, rect)
        : null;
      this.lastSmartSnap = smartSnap;
      if (smartSnap) {
        if (bestHit) {
          bestHit.smartSnap = smartSnap;
          bestHit.snapType = smartSnap.snapType;
          bestHit.snapPoint = smartSnap.point;
          const filter = (this.currentFilter || 'part').toLowerCase();
          if (filter === 'vertex' || filter === 'edge' || filter === 'line' || filter === 'smart') {
            bestHit.point = smartSnap.point;
          }
          return bestHit;
        }
        return {
          type: smartSnap.snapType,
          primitiveType: smartSnap.snapType,
          snapType: smartSnap.snapType,
          snapLabel: smartSnap.snapLabel,
          entityId: smartSnap.entityId,
          subEntityId: smartSnap.subEntityId,
          subIndex: -1,
          point: smartSnap.point,
          snapPoint: smartSnap.point,
          distance: smartSnap.distance,
          smartSnap
        };
      }
      return bestHit;
    }

    if (!this.geometryPositions || this.geometryPositions.length === 0) return null;
    const hit = this._raycastBuffer(rayOrigin, rayDir, this.geometryPositions, this.geometryIndices, 'part_001');
    const smartSnap = this.csnapEnabled
      ? this._findSmartSnap(clientX, clientY, rayOrigin, rayDir, rect)
      : null;
    this.lastSmartSnap = smartSnap;
    if (smartSnap) {
      if (hit) {
        hit.smartSnap = smartSnap;
        hit.snapType = smartSnap.snapType;
        hit.snapPoint = smartSnap.point;
        const filter = (this.currentFilter || 'part').toLowerCase();
        if (filter === 'vertex' || filter === 'edge' || filter === 'line' || filter === 'smart') {
          hit.point = smartSnap.point;
        }
        return hit;
      }
      return {
        type: smartSnap.snapType,
        primitiveType: smartSnap.snapType,
        snapType: smartSnap.snapType,
        snapLabel: smartSnap.snapLabel,
        entityId: smartSnap.entityId,
        subEntityId: smartSnap.subEntityId,
        subIndex: -1,
        point: smartSnap.point,
        snapPoint: smartSnap.point,
        distance: smartSnap.distance,
        smartSnap
      };
    }
    return hit;
  }

  _worldToScreenForSnap(point3D, rect) {
    if (!this.viewMatrix || !this.projMatrix || !rect) return null;
    const pv = new Float32Array(16);
    Matrix4.multiply(pv, this.projMatrix, this.viewMatrix);
    const clip = [0, 0, 0, 0];
    Matrix4.transformVec4(clip, [point3D[0], point3D[1], point3D[2], 1.0], pv);
    if (clip[3] <= 0) return null;
    const ndcX = clip[0] / clip[3];
    const ndcY = clip[1] / clip[3];
    return {
      x: ((ndcX + 1.0) * 0.5) * rect.width,
      y: ((1.0 - ndcY) * 0.5) * rect.height
    };
  }

  _segmentIntersection3D(a0, a1, b0, b1, tol = 1e-2) {
    const d1 = [a1[0] - a0[0], a1[1] - a0[1], a1[2] - a0[2]];
    const d2 = [b1[0] - b0[0], b1[1] - b0[1], b1[2] - b0[2]];
    const r = [a0[0] - b0[0], a0[1] - b0[1], a0[2] - b0[2]];
    const a = d1[0] * d1[0] + d1[1] * d1[1] + d1[2] * d1[2];
    const e = d2[0] * d2[0] + d2[1] * d2[1] + d2[2] * d2[2];
    if (a < 1e-9 || e < 1e-9) return null;
    const b = d1[0] * d2[0] + d1[1] * d2[1] + d1[2] * d2[2];
    const denom = a * e - b * b;
    // Skip parallel or nearly collinear segments
    if (denom < 1e-6 * a * e) return null;
    const c = d1[0] * r[0] + d1[1] * r[1] + d1[2] * r[2];
    const f = d2[0] * r[0] + d2[1] * r[1] + d2[2] * r[2];
    const s = (b * f - c * e) / denom;
    const t = (a * f - b * c) / denom;
    if (s < 0.02 || s > 0.98 || t < 0.02 || t > 0.98) return null;
    const p1 = [a0[0] + s * d1[0], a0[1] + s * d1[1], a0[2] + s * d1[2]];
    const p2 = [b0[0] + t * d2[0], b0[1] + t * d2[1], b0[2] + t * d2[2]];
    if (Math.hypot(p1[0] - p2[0], p1[1] - p2[1], p1[2] - p2[2]) > tol) return null;
    return [(p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5, (p1[2] + p2[2]) * 0.5];
  }

  _buildSmartSnapCandidates(partId, pos, indices) {
    if (!pos) return [];
    const cached = this._smartSnapCache.get(pos);
    if (cached && cached.partId === partId && cached.len === pos.length) {
      return cached.candidates;
    }

    const candidates = [];
    const seen = new Set();
    const addCandidate = (snapType, snapLabel, priority, point, suffix) => {
      if (!point || point.length < 3 || !Number.isFinite(point[0]) || !Number.isFinite(point[1]) || !Number.isFinite(point[2])) return;
      const key = `${snapType}:${Math.round(point[0] * 100)},${Math.round(point[1] * 100)},${Math.round(point[2] * 100)}`;
      if (seen.has(key)) return;
      seen.add(key);
      candidates.push({
        snapType,
        snapLabel,
        priority,
        entityId: partId,
        subEntityId: `${snapType}_${suffix}`,
        point
      });
    };

    const topology = this._getFaceTopology(partId, pos, indices);
    const groups = topology && Array.isArray(topology.groups) ? topology.groups : [];
    const allEdges = [];

    groups.forEach((group, gIdx) => {
      const edges = Array.isArray(group.boundary_edges) ? group.boundary_edges : [];
      if (!edges.length) return;

      // Accumulate unique vertices on this planar/coplanar face group for centroid & circle-center inference
      const faceVerts = [];
      const vertKeys = new Set();
      edges.forEach(([p0, p1], eIdx) => {
        allEdges.push([p0, p1]);
        addCandidate('vertex', 'Vertex', 1, p0, `${gIdx}_${eIdx}_a`);
        addCandidate('vertex', 'Vertex', 1, p1, `${gIdx}_${eIdx}_b`);
        addCandidate('midpoint', 'Midpoint', 4, [
          (p0[0] + p1[0]) * 0.5,
          (p0[1] + p1[1]) * 0.5,
          (p0[2] + p1[2]) * 0.5
        ], `${gIdx}_${eIdx}`);

        [p0, p1].forEach((pt) => {
          const vk = `${Math.round(pt[0] * 100)},${Math.round(pt[1] * 100)},${Math.round(pt[2] * 100)}`;
          if (!vertKeys.has(vk)) {
            vertKeys.add(vk);
            faceVerts.push(pt);
          }
        });
      });

      // Face / ring center (works for circular holes, cylinder caps, rectangles, polygons)
      if (faceVerts.length >= 3) {
        let cx = 0, cy = 0, cz = 0;
        for (const v of faceVerts) { cx += v[0]; cy += v[1]; cz += v[2]; }
        cx /= faceVerts.length; cy /= faceVerts.length; cz /= faceVerts.length;
        addCandidate('center', 'Center', 3, [cx, cy, cz], `face_${gIdx}`);
      }

      // Compute planar edge-edge intersections within this group (bounded for responsiveness)
      const cap = Math.min(edges.length, 64);
      for (let i = 0; i < cap; i++) {
        for (let j = i + 1; j < cap; j++) {
          const hitPt = this._segmentIntersection3D(edges[i][0], edges[i][1], edges[j][0], edges[j][1]);
          if (hitPt) {
            addCandidate('intersection', 'Intersection', 2, hitPt, `${gIdx}_${i}_${j}`);
          }
        }
      }
    });

    // Also detect intersections across nearby non-coplanar boundary edges (bounded cap)
    const crossCap = Math.min(allEdges.length, 96);
    for (let i = 0; i < crossCap; i++) {
      for (let j = i + 1; j < crossCap; j++) {
        const hitPt = this._segmentIntersection3D(allEdges[i][0], allEdges[i][1], allEdges[j][0], allEdges[j][1], 5e-2);
        if (hitPt) {
          addCandidate('intersection', 'Intersection', 2, hitPt, `x_${i}_${j}`);
        }
      }
    }

    this._smartSnapCache.set(pos, { partId, len: pos.length, candidates });
    return candidates;
  }

  _findSmartSnap(clientX, clientY, rayOrigin, rayDir, rect) {
    const radiusPx = this.smartSnapRadiusPx || 14;
    const sources = [];
    if (this.renderPartsMap && this.renderPartsMap.size > 0) {
      for (const [pid, part] of this.renderPartsMap.entries()) {
        if (part.visible === false || !part.positions) continue;
        sources.push([pid, part.positions, part.indices]);
      }
    } else if (this.geometryPositions && this.geometryPositions.length > 0) {
      sources.push(['part_001', this.geometryPositions, this.geometryIndices]);
    }
    if (!sources.length) return null;

    let best = null;
    for (const [pid, pos, indices] of sources) {
      const candidates = this._buildSmartSnapCandidates(pid, pos, indices);
      for (const cand of candidates) {
        const sp = this._worldToScreenForSnap(cand.point, rect);
        if (!sp) continue;
        const pxDist = Math.hypot(sp.x - clientX, sp.y - clientY);
        if (pxDist > radiusPx) continue;
        const delta = [cand.point[0] - rayOrigin[0], cand.point[1] - rayOrigin[1], cand.point[2] - rayOrigin[2]];
        const depth = delta[0] * rayDir[0] + delta[1] * rayDir[1] + delta[2] * rayDir[2];
        if (depth <= 0) continue;

        if (!best ||
            cand.priority < best.priority ||
            (cand.priority === best.priority && pxDist < best.pxDist - 0.5) ||
            (cand.priority === best.priority && Math.abs(pxDist - best.pxDist) <= 0.5 && depth < best.distance)) {
          best = {
            ...cand,
            pxDist,
            distance: depth
          };
        }
      }
    }
    return best;
  }

  _raycastBuffer(rayOrigin, rayDir, pos, indices, partId = 'part_001') {
    const stride = 8;
    const numVerts = Math.floor(pos.length / stride);
    const filter = this.csnapEnabled ? (this.currentFilter || 'part').toLowerCase() : 'part';
    const topology = (filter === 'face' || filter === 'edge' || filter === 'line')
      ? this._getFaceTopology(partId, pos, indices)
      : null;

    // CSnap vertex mode is exclusive: a miss must not silently select the part.
    if (filter === 'vertex') {
      let minRayDist = Infinity;
      let bestVertex = null;
      for (let i = 0; i < numVerts; i++) {
        const vertex = [pos[i * stride], pos[i * stride + 1], pos[i * stride + 2]];
        const delta = [vertex[0] - rayOrigin[0], vertex[1] - rayOrigin[1], vertex[2] - rayOrigin[2]];
        const projection = delta[0] * rayDir[0] + delta[1] * rayDir[1] + delta[2] * rayDir[2];
        if (projection <= 0) continue;
        const nearestRayPoint = [
          rayOrigin[0] + projection * rayDir[0],
          rayOrigin[1] + projection * rayDir[1],
          rayOrigin[2] + projection * rayDir[2]
        ];
        const distance = Math.hypot(vertex[0] - nearestRayPoint[0], vertex[1] - nearestRayPoint[1], vertex[2] - nearestRayPoint[2]);
        if (distance < 5.0 && distance < minRayDist) {
          minRayDist = distance;
          bestVertex = {
            type: 'vertex', primitiveType: 'vertex', entityId: partId,
            subEntityId: `vtx_${i}`, subIndex: i, point: vertex,
            distance: projection, positions: pos, indices
          };
        }
      }
      return bestVertex;
    }

    // Edge mode tests the boundaries of planar tessellated faces, not every
    // triangle diagonal. Edges are approximate tessellation edges for mesh-only
    // imports; a true B-Rep edge ID is used when a backend topology is available.
    if (filter === 'edge' || filter === 'line') {
      const edgeCandidates = [];
      const unique = new Set();
      (topology ? topology.groups : []).forEach((group) => {
        (group.boundary_edges || []).forEach(([p0, p1]) => {
          const a = p0.map((v) => Math.round(v * 1000)).join(',');
          const b = p1.map((v) => Math.round(v * 1000)).join(',');
          const key = a < b ? `${a}|${b}` : `${b}|${a}`;
          if (!unique.has(key)) { unique.add(key); edgeCandidates.push([p0, p1]); }
        });
      });
      if (!edgeCandidates.length) {
        const triCount = indices ? Math.floor(indices.length / 3) : Math.floor(numVerts / 3);
        for (let t = 0; t < triCount; t++) {
          const ids = [indices ? indices[t * 3] : t * 3, indices ? indices[t * 3 + 1] : t * 3 + 1, indices ? indices[t * 3 + 2] : t * 3 + 2];
          for (let e = 0; e < 3; e++) {
            const p0 = [pos[ids[e] * stride], pos[ids[e] * stride + 1], pos[ids[e] * stride + 2]];
            const p1 = [pos[ids[(e + 1) % 3] * stride], pos[ids[(e + 1) % 3] * stride + 1], pos[ids[(e + 1) % 3] * stride + 2]];
            const a = p0.map((v) => Math.round(v * 1000)).join(',');
            const b = p1.map((v) => Math.round(v * 1000)).join(',');
            const key = a < b ? `${a}|${b}` : `${b}|${a}`;
            if (!unique.has(key)) { unique.add(key); edgeCandidates.push([p0, p1]); }
          }
        }
      }

      let minEdgeDistance = Infinity;
      let bestEdge = null;
      edgeCandidates.forEach(([p0, p1], edgeIndex) => {
        const u = [p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]];
        const w0 = [rayOrigin[0] - p0[0], rayOrigin[1] - p0[1], rayOrigin[2] - p0[2]];
        const a = u[0] * u[0] + u[1] * u[1] + u[2] * u[2];
        if (a < 1e-12) return;
        const b = u[0] * rayDir[0] + u[1] * rayDir[1] + u[2] * rayDir[2];
        const d = u[0] * w0[0] + u[1] * w0[1] + u[2] * w0[2];
        const e = rayDir[0] * w0[0] + rayDir[1] * w0[1] + rayDir[2] * w0[2];
        const denom = a - b * b;
        if (Math.abs(denom) < 1e-8) return;
        const s = Math.max(0, Math.min(1, (d - b * e) / denom));
        const point = [p0[0] + s * u[0], p0[1] + s * u[1], p0[2] + s * u[2]];
        const delta = [point[0] - rayOrigin[0], point[1] - rayOrigin[1], point[2] - rayOrigin[2]];
        const projection = delta[0] * rayDir[0] + delta[1] * rayDir[1] + delta[2] * rayDir[2];
        if (projection <= 0) return;
        const rayPoint = [rayOrigin[0] + projection * rayDir[0], rayOrigin[1] + projection * rayDir[1], rayOrigin[2] + projection * rayDir[2]];
        const distance = Math.hypot(point[0] - rayPoint[0], point[1] - rayPoint[1], point[2] - rayPoint[2]);
        if (distance < 4.0 && distance < minEdgeDistance) {
          minEdgeDistance = distance;
          bestEdge = {
            type: 'edge', primitiveType: 'edge', entityId: partId,
            subEntityId: `edge_${edgeIndex}`, subIndex: edgeIndex,
            point, distance: projection, edgeVertices: [p0, p1], positions: pos, indices
          };
        }
      });
      return bestEdge;
    }

    const triCount = indices ? Math.floor(indices.length / 3) : Math.floor(numVerts / 3);
    let closestDist = Infinity;
    let bestHit = null;
    for (let t = 0; t < triCount; t++) {
      const vertexIds = [indices ? indices[t * 3] : t * 3, indices ? indices[t * 3 + 1] : t * 3 + 1, indices ? indices[t * 3 + 2] : t * 3 + 2];
      const v = vertexIds.map((id) => [pos[id * stride], pos[id * stride + 1], pos[id * stride + 2]]);
      const edge1 = [v[1][0] - v[0][0], v[1][1] - v[0][1], v[1][2] - v[0][2]];
      const edge2 = [v[2][0] - v[0][0], v[2][1] - v[0][1], v[2][2] - v[0][2]];
      const pvec = [
        rayDir[1] * edge2[2] - rayDir[2] * edge2[1],
        rayDir[2] * edge2[0] - rayDir[0] * edge2[2],
        rayDir[0] * edge2[1] - rayDir[1] * edge2[0]
      ];
      const det = edge1[0] * pvec[0] + edge1[1] * pvec[1] + edge1[2] * pvec[2];
      if (Math.abs(det) < 1e-7) continue;
      const invDet = 1 / det;
      const tvec = [rayOrigin[0] - v[0][0], rayOrigin[1] - v[0][1], rayOrigin[2] - v[0][2]];
      const u = (tvec[0] * pvec[0] + tvec[1] * pvec[1] + tvec[2] * pvec[2]) * invDet;
      if (u < 0 || u > 1) continue;
      const qvec = [
        tvec[1] * edge1[2] - tvec[2] * edge1[1],
        tvec[2] * edge1[0] - tvec[0] * edge1[2],
        tvec[0] * edge1[1] - tvec[1] * edge1[0]
      ];
      const baryV = (rayDir[0] * qvec[0] + rayDir[1] * qvec[1] + rayDir[2] * qvec[2]) * invDet;
      if (baryV < 0 || u + baryV > 1) continue;
      const dist = (edge2[0] * qvec[0] + edge2[1] * qvec[1] + edge2[2] * qvec[2]) * invDet;
      if (dist <= 1e-4 || dist >= closestDist) continue;
      closestDist = dist;
      const hitPoint = [
        rayOrigin[0] + dist * rayDir[0],
        rayOrigin[1] + dist * rayDir[1],
        rayOrigin[2] + dist * rayDir[2]
      ];
      let normal = [pos[vertexIds[0] * stride + 3], pos[vertexIds[0] * stride + 4], pos[vertexIds[0] * stride + 5]];
      if (Math.hypot(...normal) < 1e-8) {
        normal = [
          edge1[1] * edge2[2] - edge1[2] * edge2[1],
          edge1[2] * edge2[0] - edge1[0] * edge2[2],
          edge1[0] * edge2[1] - edge1[1] * edge2[0]
        ];
        const nLen = Math.hypot(...normal) || 1;
        normal = normal.map((value) => value / nLen);
      }
      const face = topology && topology.triToFace.get(t);
      const isFaceMode = filter === 'face';
      bestHit = {
        type: isFaceMode ? 'face' : 'part',
        primitiveType: isFaceMode ? 'face' : 'part',
        entityId: partId,
        subEntityId: isFaceMode ? `face_${face ? face.face_id : t}` : partId,
        subIndex: t,
        faceId: face ? face.face_id : t,
        faceTriangles: face ? face.triangle_indices : [t],
        boundaryEdges: face ? face.boundary_edges : null,
        point: hitPoint, normal, distance: dist,
        positions: pos, indices, partId
      };
    }
    return bestHit;
  }
}

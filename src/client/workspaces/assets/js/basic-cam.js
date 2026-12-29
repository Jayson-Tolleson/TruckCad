/* Conservative first CAM operation: a raster facing pass over a rectangular stock blank. */
export function generateFacingProgram(options = {}) {
  const stockX = Number(options.stockX);
  const stockY = Number(options.stockY);
  const toolDiameter = Number(options.toolDiameter);
  const depth = Math.max(0.1, Math.min(1.5, Number(options.depth) || 0.5));
  const stepoverRatio = Math.max(0.2, Math.min(0.8, Number(options.stepoverRatio) || 0.6));
  const feed = Math.max(30, Math.min(3000, Number(options.feed) || 500));
  const safeZ = Math.max(5, Math.min(50, Number(options.safeZ) || 10));
  const spindle = Math.max(500, Math.min(30000, Number(options.spindleRpm) || 8000));
  const toolNumber = Math.max(1, Math.round(Number(options.toolNumber) || 1));

  if (!Number.isFinite(stockX) || !Number.isFinite(stockY) || stockX < 10 || stockY < 10) {
    throw new Error('Stock X and Y dimensions must both be at least 10 mm.');
  }
  if (!Number.isFinite(toolDiameter) || toolDiameter < 0.2 || toolDiameter > Math.min(stockX, stockY)) {
    throw new Error('Tool diameter must be at least 0.2 mm and smaller than the stock dimensions.');
  }

  const stepover = Math.max(0.1, toolDiameter * stepoverRatio);
  const yMin = -stockY / 2;
  const yMax = stockY / 2;
  const xMin = -stockX / 2;
  const xMax = stockX / 2;
  const rows = Math.max(2, Math.ceil(stockY / stepover) + 1);
  const actualStep = stockY / (rows - 1);
  const lines = [
    '(GeoParametric3D basic CAM: rectangular stock facing)',
    '(2.5D demonstration operation; not a shape-aware part strategy)',
    'G21 G90 G17 G94',
    'G54',
    `T${toolNumber} M6`,
    `S${Math.round(spindle)} M3`,
    `G0 Z${safeZ.toFixed(3)}`,
    `G0 X${xMin.toFixed(3)} Y${yMin.toFixed(3)}`,
    `G1 Z-${depth.toFixed(3)} F${Math.round(feed * 0.35)}`
  ];

  for (let row = 0; row < rows; row++) {
    const y = yMin + row * actualStep;
    const x = row % 2 === 0 ? xMax : xMin;
    lines.push(`G1 X${x.toFixed(3)} Y${y.toFixed(3)} F${Math.round(feed)}`);
    if (row < rows - 1) {
      lines.push(`G0 Z${safeZ.toFixed(3)}`);
      const nextY = yMin + (row + 1) * actualStep;
      lines.push(`G0 Y${nextY.toFixed(3)}`);
      lines.push(`G1 Z-${depth.toFixed(3)} F${Math.round(feed * 0.35)}`);
    }
  }
  lines.push('G0 Z' + safeZ.toFixed(3), 'M5', 'M9', 'M30');
  return {
    gcode: lines.join('\n') + '\n',
    operation: 'Facing',
    rows,
    stepover,
    depth,
    bounds: { x: [xMin, xMax], y: [yMin, yMax], z: [-depth, safeZ] }
  };
}

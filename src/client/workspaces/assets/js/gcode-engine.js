/* GeoParametric3D Manufacturing Workspaces — offline G-code interpreter.
 * This is a simulation/inspection interpreter, not a machine-control sender.
 */
const AXES = ['x', 'y', 'z', 'a'];
const DEFAULT_LIMITS = {
  x: { min: -300, max: 300 },
  y: { min: -200, max: 200 },
  z: { min: -250, max: 150 },
  a: { min: -360000, max: 360000 }
};

function cleanLine(line) {
  return String(line ?? '')
    .replace(/\([^)]*\)/g, ' ')
    .replace(/;.*/, '')
    .trim();
}

function parseWords(line) {
  const result = [];
  const re = /([A-Z])\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))/gi;
  let match;
  while ((match = re.exec(line))) {
    result.push({ letter: match[1].toUpperCase(), value: Number(match[2]) });
  }
  return result;
}

function arcCenterFromRadius(start, end, radiusWord, clockwise) {
  const dx = end.x - start.x;
  const dy = end.y - start.y;
  const chord = Math.hypot(dx, dy);
  const radius = Math.abs(radiusWord);
  if (chord < 1e-8 || chord > radius * 2 + 1e-6) return null;
  const half = chord / 2;
  const h = Math.sqrt(Math.max(0, radius * radius - half * half));
  const mx = (start.x + end.x) / 2;
  const my = (start.y + end.y) / 2;
  const px = -dy / chord;
  const py = dx / chord;
  const candidates = [
    { x: mx + px * h, y: my + py * h },
    { x: mx - px * h, y: my - py * h }
  ];
  const sweepFor = center => {
    const a0 = Math.atan2(start.y - center.y, start.x - center.x);
    const a1 = Math.atan2(end.y - center.y, end.x - center.x);
    let sweep = a1 - a0;
    if (clockwise && sweep >= 0) sweep -= Math.PI * 2;
    if (!clockwise && sweep <= 0) sweep += Math.PI * 2;
    return sweep;
  };
  const scored = candidates.map(center => ({ center, sweep: sweepFor(center) }));
  const wantMajor = radiusWord < 0;
  scored.sort((a, b) => {
    const aMajor = Math.abs(a.sweep) > Math.PI + 1e-6;
    const bMajor = Math.abs(b.sweep) > Math.PI + 1e-6;
    return Number(aMajor !== wantMajor) - Number(bMajor !== wantMajor);
  });
  return scored[0].center;
}

function makeArc(start, end, center, clockwise, meta) {
  const a0 = Math.atan2(start.y - center.y, start.x - center.x);
  const a1 = Math.atan2(end.y - center.y, end.x - center.x);
  let sweep = a1 - a0;
  if (clockwise && sweep >= 0) sweep -= Math.PI * 2;
  if (!clockwise && sweep <= 0) sweep += Math.PI * 2;
  const radius = Math.hypot(start.x - center.x, start.y - center.y);
  const count = Math.max(2, Math.ceil(Math.abs(sweep) / (Math.PI / 36)));
  const points = [];
  for (let i = 1; i <= count; i++) {
    const t = i / count;
    const angle = a0 + sweep * t;
    points.push({
      x: center.x + Math.cos(angle) * radius,
      y: center.y + Math.sin(angle) * radius,
      z: start.z + (end.z - start.z) * t,
      a: start.a + (end.a - start.a) * t
    });
  }
  return points.map((point, i) => ({
    from: i === 0 ? { ...start } : { ...points[i - 1] },
    to: point,
    motion: clockwise ? 'G2' : 'G3',
    rapid: false,
    feed: meta.feed,
    spindle: meta.spindle,
    spindleOn: meta.spindleOn,
    tool: meta.tool,
    line: meta.line
  }));
}

function segmentLength(a, b) {
  const linear = Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z);
  const rotaryEquivalent = Math.abs(b.a - a.a) * Math.PI / 180 * 10;
  return Math.max(linear, rotaryEquivalent);
}

export function parseGCode(source, options = {}) {
  const limits = { ...DEFAULT_LIMITS, ...(options.limits || {}) };
  const warnings = [];
  const errors = [];
  const segments = [];
  const events = [];
  const state = {
    position: { x: 0, y: 0, z: 0, a: 0 },
    units: 'mm',
    scale: 1,
    absolute: true,
    motion: 'G0',
    plane: 'G17',
    feed: 600,
    spindle: 0,
    spindleOn: false,
    coolant: false,
    tool: 1
  };
  let estimatedMinutes = 0;
  const lines = String(source ?? '').split(/\r?\n/);

  for (let lineIndex = 0; lineIndex < lines.length; lineIndex++) {
    const lineNumber = lineIndex + 1;
    const clean = cleanLine(lines[lineIndex]);
    if (!clean) continue;
    const words = parseWords(clean);
    if (!words.length) continue;
    const byLetter = new Map();
    for (const word of words) byLetter.set(word.letter, word.value);

    let suppressAxisMotion = false;
    for (const { letter, value } of words) {
      if (letter !== 'G') continue;
      const g = Math.round(value * 100) / 100;
      if ([0, 1, 2, 3].includes(g)) state.motion = `G${g}`;
      else if (g === 17) state.plane = 'G17';
      else if (g === 18 || g === 19) {
        state.plane = `G${g}`;
        warnings.push(`Line ${lineNumber}: ${state.plane} arc plane is not simulated; only XY (G17) arcs are supported.`);
      }
      else if (g === 20) { state.units = 'in'; state.scale = 25.4; }
      else if (g === 21) { state.units = 'mm'; state.scale = 1; }
      else if (g === 90) state.absolute = true;
      else if (g === 91) state.absolute = false;
      else if ([40, 49, 80, 94].includes(g)) {
        // Common cancellation / feed-mode setup codes; no geometry compensation is applied.
      }
      else if ([54, 55, 56, 57, 58, 59].includes(g)) {
        suppressAxisMotion = true;
        warnings.push(`Line ${lineNumber}: G${g} work coordinate system is selected, but machine work offsets are not applied in this preview; axis words on this block are not plotted.`);
      }
      else if (g === 64) {
        warnings.push(`Line ${lineNumber}: G64 path blending is not modelled; programmed geometry is shown without controller blending.`);
      }
      else if (g === 4) {
        const dwell = Math.max(0, byLetter.get('P') || byLetter.get('X') || 0);
        events.push({ type: 'dwell', line: lineNumber, seconds: dwell, position: { ...state.position } });
      }
      else if ([10, 28, 30, 43, 52, 53, 73, 81, 82, 83, 84, 85, 86, 87, 88, 89, 92].includes(g) || (g >= 38.2 && g <= 38.5)) {
        suppressAxisMotion = true;
        warnings.push(`Line ${lineNumber}: ${`G${g}`} is recognized but not executed by the visual simulator; axis words on this block are not plotted.`);
      }
      else {
        suppressAxisMotion = true;
        warnings.push(`Line ${lineNumber}: unsupported G${g} block; command ignored and axis words on this block are not plotted.`);
      }
    }

    for (const { letter, value } of words) {
      if (letter === 'F') {
        state.feed = Math.max(0, value * state.scale);
      } else if (letter === 'S') {
        state.spindle = Math.max(0, value);
      } else if (letter === 'T') {
        state.tool = Math.max(0, Math.round(value));
      }
    }

    for (const { letter, value } of words) {
      if (letter !== 'M') continue;
      const m = Math.round(value);
      if (m === 3 || m === 4) state.spindleOn = true;
      else if (m === 5) state.spindleOn = false;
      else if (m === 6) events.push({ type: 'tool-change', line: lineNumber, tool: state.tool, position: { ...state.position } });
      else if (m === 8) state.coolant = true;
      else if (m === 9) state.coolant = false;
      else if (m === 2 || m === 30) events.push({ type: 'program-end', line: lineNumber });
      else warnings.push(`Line ${lineNumber}: M${m} is not simulated.`);
    }

    const hasAxis = AXES.some(axis => byLetter.has(axis.toUpperCase()));
    if (!hasAxis || suppressAxisMotion) continue;
    if ((state.motion === 'G2' || state.motion === 'G3') && state.plane !== 'G17') {
      warnings.push(`Line ${lineNumber}: ${state.motion} in ${state.plane} is not simulated; axis words on this block are not plotted.`);
      continue;
    }
    const start = { ...state.position };
    const end = { ...state.position };
    for (const axis of AXES) {
      const word = byLetter.get(axis.toUpperCase());
      if (word === undefined) continue;
      const scaled = axis === 'a' ? word : word * state.scale;
      end[axis] = state.absolute ? scaled : start[axis] + scaled;
    }

    let madeSegments;
    if ((state.motion === 'G2' || state.motion === 'G3') && state.plane === 'G17') {
      let center = null;
      if (byLetter.has('I') || byLetter.has('J')) {
        center = {
          x: start.x + (byLetter.get('I') || 0) * state.scale,
          y: start.y + (byLetter.get('J') || 0) * state.scale
        };
      } else if (byLetter.has('R')) {
        center = arcCenterFromRadius(start, end, byLetter.get('R') * state.scale, state.motion === 'G2');
      }
      if (center) {
        madeSegments = makeArc(start, end, center, state.motion === 'G2', {
          feed: state.feed, spindle: state.spindle, spindleOn: state.spindleOn, tool: state.tool, line: lineNumber
        });
      } else {
        warnings.push(`Line ${lineNumber}: arc has no valid I/J or R centre; treated as a straight move.`);
      }
    }
    if (!madeSegments) {
      madeSegments = [{
        from: start,
        to: end,
        motion: state.motion,
        rapid: state.motion === 'G0',
        feed: state.feed,
        spindle: state.spindle,
        spindleOn: state.spindleOn,
        tool: state.tool,
        line: lineNumber
      }];
    }

    for (const segment of madeSegments) {
      const length = segmentLength(segment.from, segment.to);
      segment.length = length;
      segments.push(segment);
      const speed = segment.rapid ? 6000 : Math.max(1, segment.feed || state.feed || 600);
      estimatedMinutes += length / speed;
    }
    state.position = end;
  }

  const bounds = {};
  for (const axis of AXES) {
    const values = [0, ...segments.flatMap(s => [s.from[axis], s.to[axis]])];
    bounds[axis] = { min: Math.min(...values), max: Math.max(...values) };
    const limit = limits[axis] || DEFAULT_LIMITS[axis];
    for (const segment of segments) {
      for (const point of [segment.from, segment.to]) {
        if (point[axis] < limit.min - 1e-6 || point[axis] > limit.max + 1e-6) {
          errors.push(`Line ${segment.line}: ${axis.toUpperCase()}${point[axis].toFixed(3)} mm/deg exceeds configured travel [${limit.min}, ${limit.max}].`);
          break;
        }
      }
    }
  }

  return {
    segments,
    events,
    warnings: [...new Set(warnings)],
    errors: [...new Set(errors)],
    bounds,
    estimatedMinutes,
    units: state.units,
    finalPosition: { ...state.position },
    tool: state.tool,
    spindle: state.spindle,
    lineCount: lines.length,
    moveCount: segments.length,
    cuttingMoveCount: segments.filter(s => !s.rapid && s.spindleOn).length
  };
}

export function formatDuration(minutes) {
  if (!Number.isFinite(minutes) || minutes <= 0) return '0:00';
  const seconds = Math.round(minutes * 60);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}

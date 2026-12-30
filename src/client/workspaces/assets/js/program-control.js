/* G-code operator events and tool metadata for the CNC program review UI.
 * Inspection only: these events never issue commands to a physical controller.
 */
const DEFAULT_TOOL_TABLE = {
  1: { number: 1, name: '6 mm Flat End Mill', type: 'flat', diameter: 6 },
  2: { number: 2, name: '6 mm Ball Nose', type: 'ball', diameter: 6 },
  3: { number: 3, name: '90 degree V-bit', type: 'vbit', diameter: 12 },
  4: { number: 4, name: '6 mm Drill', type: 'drill', diameter: 6 },
  5: { number: 5, name: '20 mm Face Mill', type: 'face', diameter: 20 },
  6: { number: 6, name: '3 mm Flat End Mill', type: 'flat', diameter: 3 }
};

function readComments(line) {
  const comments = [...String(line).matchAll(/\(([^)]*)\)/g)].map(match => match[1]);
  const semicolon = String(line).match(/;(.+)$/);
  if (semicolon) comments.push(semicolon[1]);
  return comments;
}

function readToolWords(line) {
  const code = String(line).replace(/\([^)]*\)/g, ' ').replace(/;.*/, '');
  const matches = [...code.matchAll(/\bT\s*(\d+)\b/gi)];
  return matches.length ? Number(matches[matches.length - 1][1]) : null;
}

function readMWords(line) {
  const code = String(line).replace(/\([^)]*\)/g, ' ').replace(/;.*/, '');
  return [...code.matchAll(/\bM\s*(\d+(?:\.\d+)?)\b/gi)].map(match => Math.round(Number(match[1])));
}

function describeToolComment(comment) {
  const match = String(comment).match(/(?:TOOL\s*)?T?\s*(\d+)\s*[-:=]\s*(.+)$/i);
  if (!match) return null;
  const number = Number(match[1]);
  const name = match[2].trim();
  const diameterMatch = name.match(/(\d+(?:\.\d+)?)\s*mm/i);
  const lower = name.toLowerCase();
  const type = /ball|bull.?nose/.test(lower) ? 'ball'
    : /drill/.test(lower) ? 'drill'
    : /face.?mill/.test(lower) ? 'face'
    : /v.?bit|engrave/.test(lower) ? 'vbit'
    : /hob/.test(lower) ? 'hob' : 'flat';
  return { number, name, type, diameter: diameterMatch ? Number(diameterMatch[1]) : null };
}

function countSegmentsThroughLine(segments, line) {
  let count = 0;
  for (const segment of segments) if (Number(segment.line) <= line) count += 1;
  return count;
}

export function describeProgramEvent(event) {
  if (!event) return { title: '', detail: '', instructions: [] };
  if (event.type === 'tool-change') {
    const toolName = event.toolName || `Tool T${event.tool}`;
    return {
      title: `Install T${event.tool} — ${toolName}`,
      detail: 'Manual tool change checkpoint (M6). The virtual cycle is paused until acknowledged.',
      instructions: [
        'Stop and verify the spindle is stopped before handling the tool.',
        'Install the specified cutter and verify its diameter, flute length and stick-out.',
        'Measure tool length and verify the correct controller tool-length offset is selected; do not assume the H register matches the T number.',
        'Check collet retention, workholding clearance and safe retract clearance.',
        'Confirm the installed tool matches the program before continuing.'
      ]
    };
  }
  if (event.type === 'program-stop') {
    return {
      title: 'Operator stop — M0',
      detail: 'Unconditional program stop. The operator must inspect the machine before resuming.',
      instructions: ['Verify the machine is stationary.', 'Inspect the workpiece, fixture, cutter and chip clearance.', 'Resume only after the setup is safe.']
    };
  }
  if (event.type === 'optional-stop') {
    return {
      title: 'Optional stop — M1',
      detail: 'Optional program stop exposed as an operator checkpoint in this review.',
      instructions: ['Inspect the operation and tool condition.', 'Confirm the next operation can safely continue.']
    };
  }
  if (event.type === 'pallet-change') {
    return {
      title: 'Pallet change — M60',
      detail: 'Pallet or fixture change requested. Work offsets and clamping must be verified.',
      instructions: ['Verify the pallet/fixture is correctly seated and clamped.', 'Verify the active work coordinate system and datum.', 'Confirm tool and fixture clearance before continuing.']
    };
  }
  if (event.type === 'dwell') {
    return {
      title: `Dwell — ${Number(event.seconds || 0).toFixed(3)} seconds`,
      detail: 'Programmed dwell (G4).',
      instructions: ['The dwell duration is recorded for review; controller-specific dwell timing is not reproduced by this event panel.']
    };
  }
  return { title: event.type || 'Program event', detail: '', instructions: [] };
}

export function enrichProgramEvents(source, parsed) {
  const toolTable = Object.fromEntries(Object.entries(DEFAULT_TOOL_TABLE).map(([key, value]) => [key, { ...value }]));
  const lines = String(source ?? '').split(/\r?\n/);
  for (const line of lines) {
    for (const comment of readComments(line)) {
      const tool = describeToolComment(comment);
      if (tool) toolTable[tool.number] = { ...toolTable[tool.number], ...tool };
    }
  }

  const events = (parsed?.events || []).map(event => ({ ...event }));
  const existing = new Set(events.map(event => `${event.type}:${event.line}`));
  let selectedTool = 1;
  for (let index = 0; index < lines.length; index += 1) {
    const lineNumber = index + 1;
    const toolWord = readToolWords(lines[index]);
    if (toolWord !== null) selectedTool = toolWord;
    for (const m of readMWords(lines[index])) {
      let event = null;
      if (m === 0) event = { type: 'program-stop', line: lineNumber, code: 'M0' };
      else if (m === 1) event = { type: 'optional-stop', line: lineNumber, code: 'M1' };
      else if (m === 60) event = { type: 'pallet-change', line: lineNumber, code: 'M60' };
      if (event && !existing.has(`${event.type}:${lineNumber}`)) {
        events.push(event);
        existing.add(`${event.type}:${lineNumber}`);
      }
    }
  }

  for (const event of events) {
    event.segmentIndex = countSegmentsThroughLine(parsed?.segments || [], Number(event.line) || 0);
    event.operatorRequired = ['tool-change', 'program-stop', 'optional-stop', 'pallet-change'].includes(event.type);
    if (event.type === 'tool-change') {
      const tool = Number(event.tool || selectedTool);
      event.tool = tool;
      event.toolName = toolTable[tool]?.name || `Unlisted cutter T${tool}`;
      event.toolType = toolTable[tool]?.type || 'unknown';
      event.toolDiameter = toolTable[tool]?.diameter ?? null;
      event.lengthOffset = null;
    }
    if (event.type === 'dwell') event.operatorRequired = false;
  }
  events.sort((a, b) => (a.segmentIndex - b.segmentIndex) || (a.line - b.line));
  return { ...parsed, events, toolTable };
}

export function listOperatorEvents(events = []) {
  return events.filter(event => event.operatorRequired);
}

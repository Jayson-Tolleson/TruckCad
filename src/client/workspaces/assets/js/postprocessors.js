/* Formatting and validation helpers for offline G-code export. */
export const POST_PROFILES = {
  linuxcnc: {
    label: 'LinuxCNC',
    header: ['(GeoParametric3D — LinuxCNC)', 'G21 G90 G17 G94', 'G40 G49 G80'],
    footer: ['M5', 'M9', 'G49', 'G40', 'M30']
  },
  grbl: {
    label: 'GRBL',
    header: ['(GeoParametric3D — GRBL)', 'G21 G90 G17 G94', 'G54'],
    footer: ['M5', 'M9', 'M30']
  }
};

export function postProcessProgram(source, profileName = 'linuxcnc', options = {}) {
  const profile = POST_PROFILES[profileName];
  if (!profile) throw new Error(`Unknown postprocessor: ${profileName}`);
  const body = String(source ?? '').replace(/\r/g, '').split('\n')
    .map(line => line.trimEnd())
    .filter(line => line.length > 0 && !/^\s*%\s*$/.test(line));
  while (body.length && /^M(?:2|30)\b/i.test(body[body.length - 1])) body.pop();
  const warnings = [];
  if (profileName === 'grbl' && /\bA[+-]?(?:\d+(?:\.\d*)?|\.\d+)/i.test(body.join('\n')) && !options.grblRotaryEnabled) {
    warnings.push('A-axis words detected. This GRBL profile does not enable a rotary axis; confirm the target firmware and configuration before use.');
  }
  if (/\bG(?:2|3)\b/i.test(body.join('\n'))) {
    warnings.push('Arc commands are retained. Confirm the target controller supports the selected plane, radius format and arc tolerance.');
  }
  const output = [...profile.header, ...body, ...profile.footer].join('\n') + '\n';
  return { output, warnings, profile: profile.label };
}

export function downloadText(filename, text, mime = 'text/plain') {
  const blob = new Blob([text], { type: `${mime};charset=utf-8` });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

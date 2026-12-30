/** Persisted dimensional display preferences. Geometry remains canonical millimetres. */
export const UNIT_PREFERENCES_KEY = 'gp3d_unit_preferences_v1';
export const DEFAULT_LINEAR_UNIT = 'in';

export function getLinearUnit() {
  try {
    const stored = typeof localStorage !== 'undefined'
      ? JSON.parse(localStorage.getItem(UNIT_PREFERENCES_KEY) || 'null')
      : null;
    const unit = stored?.linearUnit || stored?.units || DEFAULT_LINEAR_UNIT;
    return ['mm', 'in', 'ft'].includes(unit) ? unit : DEFAULT_LINEAR_UNIT;
  } catch (_) {
    return DEFAULT_LINEAR_UNIT;
  }
}

export function setLinearUnit(unit) {
  const normalized = String(unit || '').toLowerCase();
  if (!['mm', 'in', 'ft'].includes(normalized)) {
    throw new RangeError(`Unsupported linear display unit: ${unit}`);
  }
  try {
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(UNIT_PREFERENCES_KEY, JSON.stringify({ linearUnit: normalized }));
    }
  } catch (_) { /* Preferences remain usable for the current session. */ }
  if (typeof window !== 'undefined' && typeof CustomEvent !== 'undefined') {
    window.dispatchEvent(new CustomEvent('gp3d:units-changed', { detail: { linearUnit: normalized } }));
  }
  return normalized;
}

export function millimetersPerUnit(unit = getLinearUnit()) {
  return unit === 'in' ? 25.4 : (unit === 'ft' ? 304.8 : 1.0);
}

export function millimetersToDisplay(value, unit = getLinearUnit()) {
  return Number(value) / millimetersPerUnit(unit);
}

export function displayToMillimeters(value, unit = getLinearUnit()) {
  return Number(value) * millimetersPerUnit(unit);
}

export function isMillimeterField(field) {
  const key = String(field?.key || '').toLowerCase();
  const label = String(field?.label || '');
  return key.endsWith('_mm') || /\(\s*mm\s*\)/i.test(label);
}

export function labelForDisplayUnit(label, unit = getLinearUnit()) {
  const suffix = unit === 'ft' ? 'ft' : unit === 'in' ? 'in' : 'mm';
  return String(label || '').replace(/\(\s*mm\s*\)/ig, `(${suffix})`);
}

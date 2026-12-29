/* Gear-hobbing synchronization calculator.
 * Calculates the generating ratio only; it does not emit machine motion code.
 */
export function calculateHobSynchronization(options = {}) {
  const gearTeeth = Math.round(Number(options.gearTeeth));
  const hobStarts = Math.round(Number(options.hobStarts));
  const hobRpm = Number(options.hobRpm);
  const direction = options.rotaryDirection;

  if (!Number.isFinite(gearTeeth) || gearTeeth < 6 || gearTeeth > 1000) {
    throw new Error('Gear tooth count must be between 6 and 1000.');
  }
  if (!Number.isFinite(hobStarts) || hobStarts < 1 || hobStarts > 12) {
    throw new Error('Hob starts must be between 1 and 12.');
  }
  if (!Number.isFinite(hobRpm) || hobRpm <= 0 || hobRpm > 30000) {
    throw new Error('Hob spindle speed must be between 1 and 30000 RPM.');
  }
  if (!['same', 'opposite'].includes(direction)) {
    throw new Error('Select the rotary direction explicitly for this machine setup.');
  }

  const ratio = hobStarts / gearTeeth;
  const magnitudeRpm = hobRpm * ratio;
  return {
    gearTeeth,
    hobStarts,
    hobRpm,
    ratio,
    signedWorkpieceRpm: direction === 'same' ? magnitudeRpm : -magnitudeRpm,
    workpieceRpm: magnitudeRpm,
    direction,
    formula: `workpiece RPM = hob RPM × hob starts ÷ gear teeth = ${hobRpm} × ${hobStarts} ÷ ${gearTeeth}`,
    warnings: [
      'Direction is an explicit setup choice; verify hob hand, spindle rotation, machine arrangement and controller axis sign.',
      'Helical gears require the appropriate synchronized axial feed and lead/helix compensation.',
      'A controller-specific synchronized multi-axis postprocessor and machine kinematic verification are still required.'
    ]
  };
}

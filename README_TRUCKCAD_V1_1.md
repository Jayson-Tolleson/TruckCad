# TruckCAD v1.1 features — included in the unified installer

This file records the v1.1 workspace and assembly-intake behavior. It is not a separate installation guide; use the single unified installer supplied at the root of the distribution.

## Included behavior

1. Reopening a `.truckcad` archive with a colliding project ID creates a uniquely named project and updates its extracted manifest before activation.
2. Opening the supplied starter project loads the latest completed reference drivetrain build into the existing GeoParametric3D viewport.
3. Multi-file viewport imports are submitted in one batch where the combined selection is within the batch threshold, recorded as one document operation and one undo snapshot.
4. TruckCAD source files can be assigned to a vehicle subsystem and an optional subassembly such as `HM290` or `Front`.
5. Project-open errors display the actual server response detail.

The integrated v1.2 update routes STEP inspection, optimization and the reference drivetrain build through the isolated CadQuery worker.

# TruckCAD E-Workbench — General Electrical Foundation v1

## Included

- Adds an Electrical ribbon group with source, wire, ground, parts, multimeter, EV pack and DC analysis actions.
- Takes over the existing Contextual Action Pane with a simulated DMM interface and engineering panels.
- Adds general-purpose electrical nodes, component records, wires and project-specific persistence.
- Adds a linear DC nodal solver for resistive networks and sources with series resistance.
- Adds simulated DC voltage and branch-current measurement. Unsupported modes are explicitly marked unavailable.
- Adds generic prismatic LFP/NMC/NCA/LTO pack sizing for S/P count, voltage envelope, capacity, energy and equivalent resistance.
- Adds BMS/HVIL state placeholders with contactors defaulting open.
- Adds CadQuery envelope geometry for prismatic cells and multi-cell modules, plus a STEP export script.
- Adds extensible component catalogs, wire families, connector families, protection families, part-record schema and schematic-symbol records.
- Adds automated tests for the circuit model, multimeter DC readings, prismatic pack arithmetic and STEP geometry.

## Deliberately not claimed as complete

- AC/three-phase/transient/nonlinear simulation.
- True RMS, waveform acquisition, oscilloscope, PWM, frequency and AC current measurement.
- Thermal-electrochemical battery simulation, aging, cell balancing algorithms, thermal runaway propagation, cooling design or crash/venting validation.
- Complete BMS logic, HV interlock supervision, precharge timing, contactor fault coordination or isolation monitoring.
- Automatic 3D harness routing, connector pin-level harness generation, 2D schematic editor, PCB design, manufacturing drawings and standards-compliance checks.
- Physical multimeter/probe or other live hardware connectivity.

The current interface exposes the intended domains/catalog while accurately identifying capabilities that are not yet implemented. Generic battery and wire defaults are not manufacturer approvals or certified design values.

## Compatibility

The existing GeoParametric3D viewport, TruckCAD manager, project archive format, CadQuery worker isolation, systemd unit, Nginx configuration and existing Python runtime are not intentionally rewritten by this source patch. The electrical model is stored inside the active `.truckcad` project under `electrical/electrical_model.json`; the standalone fallback is `instance/electrical_workbench.json`.

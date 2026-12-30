# GeoParametric3D Manufacturing Intelligence — Engineering Handoff

**Product:** GeoParametric3D + TruckCAD unified application  
**Scope:** CAD-to-CAM, G-code interpretation, virtual CNC, physical controller boundary and multi-axis manufacturing  
**Status:** Development foundation — NOT manufacturing-release qualified

## 1. Product intent

The manufacturing workspace is part of the unified GeoParametric3D application. It is not intended to become a separate disconnected CAD/CAM product.

The target workflow is:

1. Select a native CAD part or imported STEP solid in the CAD document.
2. Transfer the part identity, canonical units, placement and exact geometry reference to the CNC workspace.
3. Analyze the B-rep and identify machinable features, datums, tolerances, accessibility and setup requirements.
4. Define stock, fixture, machine travel, tool library and controller profile.
5. Plan machining operations and generate controller-aware toolpaths.
6. Simulate the machine and material removal, including tool holders, fixtures, travel and collisions.
7. Interpret and validate the final G-code using the exact target controller dialect and machine configuration.
8. Provide a setup sheet, tool list, operator checkpoints and verification report.
9. Permit physical machine integration only through a separate, machine-specific, validated control boundary.

The source CAD model is authoritative. Manufacturing calculations, tessellations, stock models and visualizations are derived representations and must never silently overwrite source B-rep geometry.

## 2. Existing repository baseline

The complete unified application tree includes the existing GeoParametric3D CAD/web application, TruckCAD workspace, reference drivetrain, electrical/component-library work, tests, installation scripts and deployment documentation.

Preserve the current project conventions:

- Application destination: `$HOME/GeoParametric3D`
- Existing web runtime: `$HOME/Jay/bin/python` unless the installed service explicitly documents another executable.
- CadQuery/OCP worker: isolated `$HOME/GeoParametric3D/.venv`; do not install CadQuery into the web runtime.
- Existing systemd unit and Nginx configuration are deployment boundaries and must not be rewritten by CNC work.
- Keep additive changes small, backup first, preserve unknown/user-owned runtime data, and do not perform broad rewrites of the CAD viewport or command manifest.
- Pocket is a known working CAD feature; preserve its behavior through all GUI, sketch, feature and manufacturing changes.

## 3. Current CNC workspace architecture

Primary files:

| File | Responsibility | Actual current boundary |
|---|---|---|
| `src/client/workspaces/cnc.html` | CNC simulator UI | Separate browser workspace |
| `src/client/workspaces/linuxcnc.html` | Program editor/export UI | Offline program review, not live LinuxCNC control |
| `assets/js/cnc-workspace.js` | CNC page controller | CAD selection bridge, G-code review and simulation UI |
| `assets/js/cnc-simulator.js` | Virtual machine and stock | Visual machine plus approximate height-field cutting |
| `assets/js/gcode-engine.js` | Existing G-code parser | Partial visualization parser, not a full RS274 interpreter |
| `assets/js/basic-cam.js` | Facing CAM | Rectangular-stock 2.5D raster demonstration |
| `assets/js/postprocessors.js` | LinuxCNC/GRBL text formatting | Header/footer formatting and limited warnings, not production-validated posts |
| `assets/js/session-bridge.js` | Cross-tab communication | Same-origin CAD/CNC/LINUXCNC session events |
| `assets/js/program-control.js` | Program events and tool metadata | Operator event presentation and checkpoint enrichment |
| `assets/js/webserial-monitor.js` | Browser serial monitor | Read-only GRBL-style status polling |
| `assets/js/gear-hobbing.js` | Hobbing ratio arithmetic | Generating ratio only; no machine-motion code |

The CAD-to-CNC bridge currently sends selected-part identity and a bounding box. The “Use selected part envelope” action sets a rectangular stock blank with machining allowance. It does not transfer or analyze the selected part's B-rep topology for toolpath generation.

## 4. Implemented CNC foundation in this development branch

### G-code review and simulation

The existing parser supports basic G0/G1 moves, XY-plane G2/G3 arcs, G20/G21 units, G90/G91 positioning modes, basic feed/spindle/coolant state, T tool words, several M codes and A-axis words. It computes approximate path extents, estimated time and configured linear/rotary travel checks.

The simulator displays rapid and cutting paths, virtual tool selection, chips, spindle indicators and approximate material removal. Its current stock model is a 2.5D height field. It is not arbitrary 3D stock, exact swept-volume simulation or B-rep boolean machining.

### Operator and tool events

The development branch adds enrichment for:

- `Tn M6`: explicit operator tool-change checkpoint.
- `M0`: unconditional program stop checkpoint.
- `M1`: optional stop checkpoint, with an enable/disable setting.
- `M60`: pallet/fixture change checkpoint.
- Tool labels can be read from comments such as `(T1 - 6 mm Flat End Mill)`.

The simulator pauses at the event boundary and requires operator acknowledgement before resuming the virtual simulation. Tool length is deliberately not inferred from the tool number; the correct H register must come from the machine/tool setup.

### Web Serial

The added browser serial monitor connects only when the user explicitly chooses a serial port. It polls GRBL-style status reports using the real-time `?` query and reports controller state, coordinates, feed and spindle telemetry. It does not transmit G-code, jog, home, reset, start the spindle or enable motion.

Web Serial is not universally available. Firefox on Linux may report the API unavailable. A local Machine Bridge/service with an authenticated localhost WebSocket is the planned compatibility path; that bridge is not yet implemented.

### Fourth axis and gear hobbing

The parser can represent A-axis coordinates and the CNC view can show a rotary attachment. The hobbing helper calculates:

`workpiece RPM = hob RPM × number of hob starts ÷ gear tooth count`

The operator must explicitly choose the direction sign. This calculation is not a machine kinematic model, not synchronized interpolation and not a postprocessor.

Machine orientation, axis mapping, gear hand, hob lead angle, swivel angle, helix feed, center distance, phase, backlash, encoder coupling, feed coordination and controller-specific synchronized motion remain to be engineered. Do not infer a direction or motion sequence from the ratio alone.

## 5. Known limitations — do not misrepresent as manufacturing quality

The current implementation is a development/simulation foundation. In particular:

- G54–G59 offsets are identified but not applied to the plotted program.
- G43/tool length offsets and G41/G42 cutter compensation are not applied.
- G53/G28/G30 machine-coordinate and return behavior is not fully simulated.
- Canned drilling, tapping and boring cycles are recognized/flagged rather than correctly expanded and simulated.
- Only XY-plane arcs are simulated; other arc planes require proper implementation.
- LinuxCNC parameter expressions, subroutines, loops, conditionals, remaps and custom M-codes are not interpreted as a full RS274NGC program.
- The current parser does not fully model controller modal groups, error semantics, modal conflicts, tool tables or all dialect differences.
- Program time is an approximation, not a machine-accurate cycle estimate.
- Travel checks are not yet a full machine kinematic or collision proof.
- Tool holders, gauge lengths, fixtures, clamps, machine enclosure, rotary geometry and workpiece setups are not fully represented in collision checking.
- The height-field stock model cannot reliably represent arbitrary 3D machining, undercuts, side milling, turning or true 4/5-axis stock removal.
- Facing CAM is a rectangular stock demonstration. No general B-rep feature recognition or production CAM strategy engine is connected.
- Postprocessors are not proven against controller simulators or physical machines.
- The browser serial monitor is read-only and primarily GRBL-status oriented. It is not a production machine sender.

A warning-free display does not mean that a program is safe or ready to execute.

## 6. Next engineering sequence

### Phase A — full interpreter foundation

Implement a versioned, dialect-aware intermediate representation and modal state machine. Cover units, planes, distance mode, arc-center mode, feed modes, work coordinate systems, local offsets, machine coordinates, tool changes, length/radius compensation, canned cycles, drilling/tapping cycles, dwell, spindle/coolant, program stops, pallet events, subprograms, expressions and controller-specific extensions.

Keep parsing distinct from execution/simulation. Unsupported or ambiguous constructs must produce a blocking diagnostic rather than an invented path. Test with published LinuxCNC and GRBL examples plus controlled golden programs.

### Phase B — B-rep geometry intelligence

Use the native OCP/OpenCASCADE B-rep as the geometric source of truth. Build a topology/feature graph with stable source-face and source-edge references. Classify planar, cylindrical, conical, spherical and freeform surfaces. Recognize through/blind holes, counterbores, countersinks, pockets, slots, bosses, bores, threads when metadata/topology supports them, outer profiles and datum candidates.

Every inferred feature must include confidence, source topology references, axis, location, dimensions, depth, access direction and limitations. Do not claim a thread form or tolerance from tessellation alone. Distinguish confirmed model metadata from inferred geometry.

### Phase C — process planning and tool library

Define material, blank, workholding, machine configuration, tool assemblies and operation intent. Tool data includes cutter geometry, flute count, reach, holder and gauge length, material/coating, allowable engagement, cutting speed, chip load, ramp/plunge capability, machine spindle/feed constraints and source provenance.

Select operations based on feature accessibility, stock state, tool reach, rigidity and setup count. Generate roughing, finishing, drilling, boring, tapping, thread milling, chamfering, facing, contouring and later turning / rotary operations. Preserve a human-editable process plan.

### Phase D — CAM and verification

Use actual geometry and a stock model. Start with robust 2.5D operations and exact analytic boundaries, then add 3D and rotary strategies. Validate cutter contact, engagement, stepdown, stepover, rest material, lead-in/out, linking, retracts and machine travel.

Build a machine assembly/kinematic model with axis limits, orientation, rotary pivot, tool-change position, fixture and holder geometry. Perform continuous swept-volume / collision checks and stock comparison. Show gouges, uncut stock, fixture collisions, holder collisions, overtravel and unresolved areas.

### Phase E — controller-specific posts and physical bridge

Treat LinuxCNC, GRBL/grblHAL and other controllers as separate dialect/profile targets. Posts must map work offsets, tool tables, compensation, canned cycles, rotary axes, spindle/coolant, operator stops and safe start/end sequences to verified controller capabilities.

For physical connectivity, use a local Machine Bridge on the workstation where the controller's USB/serial/Ethernet connection exists. Require explicit machine profile, firmware/version, baud/network settings, axis mapping, units, soft limits, homing state, tool table, work offsets, emergency-stop chain and operator enable. Browser telemetry must never be mistaken for a safety-rated control channel.

## 7. Manufacturing release gates

No program should be labelled ready for physical machining until all applicable gates pass:

1. Source geometry and units verified; model validity checked.
2. Stock, fixture, work coordinate system and setup datums documented.
3. Tool assemblies and offsets verified against the actual tool table.
4. Every G-code block interpreted or explicitly rejected; no silent approximations.
5. Controller dialect and firmware target are known and the post matches them.
6. Toolpath limits, axis kinematics and rotary direction verified.
7. Tool, holder, workpiece, fixture and machine collisions checked.
8. Remaining stock and gouge checks pass at specified tolerance.
9. Controller simulation/backplot agrees with the independent interpretation.
10. Setup sheet, tool list and operator checkpoints reviewed.
11. Machine-specific dry run / prove-out is completed by a qualified operator with appropriate safeguards.

Physical E-stop and machine safety interlocks remain independent of browser software. Never treat a web app, visual simulation or ordinary serial status link as a safety device.

## 8. Engineering discipline for subsequent work

- Work on isolated branches and submit focused pull requests.
- Read current source before changing it; patch exact functions rather than regenerating whole files.
- Back up all user-modified files before overlay.
- Add unit tests and representative golden files alongside each interpreter/CAM capability.
- Validate browser startup and critical CAD workflows after every integration.
- Preserve Pocket and existing sketch/assembly workflows.
- Clearly label supported, approximated, unsupported and blocking behaviors in both code and UI.
- Never claim a milestone passed until its tests were actually run and results recorded.

This handoff preserves the manufacturing intent and known gaps for future development. It is an engineering roadmap, not a claim of CNC certification or production readiness.

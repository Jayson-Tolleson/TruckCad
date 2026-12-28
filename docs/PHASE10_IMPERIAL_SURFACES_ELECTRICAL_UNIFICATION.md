# Phase 10 update — Imperial defaults, edge surfaces, and toolbar unification

This is a conservative update built from the Phase 10-based Pocket topology repair. It deliberately does not adopt the later double-click marquee gesture. The established Shift+drag selection, Phase 10 sketch two-stage commit, Ctrl+C/Ctrl+V feature duplication, seam-aware Pocket rim selection, and confirmed Pocket workflow remain in the source baseline.

## Contextual Action Pane scrolling

The Contextual Pane Host keeps its Tool Operations header/status bar outside the scroll region. The active workbench surface is now a flex child with `min-height: 0`, `flex: 1 1 auto`, and vertical overflow. This allows a long tool form or execution transcript to scroll inside the pane without moving the host header or expanding the right drawer past its available height.

## Ruled Surface and edge-driven Loft

`FEATURE_RULED_SURFACE` is registered as an Edge-selection command. `FEATURE_LOFT` supports both existing sketch-section lofts and a viewport edge-section path:

- A single closed circular edge is accepted as a closed ring.
- A selected set of connected coplanar edges that closes into one ring becomes a filled face.
- Two or more compatible selected edges can be used as open section wires for a ruled surface or loft surface.
- The edge-based Loft path and Ruled Surface path require all selected edges to come from one source body.
- A solid edge loft is only accepted when every selected section is a closed wire. Open edge sections create a surface, not a falsely reported solid.

The generated surface/face is tessellated for display and its exact OCP shape is retained in `_part_occ_shapes`, with a feature-history node on the generated document part. The Python Execution Transcript records the construction operation.

## Imperial-first display preferences

The first-run linear display preference is inches (`in`). New-document unit selection defaults to inches, and the Fastener tool defaults to Imperial ANSI/SAE with `1/2-13` selected and imperial sizes listed first. The Properties inspector also defaults to inches.

The geometry/document kernel remains canonical millimetres. Action Pane values whose schema key ends in `_mm` or whose label declares `(mm)` are displayed in the selected unit and converted back to mm before reaching the server. Stored coordinates, OCC dimensions, STEP geometry, and internal feature parameters are not converted to inches.

## Assembly toolbar appearance

Assembly overlay and joint buttons now use the same `tool-btn` class, Lucide icon slot, and `tool-text` label structure as the surrounding ribbon controls. Existing `data-role` and `data-joint` attributes are retained for the AssemblyOverlayController. Icons are re-rendered after the assembly controls are docked into the Assembly ribbon group.

## Unified Electrical toolbar

Electrical, Wiring & Electrical, and PCB categories are consolidated into a single Electrical ribbon group. This is enforced at render time, so a future manifest that places related commands on different ribbon rows still produces one Electrical group. The Electrical Workbench's Source, Ground, Parts, Multimeter, EV Pack, Analyze, Breadboard, and PCB Lab controls are appended to that group. The canonical `WIRE_ROUTE` command remains present and is labelled **Wire Routing**.

## Validation

The source update is checked with:

- Python `unittest` suite, including exact OCP geometry tests for two-edge ruled surfaces, three-edge lofts, three-edge closed rings, and four-edge closed rings.
- Frontend workflow source checks, including the unchanged Shift+drag selection, Phase 10 sketch commit, and Ctrl+C/Ctrl+V feature copy/paste paths.
- Contextual Pane Host scroll layout assertions.
- Electrical category consolidation and Wire Routing manifest assertions.
- Assembly button structure and Lucide docking assertions.
- Imperial-first defaults and unit conversion tests.
- Python compilation and distribution validation.

These are build-environment checks. They do not replace verification of the live Quart endpoint, current VM package environment, or actual browser interactions on the user's server.

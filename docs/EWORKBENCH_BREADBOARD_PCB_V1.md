# E-Workbench: Breadboard + PCB Workbench V1

This change advances the existing Electrical workbench without replacing the
working multimeter panel or the electrical API.

## Visible UI

- Adds **Breadboard** and **PCB** buttons to the Electrical group in the top
  ribbon.
- Opens both graphical workspaces in a full-width panel below the ribbon.
- Keeps the multimeter and the existing electrical tools in the contextual
  action pane.
- Moves the Assembly/Joint toolbar into ribbon row 1 and preserves the same
  DOM element when `ToolbarUI` re-renders or falls back to its local toolbar.

## Breadboard V1

- Graphical 30-column solderless breadboard with A-E / F-J terminal strips and
  top/bottom positive and ground rails.
- Hole-to-hole jumper connections.
- Two-terminal LED, resistor and pushbutton placement.
- DIP placement for 74HC00, 74HC02, 74HC04, 74HC08, 74HC32, 74HC86, 74HC161
  and NE555 packages.
- Digital truth-table evaluation for the supported 74HC gate families, with
  5 V / GND rail checks and LED state derived from connected nets.
- A pre-wired 74HC161 counter example with a pushbutton clock and a simulated
  four-bit integer display. The display updates from the counter's connected
  Q0-Q3 nets and rolls over after sixteen counts.
- Breadboard draft is saved in browser local storage.

## PCB V1

- Board size, substrate thickness, copper-weight target, trace-width minimum
  and clearance target controls.
- Local generic footprint search/selection for resistor, capacitor, inductor,
  LED, diode, SOT-23, SOIC, DIP, terminal-block and USB-C footprint families.
- Click-to-place footprint instances, pad selection, straight pad-to-pad
  copper segments, through vias, and a basic outline/trace/pad check.
- RS-274X Gerber output for top copper, board outline and top solder mask;
  Excellon plated-hole drill output; BOM, placement file and fabrication notes.
- Gerber import for common circular-aperture flashes and straight draw
  segments. Unsupported aperture shapes, arcs and regions are reported where
  detected; the imported artwork is a visual overlay and does not recreate the
  original schematic or netlist.
- PCB draft is saved in browser local storage.

## Shared catalog foundation

The Electrical API component catalog now includes semiconductors, digital
logic, common digital IC families, displays and PCB record types. The PCB UI
contains generic local footprints and links to supplier catalogs. Supplier
API synchronization, live price/stock, exact manufacturer-verified symbols,
land patterns and 3D bodies are not enabled in this version. Do not treat a
generic footprint as a verified manufacturer's land pattern.

## Deliberate limitations

This is a first working UI/prototyping milestone, not a full PCB CAD release.

- Breadboard nets, the server Electrical model, and PCB nets/traces are not yet
  one shared project-authoritative connectivity graph.
- The counter/LCD model is a simplified digital demonstration, not a full
  HD44780 command/data controller or a timing-accurate 74HC161 electrical model.
- Analog SPICE, NE555 oscillation, transistor-level models, true timing,
  propagation delays and electrical power/current calculation are not part of
  the breadboard simulator yet.
- PCB routing is manual. The Auto-route control explicitly reports that a
  netlist-aware, obstacle-avoiding autorouter is not implemented yet.
- PCB editing currently exports one top-copper layer, top solder mask and
  outline. Multi-layer stackup generation, bottom copper, impedance/differential
  pair constraints, thermal/current analysis and full manufacturer DRC are not
  implemented.
- Gerber import does not reconstruct schematic symbols, footprints, BOM or
  electrical nets. Complex macros, arcs, regions and drill-to-pad reconstruction
  require additional work.
- Gerbers and drill files are starter fabrication artifacts. Verify the design
  in a production PCB tool and against the chosen fabricator's current rules
  before ordering boards.
- Browser-local drafts are not yet synchronized into `.truckcad` project files.

## Verification

Run:

```bash
node scripts/test_frontend_workbenches.mjs
python scripts/verify_distribution.py
python -m unittest discover -s tests -v
```

# TruckCAD E-Workbench — install and engineering notes

This release extends the uploaded TruckCAD/GeoParametric3D source tree. It is an initial general-electrical foundation with automotive, EV, residential, industrial, renewable-energy and power-electronics catalog domains.

## Install on the existing GeoParametric3D host

1. Extract the release ZIP into a staging directory, not into `~/GeoParametric3D`.
2. Run as the normal application owner (`jayson_tolleson`), never with `sudo`:

   ```bash
   cd ~/staging/TruckCad-main
   bash scripts/install.sh
   ```

3. The installer uses its existing guarded backup/overlay workflow. It targets `~/GeoParametric3D`, retains the existing `~/Jay/bin/python` web runtime, uses `~/GeoParametric3D/.venv/bin/python` for CadQuery, and does not rewrite Nginx or systemd configuration.
4. Review the printed checks. Restart the existing service only when ready:

   ```bash
   sudo systemctl restart geoparametric3d.service
   sudo systemctl --no-pager --full status geoparametric3d.service
   ```

## Use

Open the GeoParametric3D CAD page. The new **Electrical** ribbon group appears beside the existing toolbar groups. The Contextual Action Pane becomes the E-Workbench interface when an electrical tool is selected.

Suggested first DC test:

1. Electrical → Source.
2. Create a node named `Battery +`.
3. Select that node and add a 12 V DC supply referenced to `GND`.
4. Electrical → Wire; connect `Battery +` to a new `Load +` node (create the node in the source panel first).
5. Add a 12 Ω resistive load from `Load +` to `GND`.
6. Electrical → Analyze; run linear DC analysis.
7. Electrical → Multimeter; choose `V DC`, select `Battery +` and `GND`, then Measure. For current, run analysis and select a solved branch in `A DC` mode.

The model is saved inside the active `.truckcad` project at `electrical/electrical_model.json`, so the electrical network travels with the project archive.

## EV prismatic pack example

The EV Pack panel creates a generic LFP/NMC/NCA/LTO pack model. For example, 16S2P LFP using 105 Ah generic cells calculates 51.2 V nominal, 210 Ah and 10.752 kWh nominal. These are template calculations only; exact manufacturer cell data must be entered before engineering use.

Generate a generic four-cell CAD envelope in the isolated CadQuery environment:

```bash
cd ~/GeoParametric3D
.venv/bin/python scripts/build_prismatic_module.py \
  --output deliverables/Prismatic_Module_4S_Envelope.step \
  --count 4 --width-mm 174 --depth-mm 54 --height-mm 207 --gap-mm 3
```

The included STEP is an envelope illustration, not a verified commercial cell design.

## Verification

```bash
cd ~/GeoParametric3D
GP3D_WEB_PYTHON="$HOME/Jay/bin/python" ./scripts/check_runtime.sh
./scripts/check_cad_worker.sh
./.venv/bin/python -m unittest discover -s tests -v
node --check src/client/js/electrical_workbench.js
```

## Important scope boundary

The implemented solver is linear DC nodal analysis. AC/three-phase/transient simulation, true RMS and waveform acquisition, frequency/PWM, thermal/electrochemical battery simulation, full BMS control algorithms, connector-pin harness routing, 2D schematic editing, and live physical meter I/O are not yet implemented. Unsupported meter modes display unavailable rather than simulated guesses. Generic wire and cell parameters are not code-compliant ampacity or manufacturer-approved cell specifications.

# E-Workbench Breadboard / PCB / Assembly Patch V1 — Install

This is a narrow overlay for an existing GeoParametric3D + TruckCAD source tree.
It is not the unified installer and does not modify Nginx or the systemd unit.

## Before applying

Run as the normal `jayson_tolleson` account, not root. On the VM:

```bash
cd ~
tar -czf "GeoParametric3D_pre_EWorkbench_Breadboard_PCB_$(date +%Y%m%d_%H%M%S).tar.gz" \
  --exclude='GeoParametric3D/.venv' \
  --exclude='GeoParametric3D/venv' \
  --exclude='GeoParametric3D/instance' \
  --exclude='GeoParametric3D/.git' \
  --exclude='GeoParametric3D/**/__pycache__' \
  GeoParametric3D
```

Copy `GeoParametric3D_EWorkbench_Breadboard_PCB_Assembly_patch.zip` to the VM home
folder, then apply it from the existing project root:

```bash
cd ~/GeoParametric3D
unzip -o ~/GeoParametric3D_EWorkbench_Breadboard_PCB_Assembly_patch.zip -d .
```

## Verify

```bash
node --check src/client/js/electrical_workbench.js
node --check src/client/js/breadboard_lab.js
node --check src/client/js/pcb_workbench.js
node --check src/client/js/toolbar_ui.js
node scripts/test_frontend_workbenches.mjs
python3 scripts/verify_distribution.py
python3 -m unittest discover -s tests -v
```

After checks pass, restart the existing service so the updated Python component
catalog is loaded:

```bash
sudo systemctl restart geoparametric3d.service
sudo systemctl --no-pager --full status geoparametric3d.service
```

Then hard-refresh `https://lftr.biz/cad/` with Ctrl+Shift+R. The Electrical group
should contain Breadboard and PCB / Gerber. Assembly should be in the top ribbon.
The Multimeter continues to open in the contextual action pane.

## Rollback

Use the timestamped tarball made before applying the patch to restore the source
files. Do not restore Nginx or systemd configuration; this patch does not alter
those files.

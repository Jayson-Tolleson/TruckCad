# GeoParametric3D GUI Unification — Phase 1

## Scope

This copy introduces a single-owner Contextual Pane Host and migrates the CAD Action Pane and Electrical Workbench to separate persistent view leases.

## What changed

- Added `src/client/js/contextual_pane_host.js`.
- The host is now the only code that owns the outer `#action-pane-container` shell.
- CAD tools render inside the `cad` view lease.
- Electrical tools, including the Advanced Digital Multimeter, render inside the `electrical` view lease.
- Switching between CAD and Electrical activates one view without destroying the inactive view's content or event handlers.
- The host provides a consistent Tool Operations header, contextual label, and state indicator.
- CAD form control lookups are scoped to the CAD view rather than the whole document.
- Global CAD selection updates do not steal the pane from an active Electrical view.
- The legacy direct-container constructor path remains available for compatibility with any un-migrated integration.

## Deliberate non-goals for this phase

This is infrastructure work, not the complete command-system revamp. It does not yet:

- Change feature geometry algorithms or claim that previously incomplete feature commands now work.
- Implement viewport-first selection modes for Extrude, Fillet, Chamfer, Hole, Loft, or Sweep.
- Add a shared transient ghost-geometry engine.
- Change electrical solver capability or connect physical USB/serial instruments.
- Migrate the Breadboard and PCB full-workspace surfaces into the pane; they remain dedicated workspaces, while their launcher/context still uses the unified host.

## Verification

Run:

```bash
node scripts/test_contextual_pane_host.mjs
node scripts/test_frontend_workbenches.mjs
python -m unittest discover -s tests -v
```

The host test verifies exclusive view ownership, switching, state retention, status propagation, and deactivation. Frontend workbench and Python tests cover existing behavior; they are regression checks, not proof of all CAD commands.

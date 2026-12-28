# GUI Unification — Phase 9: Restore the Original Two-Stage Sketch Workflow

## Required interaction

The intended workflow has two user stages:

1. **New Sketch** — the toolbar command opens the plane chooser. Choosing a support plane enters drawing mode immediately. If a Draft Plane or planar face is already selected, the sketch can enter drawing mode automatically.
2. **Commit Operation** — after drawing, the Action Pane button hardens the existing provisional sketch and Draft Object DAG nodes, hides the dedicated support plane, and exits sketch mode.

The Action Pane button retains the literal label **Commit Operation**. It is never repurposed as a plane-setup action or renamed to **Commit Sketch**.

## Changes

- Selecting a support-plane option now calls the plane activation function during the New Sketch stage.
- A preselected Draft Plane/datum plane (or planar face) is used automatically when the New Sketch dialog opens.
- The pane's Commit Operation button is disabled until a valid support plane has entered drawing mode.
- Attaching the plane enables Commit Operation and locks the support-plane selector for the active session.
- The pane commit handler now only calls `__gp3dCommitSketchSession()` for an active session. It never calls `__gp3dActivateSketchPlane()` and never returns a setup/continue stage.
- Commit errors remain retryable; provisional DAG objects are preserved for another attempt. Cancel continues to roll back the provisional session.
- The separate sketch HUD commit control remains a compatibility path to the same commit function.

## Verification

Run from the project root:

```bash
python3 scripts/verify_distribution.py
for f in scripts/test_*.mjs; do node "$f" || exit 1; done
python3 -m compileall -q src tests scripts
python3 -m unittest discover -s tests -v
```

The targeted regression test checks that plane selection enables drawing, the original Commit Operation label is preserved, and the pane's final commit path calls the active sketch hardening function only.

## Deployment boundary

Build-container source checks and unit tests do not replace the final browser/Quart endpoint test on the target VM. The installer continues to deploy into the existing `~/GeoParametric3D` directory and leaves systemd/Nginx configuration unchanged.

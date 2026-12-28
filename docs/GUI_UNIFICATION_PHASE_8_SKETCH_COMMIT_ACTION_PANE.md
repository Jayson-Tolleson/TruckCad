> **Superseded by Phase 9.** Phase 8 used the Action Pane Commit button for a plane-setup stage and renamed it to “Commit Sketch.” Phase 9 restores the intended interaction: New Sketch / plane selection enters drawing mode; the Action Pane button remains “Commit Operation” and performs only the final harden/commit. See `GUI_UNIFICATION_PHASE_9_SKETCH_TWO_STAGE_COMMIT.md`.

# GUI Unification — Phase 8: New Sketch Action Pane Commit Wiring

## Reported issue

The New Sketch plane dialog appeared in the Contextual Action Pane and live provisional Draft Objects were being added to the DAG. The main pane's **Commit Operation** button did not finalize the sketch; Cancel still rolled back the provisional DAG work.

## Root cause

`ActionPaneUI.mountToolForm()` always called the active tool's `onExecute` callback. For `SKETCH_NEW`, that callback always called `__gp3dActivateSketchPlane()`. After the plane was already active, pressing the same button attempted to activate a second sketch session and returned the "Commit or Cancel the active sketch" error. The actual `SKETCH_COMMIT` request was wired only to the separate sketch HUD's **Commit Sketch** button.

## Changes

- `SKETCH_NEW` is now an explicit two-stage Action Pane command.
  - First press establishes the support plane and returns `{status: "continue", buttonLabel: "Commit Sketch"}`.
  - Subsequent press detects the active sketch session and calls `__gp3dCommitSketchSession()`.
- Action Pane commit handling understands `status: "continue"`, keeping the button enabled while changing its label for the next stage.
- The original button label is captured dynamically so commit failures remain retryable with the correct stage label.
- `ActionPaneUI.setCommitButtonLabel()` and `markCommitComplete()` provide narrow lifecycle hooks for contextual commands.
- Sketch commit now returns structured `{status: "success"}` / `{status: "error"}` objects to the shared Action Pane button.
- The sketch HUD's Commit Sketch button uses the same commit function and marks the main Action Pane button complete on success.
- The live Draft DAG sync and Cancel rollback paths are unchanged.

## Verification

Run:

```bash
python -m unittest discover -s tests -v
for f in scripts/test_*.mjs; do node "$f" || exit 1; done
python scripts/verify_distribution.py
python -m py_compile src/core/sketch_ops.py src/server/app.py
```

The verification includes a targeted staged-commit test asserting that the Action Pane routes to the active session's real `SKETCH_COMMIT` function rather than reactivating the plane.

## Deployment boundary

The source and regression tests are validated in the build container. The user's live Quart endpoint and browser click path still require verification on the target VM.

# GUI Unification Phase 6 — Extrude Commit Lifecycle Repair

## Reported symptom

The sketch canvas could now create geometry and Finish Sketch could persist the sketch, but selecting a Draft Object and committing Extrude from the Contextual Action Pane did not reliably create/select a solid feature. Users could cancel the panel, while Commit Operation appeared to do nothing or failed without a useful result.

## Root causes found

1. `FEATURE_EXTRUDE` was missing from the `ToolbarUI.onActionExecuted(tool, null)` activation routing. The manifest correctly classified Extrude as an Action Pane command, but the null/activation pass had no Extrude branch to mount its parameter form and explain the expected sketch/Draft Object selection.
2. The response routing had no dedicated `FEATURE_EXTRUDE` success or error branch. The server could return the updated document and newly created solid part, but the client did not call `syncRenderRegistryFromDoc()` for that command. This left the viewport and Feature History & DAG stale, making a successful backend commit look like a failed operation.
3. `ActionPaneUI` invoked the asynchronous `onExecute()` callback without awaiting it. The Commit button had no in-flight state, no protection against double submission for non-primitive features, and no reliable way to remain retryable after validation or server errors.
4. The Action Pane execution callback did not return the `ToolbarUI.executeAction()` response, so the Commit button could not distinguish a committed operation from validation rejection or a failed API request.

## Repairs

### Extrude activation and profile routing

- Added the missing `FEATURE_EXTRUDE` activation route.
- The Action Pane now mounts the Extrude form when the toolbar button is activated.
- If one or more Draft Objects are selected in the DAG, the form identifies the selected profiles and their parent sketch.
- Multi-selection across more than one sketch is rejected before dispatch.
- If no Draft Object is selected but a parametric sketch is active, the existing compatibility behavior uses all closed profiles in that sketch.
- Existing solid/face extrusion behavior remains available when the selected target is a solid body.

### Commit response handling

- Extrude errors are rendered in the Contextual Action Pane and leave the command form available for correction/retry.
- Successful responses refresh the authoritative document, render registry and Feature History & DAG.
- The newly created result part is selected, its properties are refreshed, and the Python / Execution Transcript is displayed.
- The result part receives its `FEATURE_EXTRUDE` FeatureNode through the existing server-side feature transaction; the source sketch and its Draft Objects remain intact.

### Reliable Action Pane commit button

- The Commit button now awaits the asynchronous command callback.
- It changes to `Committing…` while the request is in flight and guards against duplicate clicks.
- A successful document/feature response changes the button to `Committed`.
- Validation failures and API errors restore `Commit Operation` so the user can correct parameters or selection and retry.
- Exceptions are shown in the pane instead of becoming unhandled promise rejections.
- Cancel remains a separate action and is not used as a substitute for commit handling.

## Verification

Run from the project root:

```bash
for f in scripts/test_*.mjs; do node "$f" || exit 1; done
python -m unittest discover -s tests -v
python scripts/verify_distribution.py
```

The feature command source test now verifies Extrude activation, Draft Object selection routing, error/result handling, API result return, Action Pane in-flight state and server DAG feature registration. The existing geometry regression confirms that selecting a circle from a sketch containing both a circle and rectangle extrudes only the circle.

## Deployment boundary

This is a source-level and geometry-worker-tested repair. The build container does not include the application's Quart web runtime, so the live ASGI endpoint has not been exercised here. Install on the VM and verify the HTTP route and workstation flow.

Install into the existing application directory as the normal application owner (not with `sudo`):

```bash
bash scripts/install.sh "$HOME/GeoParametric3D"
```

The existing destination, systemd unit, Nginx configuration and runtime separation are preserved.

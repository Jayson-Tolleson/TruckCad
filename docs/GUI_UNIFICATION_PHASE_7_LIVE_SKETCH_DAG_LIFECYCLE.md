# GUI Unification — Phase 7: Live Sketch Draft Objects in the Feature DAG

## Goal

A sketch is now a document-backed editing session. Each completed drawing gesture is synchronized to the authoritative CAD document and appears immediately in Feature History & DAG as a provisional Draft Object. Finish/Commit hardens the existing nodes; Cancel removes the complete provisional session.

## Lifecycle

### While drawing

1. Starting a sketch creates a client session ID and records its support-plane basis.
2. Completing a drawing gesture (click-drag, second click, polygon close, polyline finish, Enter/right-click completion, Trim, or Offset) queues a `SKETCH_DRAFT_SYNC` request.
3. The browser serializes requests through a Promise queue so older entity snapshots cannot overtake newer snapshots.
4. The server validates the entity list and plane basis, then calls `sync_sketch_session_to_document()`.
5. The document contains one hidden `Sketch In Progress` part and one `DRAFT_*` feature node per drawn entity. Draft nodes carry `provisional: true` and the source UV entity/plane metadata.
6. `AssemblyTreeUI` displays the session as `SKETCH_SESSION` and its children as `DRAFT_PREVIEW` with pending styling. The canvas remains the visible drawing surface; the hidden part mesh is not rendered twice.

Existing Draft Object IDs remain stable when additional entities are appended within the same session. The session updates the parent sketch part rather than creating a new sketch part after each gesture.

### Commit / Finish Sketch

1. The client waits for queued synchronization and sends the final complete entity list using `SKETCH_COMMIT` with the session ID.
2. The server reconciles the final entity list against the same session part.
3. `finalize_sketch_session()` changes the sketch status to `COMMITTED`, sets all existing Draft nodes to `provisional: false`, and makes the sketch geometry visible.
4. If the support is a dedicated Draft/Datum Plane, that plane is hidden. A model face used as a support is never hidden.
5. The server verifies that the serialized DAG contains every Draft Object and that none remain provisional before reporting success.
6. The original session undo baseline is committed as one document-history entry. The client refreshes the document/DAG and leaves sketch mode.

The final operation hardens the same Draft Object IDs; it does not replace them with duplicate nodes.

### Cancel / Escape

1. The client waits for in-flight sync requests.
2. It sends `SKETCH_DRAFT_CANCEL`.
3. `cancel_sketch_session()` deletes the provisional sketch part, which removes all of its child Draft nodes from the document DAG.
4. The document/DAG refreshes, then the local sketch overlay and session state are cleared.

If server-side cancellation fails, the client deliberately stays in sketch mode and reports that Cancel can be retried. This avoids silently leaving orphaned provisional Draft Objects in the authoritative document.

### Clear

Clear sends an empty entity snapshot. The server removes the current provisional sketch part and all child nodes but retains the session's original undo baseline, allowing the user to continue drawing in the same sketch session.

## Commands and modules

- `SKETCH_DRAFT_SYNC`: upsert provisional sketch geometry and its Draft DAG children.
- `SKETCH_COMMIT`: reconcile and harden the session, reveal sketch geometry, and hide a dedicated support plane.
- `SKETCH_DRAFT_CANCEL`: delete the provisional sketch session.
- `src/core/sketch_ops.py`: validation, per-entity Draft registration, session upsert, finalize and cancel operations.
- `src/server/app.py`: command routes and single-entry undo integration.
- `src/client/index.html`: drawing gesture synchronization, ordered request queue, Commit and Cancel behavior.
- `src/client/js/assembly_tree.js`: pending sketch/Draft node presentation and non-feature-selectable provisional state.

## Verification

Run from the project root:

```bash
python -m unittest discover -s tests -v
for f in scripts/test_*.mjs; do node "$f" || exit 1; done
python scripts/verify_distribution.py
python -m py_compile src/core/sketch_ops.py src/server/app.py
```

The build validation also checks the three inline JavaScript blocks in `src/client/index.html` with `node --check`.

## Expected user workflow

1. Create/select a Draft Plane or select a planar model face.
2. Start New Sketch.
3. Draw a circle. After completing the circle, a pending `Circle 1` Draft Object appears under `Sketch In Progress` in the DAG.
4. Draw a rectangle. A second pending Draft Object appears under the same sketch.
5. Commit Sketch. The pending labels/states clear, the sketch curves become visible in the viewport, and the dedicated Draft Plane is hidden.
6. Select the committed circle Draft Object and use Extrude, or use the closed profile as a Pocket source.
7. Alternatively, Cancel/Escape removes the provisional sketch and all its DAG children.

## Deployment boundary

This phase was validated with unit tests, frontend source/workflow checks, distribution checks and JavaScript syntax checks. The Quart HTTP endpoints and browser WebSocket rendering still require verification on the target VM after installation.

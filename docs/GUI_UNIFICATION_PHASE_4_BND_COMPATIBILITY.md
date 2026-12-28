# GUI Unification Phase 4 — OpenCASCADE Bnd_Box Compatibility

## Symptom

The feature pane reported an OCP binding conversion error resembling:

```text
Unable to convert function return value to a Python type!
The signature was (self: OCP.OCP.Bnd.Bnd_Box) -> Bnd_Box::Limits
```

The feature executor creates or modifies the B-Rep, then computes dimensions/volume/area for the document and viewport. The dimension calculation called `Bnd_Box.Get()`. On affected OCP builds, pybind cannot convert the C++ `Bnd_Box::Limits` return value, so a valid feature result was rejected before it could be committed to the document.

## Repair

- Added `src/core/occ_compat.py` with a shared `bnd_box_limits()` helper.
- Read limits through `Bnd_Box.CornerMin()` and `Bnd_Box.CornerMax()` (ordinary `gp_Pnt` wrappers); do not call `Bnd_Box.Get()`.
- Updated common feature metrics, through-all Hole, sketch Pocket, and STEP/import bounding-box extraction to use corner accessors.
- Added guards for void, non-finite, and inverted bounds.
- Added a regression test whose fake box deliberately raises if `.Get()` is called.

## Affected workflows

Fillet, Chamfer, Shell, Hole, Pocket, feature result metrics, and import bounding-box extraction. Extrude was not intentionally changed except that its sketch-generated shapes also use the shared result metrics path.

## Scope

This is a focused binding-compatibility repair. It does not change the feature algorithms, selection modes, or CAD document schema.

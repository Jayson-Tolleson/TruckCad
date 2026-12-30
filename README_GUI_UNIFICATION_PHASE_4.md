# GeoParametric3D — GUI Unification Phase 4

This release fixes an OpenCASCADE Python binding compatibility issue affecting feature commit/result metrics.

The application no longer calls `Bnd_Box.Get()` to extract limits. It uses `CornerMin()` / `CornerMax()` through a shared helper, avoiding the affected `Bnd_Box::Limits` pybind return conversion.

See `docs/GUI_UNIFICATION_PHASE_4_BND_COMPATIBILITY.md` for the symptom, root cause, repair, and affected workflows.

Install into the existing deployment directory as the normal application user:

```bash
bash scripts/install.sh "$HOME/GeoParametric3D"
```

The installer backs up the existing application before applying the release. Keep the current production folder and its environment; do not install a second copy.

# vNext Production Candidate — Validation Report

Date: 2026-12-28
Package version: `vNext-2026.12.28.1`

## Provenance / archive comparison

- Recorded original source archive: `GeoParametric3D-clean.zip`.
- Recorded SHA-256: `b5763589d45a6834d2ffd550fe68e51d89037a2ef8860b1fd5f4fde8817687d8` (matches the materialized source archive).
- Original baseline paths: 126.
- vNext source paths: 176.
- Baseline paths missing from vNext: 0.
- Additional paths in vNext: 50.
- Existing paths with updated content: 16.
- The Phase 10 archive includes the component-library integration and the prior GUI/assembly/electrical work. The public TruckCad repository README describes the same unified v19 product architecture; this package does not claim an exact Git commit SHA for the supplied source snapshot.

## Checks completed in the build environment

| Check | Result | Evidence |
|---|---|---|
| `scripts/verify_distribution.py` | PASS | Distribution structure, starter archive, TruckCAD, electrical, PCB/breadboard, assembly and CAD feature wiring checks |
| Python regression suite | PASS | 87 tests, `Ran 87 tests`, `OK` |
| JavaScript syntax | PASS | `node --check` on every first-level `src/client/js/*.js` file |
| Frontend workbench smoke | PASS | Breadboard counter/LCD, 74HC08 LED truth table, Gerber import/export, Excellon, DRC guard and ZIP bundle |
| Additional frontend scripts | PASS | All 12 `scripts/test_*.mjs` checks exit 0, including assembly/startup/recorder, joints, clipboard, selection, sketch lifecycle, feature workflows and unit preferences |
| CadQuery/OCP geometry tests | PASS | Included within the 87 Python tests; environment had CadQuery 2.8.0 / OCP available |

## Checks not completed here

- Quart application import and route-registration check: BLOCKED because Quart is not installed in this build container. The target VM's existing `~/Jay/bin/python` must run `scripts/check_runtime.sh` during staging.
- Browser startup / end-to-end interactive test: NOT PASSED / NOT CLAIMED. The currently deployed app was still freezing after the recent startup-call reduction. vNext must be staged and browser-tested before production activation.
- Full isolated `.venv` worker installer test: NOT RUN in this offline build container. The target VM installer pins CadQuery 2.8.0 and Trimesh 5.2.6 in the worker environment and runs the worker check.

## Release decision

**Build artifact complete; deployment remains gated.** Source-level tests are green, but do not describe this candidate as production-validated until the target VM's Quart import, isolated worker check and browser startup/critical workflows pass. The staging installer intentionally leaves the live app, systemd unit and Nginx configuration unchanged.

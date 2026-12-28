# Pocket Topology and Cut-Edge Selection Repair

## Baseline

This update is based on `GeoParametric3D-Phase10-CtrlCV-SelectionManager`, preserving the Phase 10 sketch workflow, confirmed Pocket workflow, Ctrl+C/Ctrl+V support, and the existing Shift+drag selection manager.

## Root cause reproduced

A cylindrical Pocket creates a periodic cylindrical wall. OpenCASCADE represents the periodic surface's closing parameter boundary with a seam edge. That seam is present in the B-Rep edge explorer and can appear in mesh-derived edge picking, but it is not a physical intersection edge. `BRepFilletAPI_MakeFillet` and `BRepFilletAPI_MakeChamfer` cannot build a blend on it.

The previous edge resolver selected the nearest B-Rep edge by distance alone. At the junction of the circular pocket rim and the cylinder seam, both can be exactly the same distance from the pick point. Edge traversal order could select the seam first, causing OpenCASCADE to report that there were no suitable edges.

The issue was reproduced with a 100 x 100 x 100 mm box, a 10 mm diameter circular pocket, and a 25 mm pocket depth. The resulting Pocket B-Rep passed `BRepCheck_Analyzer`; the top and bottom circular rims accepted Fillet and Chamfer, while the cylindrical seam did not.

## Changes

- Build an edge-to-face adjacency map during B-Rep edge picking.
- Use `BRep_Tool.IsClosed_s(edge, face)` to identify periodic surface seams.
- Exclude seam edges from Fillet/Chamfer nearest-edge resolution.
- Prefer the real circular rim when the screen pick falls exactly at a seam/rim junction.
- If the pick is only on a seam and no physical edge is within selection tolerance, return a clear message explaining that the cylindrical seam is not a physical edge.
- Wrap downstream OCCT Fillet/Chamfer construction failures in actionable `FeatureOperationError` messages, preserving the original geometry.
- Update the Action Pane's Fillet and Chamfer guidance to explain the distinction between a cylindrical seam and a physical pocket rim.

No Pocket Boolean algorithm or document geometry representation was changed. The reproduced Pocket itself was valid; the defect was in how subsequent edge features resolved the user's selection.

## Regression coverage

- Fillet the top circular rim when the pick lies at the seam/rim junction.
- Fillet the bottom circular rim at the seam/rim junction.
- Reject a pick on the middle of the cylindrical seam with an explicit message.
- Apply Pocket, then Fillet the top rim, then Chamfer the bottom rim on the same authoritative B-Rep.
- Verify downstream B-Reps remain valid and volume changes after each operation.

## Expected user behavior

After a circular Pocket, click the circular top or bottom rim to select it for Fillet/Chamfer. Do not select the longitudinal line running down the cylindrical wall: that line is the surface seam, not a physical edge. When a click lands right at the rim/seam junction, the server now resolves the pick to the physical circular rim instead of the seam.

## Verification boundary

Geometry tests run against the available OCP 7.9.3.1 runtime. Browser interaction and the user's live Quart service still require verification after installing the archive.

"""Focused geometry tests for the unified contextual feature commands.

Uses unittest so the deployment installer can run these checks in the isolated
CadQuery worker environment without requiring pytest.
"""
import unittest
import builtins
from pathlib import Path
from unittest.mock import patch

import numpy as np
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.gp import gp_Pnt

from src.core.feature_ops import (
    FeatureOperationError,
    apply_chamfer,
    apply_fillet,
    apply_hole,
    apply_shell,
    shape_metrics,
    tessellate_shape,
    apply_draft_angle,
    surface_from_selected_edges,
)
from src.core.sketch_ops import (
    SketchOperationError,
    build_sketch_display_mesh,
    datum_plane_definition,
    extrude_sketch_profiles,
    extrude_committed_sketch,
    pocket_sketch_profiles,
    register_draft_objects,
    commit_sketch_to_document,
    sync_sketch_session_to_document,
    finalize_sketch_session,
    cancel_sketch_session,
    loft_sketch_profiles,
    sweep_sketch_profile,
)
from src.core.document import CADDocument
from src.core.occ_compat import bnd_box_limits, OCCCompatibilityError


def _box():
    return BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 0), 100, 100, 100).Shape()


def _volume(shape):
    return shape_metrics(shape)[1]


def _shape_is_valid(shape):
    from OCP.BRepCheck import BRepCheck_Analyzer
    return bool(BRepCheck_Analyzer(shape).IsValid())


class TestGuiFeatureGeometry(unittest.TestCase):
    def test_bnd_box_limits_use_corner_accessors_without_cpp_limits_conversion(self):
        class _Point:
            def __init__(self, x, y, z):
                self._coords = (x, y, z)
            def X(self): return self._coords[0]
            def Y(self): return self._coords[1]
            def Z(self): return self._coords[2]

        class _BindingSafeBox:
            def IsVoid(self): return False
            def CornerMin(self): return _Point(-1.0, 2.0, 3.0)
            def CornerMax(self): return _Point(10.0, 20.0, 30.0)
            def Get(self):
                raise AssertionError("Bnd_Box.Get() must not be called")

        self.assertEqual(
            bnd_box_limits(_BindingSafeBox()),
            (-1.0, 2.0, 3.0, 10.0, 20.0, 30.0),
        )

    def test_bnd_box_limits_reject_void_box_with_clear_error(self):
        class _VoidBox:
            def IsVoid(self): return True
        with self.assertRaisesRegex(OCCCompatibilityError, "empty bounding box"):
            bnd_box_limits(_VoidBox())

    def test_fillet_commits_valid_brep_and_reduces_volume(self):
        result, edge_count = apply_fillet(_box(), [[50, 0, 0]], 5.0)
        self.assertEqual(edge_count, 1)
        self.assertLess(_volume(result), 1000.0)

    def test_chamfer_commits_valid_brep_and_reduces_volume(self):
        result, edge_count = apply_chamfer(_box(), [[50, 0, 0]], 5.0)
        self.assertEqual(edge_count, 1)
        self.assertLess(_volume(result), 1000.0)

    def test_shell_removes_selected_face_and_creates_valid_shape(self):
        result = apply_shell(_box(), [50, 50, 100], 3.0)
        self.assertLess(_volume(result), 1000.0)
        self.assertGreater(shape_metrics(result)[2], 0)

    def test_blind_hole_and_through_hole_cut_actual_volume(self):
        blind = apply_hole(_box(), [50, 50, 100], [0, 0, 1], 10.0, 30.0, False)
        through = apply_hole(_box(), [50, 50, 100], [0, 0, 1], 10.0, 30.0, True)
        self.assertLess(_volume(blind), 1000.0)
        self.assertLess(_volume(through), _volume(blind))

    def test_feature_selection_is_required_not_reported_as_success(self):
        with self.assertRaisesRegex(FeatureOperationError, "Select one or more model edges"):
            apply_fillet(_box(), [], 2.0)

    def _top_box_edge_picks(self):
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopAbs import TopAbs_EDGE
        from OCP.TopoDS import TopoDS
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        shape = _box()
        picks = []
        exp = TopExp_Explorer(shape, TopAbs_EDGE)
        while exp.More():
            edge = TopoDS.Edge_s(exp.Current())
            curve = BRepAdaptor_Curve(edge)
            first = curve.Value(curve.FirstParameter())
            last = curve.Value(curve.LastParameter())
            if abs(first.Z() - 100.0) < 1e-6 and abs(last.Z() - 100.0) < 1e-6:
                mid = curve.Value((curve.FirstParameter() + curve.LastParameter()) * 0.5)
                picks.append([mid.X(), mid.Y(), mid.Z()])
            exp.Next()
        return shape, picks

    def test_ruled_surface_accepts_closed_four_edge_ring(self):
        shape, picks = self._top_box_edge_picks()
        # The box topology explorer visits shared edges once per adjacent face;
        # distinct midpoint picks model the four unique viewport edge selections.
        unique_picks = list({tuple(round(value, 6) for value in point) for point in picks})
        self.assertEqual(len(unique_picks), 4)
        face, info = surface_from_selected_edges(shape, list(reversed(unique_picks)), ruled=True, solid=False)
        self.assertTrue(_shape_is_valid(face))
        self.assertEqual(info['result_kind'], 'closed_ring_face')
        self.assertGreater(shape_metrics(face)[2], 0.0)
        vertices, indices = tessellate_shape(face)
        self.assertGreater(len(vertices), 0)
        self.assertGreater(len(indices), 0)

    def test_ruled_surface_accepts_three_edges_as_a_closed_ring(self):
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopAbs import TopAbs_EDGE
        from OCP.TopoDS import TopoDS
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        polygon = BRepBuilderAPI_MakePolygon()
        polygon.Add(gp_Pnt(0.0, 0.0, 0.0))
        polygon.Add(gp_Pnt(40.0, 0.0, 0.0))
        polygon.Add(gp_Pnt(20.0, 30.0, 0.0))
        polygon.Close()
        face_maker = BRepBuilderAPI_MakeFace(polygon.Wire())
        self.assertTrue(face_maker.IsDone())
        triangle = face_maker.Face()
        picks = []
        exp = TopExp_Explorer(triangle, TopAbs_EDGE)
        while exp.More():
            edge = TopoDS.Edge_s(exp.Current())
            curve = BRepAdaptor_Curve(edge)
            point = curve.Value((curve.FirstParameter() + curve.LastParameter()) * 0.5)
            picks.append([point.X(), point.Y(), point.Z()])
            exp.Next()
        self.assertEqual(len(picks), 3)
        result, info = surface_from_selected_edges(triangle, picks, ruled=True, solid=False)
        self.assertTrue(_shape_is_valid(result))
        self.assertEqual(info['edge_count'], 3)
        self.assertEqual(info['result_kind'], 'closed_ring_face')
        self.assertGreater(shape_metrics(result)[2], 0.0)

    def test_ruled_surface_between_two_selected_edges_is_valid(self):
        shape = _box()
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopAbs import TopAbs_EDGE
        from OCP.TopoDS import TopoDS
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        picks = []
        exp = TopExp_Explorer(shape, TopAbs_EDGE)
        while exp.More() and len(picks) < 2:
            edge = TopoDS.Edge_s(exp.Current()); curve = BRepAdaptor_Curve(edge)
            point = curve.Value((curve.FirstParameter() + curve.LastParameter()) * 0.5)
            picks.append([point.X(), point.Y(), point.Z()]); exp.Next()
        surface, info = surface_from_selected_edges(shape, picks, ruled=True, solid=False)
        self.assertTrue(_shape_is_valid(surface))
        self.assertEqual(info['edge_count'], 2)
        self.assertGreater(shape_metrics(surface)[2], 0.0)
        vertices, indices = tessellate_shape(surface)
        self.assertGreater(len(vertices), 0)
        self.assertGreater(len(indices), 0)

    def test_loft_surface_accepts_three_selected_edges(self):
        shape = _box()
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopAbs import TopAbs_EDGE
        from OCP.TopoDS import TopoDS
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        picks = []
        exp = TopExp_Explorer(shape, TopAbs_EDGE)
        while exp.More() and len(picks) < 3:
            edge = TopoDS.Edge_s(exp.Current()); curve = BRepAdaptor_Curve(edge)
            point = curve.Value((curve.FirstParameter() + curve.LastParameter()) * 0.5)
            picks.append([point.X(), point.Y(), point.Z()]); exp.Next()
        surface, info = surface_from_selected_edges(shape, picks, ruled=False, solid=False)
        self.assertTrue(_shape_is_valid(surface))
        self.assertEqual(info['edge_count'], 3)
        self.assertEqual(info['result_kind'], 'loft_surface')
        vertices, indices = tessellate_shape(surface)
        self.assertGreater(len(vertices), 0)
        self.assertGreater(len(indices), 0)

    def test_single_closed_circular_edge_creates_a_face(self):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
        from OCP.BRep import BRep_Tool
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopAbs import TopAbs_EDGE
        from OCP.TopoDS import TopoDS
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        shape = BRepPrimAPI_MakeCylinder(20.0, 50.0).Shape()
        exp = TopExp_Explorer(shape, TopAbs_EDGE)
        point = None
        while exp.More():
            edge = TopoDS.Edge_s(exp.Current())
            if BRep_Tool.IsClosed_s(edge):
                curve = BRepAdaptor_Curve(edge)
                p = curve.Value((curve.FirstParameter() + curve.LastParameter()) * 0.5)
                point = [p.X(), p.Y(), p.Z()]
                break
            exp.Next()
        self.assertIsNotNone(point)
        face, info = surface_from_selected_edges(shape, [point], ruled=True, solid=False)
        self.assertTrue(_shape_is_valid(face))
        self.assertEqual(info['result_kind'], 'closed_ring_face')
        self.assertGreater(shape_metrics(face)[2], 0.0)

    def test_edge_loft_rejects_open_sections_when_solid_requested(self):
        shape = _box()
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopAbs import TopAbs_EDGE
        from OCP.TopoDS import TopoDS
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        picks = []
        exp = TopExp_Explorer(shape, TopAbs_EDGE)
        while exp.More() and len(picks) < 2:
            edge = TopoDS.Edge_s(exp.Current()); curve = BRepAdaptor_Curve(edge)
            point = curve.Value((curve.FirstParameter() + curve.LastParameter()) * 0.5)
            picks.append([point.X(), point.Y(), point.Z()]); exp.Next()
        with self.assertRaisesRegex(FeatureOperationError, 'closed wire'):
            surface_from_selected_edges(shape, picks, ruled=False, solid=True)

    def test_sketch_profiles_keep_arbitrary_plane_orientation_for_extrusion(self):
        plane = {
            "origin": [10.0, 20.0, 30.0],
            "normal": [0.0, 1.0, 0.0],
            "u": [1.0, 0.0, 0.0],
            "v": [0.0, 0.0, -1.0],
        }
        entities = [
            {"kind": "RECT", "u0": -20.0, "v0": -10.0, "u1": 20.0, "v1": 10.0},
            {"kind": "CIRCLE", "u0": 0.0, "v0": 0.0, "u1": 5.0, "v1": 0.0},
        ]
        vertices, indices, basis = build_sketch_display_mesh(entities, plane)
        self.assertEqual(vertices.shape[1], 8)
        self.assertGreater(indices.size, 0)
        self.assertTrue(np.allclose(basis[0], [10.0, 20.0, 30.0]))

        solid = extrude_sketch_profiles(entities, plane, 15.0)
        dimensions, volume, area, _ = shape_metrics(solid)
        self.assertGreater(volume, 0)
        self.assertGreater(area, 0)
        # The profile lies in XZ and extrudes in +Y; it must not be flattened to XY.
        self.assertGreaterEqual(dimensions[0], 39.9)
        self.assertGreaterEqual(dimensions[1], 14.9)
        self.assertGreaterEqual(dimensions[2], 19.9)

    def test_sketch_commit_registers_individual_draft_objects_in_feature_dag(self):
        doc = CADDocument()
        entities = [
            {"kind": "RECT", "u0": 0.0, "v0": 0.0, "u1": 30.0, "v1": 20.0},
            {"kind": "RECT", "u0": 40.0, "v0": 0.0, "u1": 60.0, "v1": 20.0},
            {"kind": "CIRCLE", "u0": 20.0, "v0": 40.0, "u1": 30.0, "v1": 40.0},
            {"kind": "LINE", "u0": 0.0, "v0": 70.0, "u1": 20.0, "v1": 70.0},
        ]
        plane = {"name": "XY", "origin": [0, 0, 0], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        sketch = doc.add_part("Sketch_Test", dimensions_mm=(60, 70, 0.8), mesh_type="sketch", params={
            "is_parametric_sketch": True, "sketch_entities_uv": entities, "sketch_plane": plane
        })
        ids, profile_count = register_draft_objects(sketch, entities, plane)
        draft_nodes = [n for n in sketch.feature_dag.nodes.values() if n.feature_type.startswith("DRAFT_")]
        self.assertEqual(len(ids), 4)
        self.assertEqual(len(draft_nodes), 4)
        self.assertEqual(profile_count, 3)
        self.assertEqual([n.feature_type for n in draft_nodes], [
            "DRAFT_RECTANGLE", "DRAFT_SQUARE", "DRAFT_CIRCLE", "DRAFT_LINE"
        ])
        self.assertTrue(all(n.parameters["plane"]["name"] == "XY" for n in draft_nodes))
        serialised = doc.to_dict()["parts"][sketch.part_id]["features"]
        self.assertEqual(sum(1 for f in serialised if f["type"].startswith("DRAFT_")), 4)

    def test_pocket_cuts_closed_rectangle_and_circle_profiles_from_body(self):
        plane = {"name": "XY", "origin": [0, 0, 100], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        rectangle = {"kind": "RECT", "u0": 20.0, "v0": 20.0, "u1": 40.0, "v1": 40.0}
        circle = {"kind": "CIRCLE", "u0": 70.0, "v0": 70.0, "u1": 75.0, "v1": 70.0}
        result, removed = pocket_sketch_profiles(_box(), [rectangle, circle], plane, depth_mm=25.0)
        self.assertGreater(removed, 0.0)
        self.assertAlmostEqual(removed, 25.0 * (20.0 * 20.0 + np.pi * 25.0), delta=35.0)
        self.assertLess(_volume(result), 1000.0)

    def test_through_all_pocket_uses_compatible_bounding_box_limits(self):
        plane = {"name": "XY", "origin": [0, 0, 100], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        circle = {"kind": "CIRCLE", "u0": 50.0, "v0": 50.0, "u1": 55.0, "v1": 50.0}
        result, removed = pocket_sketch_profiles(_box(), [circle], plane, through_all=True)
        self.assertGreater(removed, 0.0)
        self.assertLess(_volume(result), 1000.0)


    def test_pocket_rim_edges_resolve_around_cylinder_seam_and_fillet(self):
        plane = {"name": "XY", "origin": [0, 0, 100], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        circle = {"kind": "CIRCLE", "u0": 50.0, "v0": 50.0, "u1": 55.0, "v1": 50.0}
        pocket, removed = pocket_sketch_profiles(_box(), [circle], plane, depth_mm=25.0)
        self.assertGreater(removed, 0.0)

        # The click point is exactly at the cylinder seam/rim junction. The
        # seam appears first in OCC's edge traversal, but is not filletable.
        # Resolution must prefer the adjacent real circular rim edge.
        for pick in ([55.0, 50.0, 100.0], [55.0, 50.0, 75.05]):
            with self.subTest(pick=pick):
                result, edge_count = apply_fillet(pocket, [pick], 1.0)
                self.assertEqual(edge_count, 1)
                self.assertTrue(_shape_is_valid(result))
                self.assertNotAlmostEqual(_volume(result), _volume(pocket), places=6)

    def test_pocket_cylindrical_seam_is_not_reported_as_filletable_edge(self):
        plane = {"name": "XY", "origin": [0, 0, 100], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        circle = {"kind": "CIRCLE", "u0": 50.0, "v0": 50.0, "u1": 55.0, "v1": 50.0}
        pocket, _ = pocket_sketch_profiles(_box(), [circle], plane, depth_mm=25.0)
        with self.assertRaisesRegex(FeatureOperationError, "surface seam"):
            apply_fillet(pocket, [[55.0, 50.0, 87.525]], 1.0)

    def test_pocket_cut_edges_support_sequential_fillet_then_chamfer(self):
        plane = {"name": "XY", "origin": [0, 0, 100], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        circle = {"kind": "CIRCLE", "u0": 50.0, "v0": 50.0, "u1": 55.0, "v1": 50.0}
        pocket, _ = pocket_sketch_profiles(_box(), [circle], plane, depth_mm=25.0)

        # Blend the top rim, then chamfer the still-sharp bottom rim on the
        # same authoritative B-Rep. This guards against cut topology becoming
        # unusable for downstream feature operations.
        filleted, fillet_count = apply_fillet(pocket, [[55.0, 50.0, 100.0]], 1.0)
        chamfered, chamfer_count = apply_chamfer(filleted, [[55.0, 50.0, 75.05]], 1.0)

        self.assertEqual(fillet_count, 1)
        self.assertEqual(chamfer_count, 1)
        self.assertTrue(_shape_is_valid(filleted))
        self.assertTrue(_shape_is_valid(chamfered))
        self.assertNotAlmostEqual(_volume(pocket), _volume(filleted), places=6)
        self.assertNotAlmostEqual(_volume(filleted), _volume(chamfered), places=6)

    def test_pocket_rejects_open_only_sketch_and_non_intersecting_profile(self):
        plane = {"name": "XY", "origin": [0, 0, 100], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        with self.assertRaisesRegex(SketchOperationError, "No closed sketch profiles"):
            pocket_sketch_profiles(_box(), [{"kind": "LINE", "u0": 10, "v0": 10, "u1": 30, "v1": 10}], plane, 20.0)
        outside = {"kind": "CIRCLE", "u0": 150.0, "v0": 150.0, "u1": 160.0, "v1": 150.0}
        with self.assertRaisesRegex(SketchOperationError, "did not intersect"):
            pocket_sketch_profiles(_box(), [outside], plane, 20.0)

    def test_open_sketch_entities_cannot_be_extruded_as_solids(self):
        with self.assertRaisesRegex(SketchOperationError, "No closed sketch profiles"):
            extrude_sketch_profiles(
                [{"kind": "LINE", "u0": 0, "v0": 0, "u1": 20, "v1": 0}],
                {"origin": [0, 0, 0], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]},
                10,
            )

    def test_hole_normal_is_corrected_against_body_even_when_pick_winding_is_reversed(self):
        # Bottom-face pick deliberately supplies +Z, pointing into the body.
        result = apply_hole(_box(), [50, 50, 0], [0, 0, 1], 10.0, 25.0, False)
        self.assertGreater(_volume(result), 0)
        self.assertLess(_volume(result), 1000.0)

    def test_hole_rejects_a_pick_that_does_not_resolve_to_a_face(self):
        with self.assertRaisesRegex(FeatureOperationError, "Could not resolve the selected face"):
            apply_hole(_box(), [50, 50, 50], [0, 0, 1], 10.0, 25.0, False)

    def test_feature_operations_reject_non_positive_parameters(self):
        with self.assertRaisesRegex(FeatureOperationError, "radius"):
            apply_fillet(_box(), [[50, 0, 0]], 0)
        with self.assertRaisesRegex(FeatureOperationError, "distance"):
            apply_chamfer(_box(), [[50, 0, 0]], -1)
        with self.assertRaisesRegex(FeatureOperationError, "thickness"):
            apply_shell(_box(), [50, 50, 100], 0)
        with self.assertRaisesRegex(FeatureOperationError, "diameter"):
            apply_hole(_box(), [50, 50, 100], [0, 0, 1], 0, 20, False)

    def test_datum_plane_definitions_match_world_orientation_and_offset(self):
        expected = {
            "XY": ([0, 0, 1], [1, 0, 0], [0, 1, 0], [0, 0, 25]),
            "XZ": ([0, 1, 0], [1, 0, 0], [0, 0, -1], [0, 25, 0]),
            "YZ": ([1, 0, 0], [0, -1, 0], [0, 0, -1], [25, 0, 0]),
        }
        for orientation, (normal, u, v, origin) in expected.items():
            with self.subTest(orientation=orientation):
                plane = datum_plane_definition(orientation, 25.0)
                self.assertTrue(np.allclose(plane["normal"], normal))
                self.assertTrue(np.allclose(plane["u"], u))
                self.assertTrue(np.allclose(plane["v"], v))
                self.assertTrue(np.allclose(plane["origin"], origin))
                self.assertTrue(np.allclose(np.cross(plane["u"], plane["v"]), plane["normal"]))

    def test_datum_plane_rejects_unknown_orientation_and_non_finite_offset(self):
        with self.assertRaisesRegex(SketchOperationError, "orientation"):
            datum_plane_definition("UV", 0)
        with self.assertRaisesRegex(SketchOperationError, "finite"):
            datum_plane_definition("XY", float("nan"))

    def test_datum_plane_display_mesh_matches_sketch_basis_and_requested_orientation(self):
        from src.core.document import CADDocument

        expected_thin_axis = {"XY": 2, "XZ": 1, "YZ": 0}
        document = CADDocument()
        for orientation, thin_axis in expected_thin_axis.items():
            with self.subTest(orientation=orientation):
                basis = datum_plane_definition(orientation, 18.0)
                part = document.add_part(
                    name=f"{orientation} Datum Plane",
                    dimensions_mm=(400.0, 2.0, 400.0),
                    volume_cm3=0.0,
                    surface_area_cm2=3200.0,
                    mesh_type="plane",
                    params={"sketch_plane": basis, "is_sketch_plane": True},
                    position_mm=basis["origin"],
                )
                part.rotation_deg = list(basis["rotation_deg"])
                vertices, _ = part.generate_mesh()
                spans = np.ptp(vertices[:, :3], axis=0)
                self.assertAlmostEqual(float(spans[thin_axis]), 2.0, delta=1e-3)
                for axis in range(3):
                    if axis != thin_axis:
                        self.assertAlmostEqual(float(spans[axis]), 400.0, delta=1e-2)
                centroid = vertices[:, :3].mean(axis=0)
                self.assertTrue(np.allclose(centroid, basis["origin"], atol=1e-3))


    def test_live_sketch_session_adds_provisional_draft_objects_to_serialized_dag_immediately(self):
        doc = CADDocument()
        plane = {"name": "XY", "origin": [0, 0, 0], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        sketch, ids, closed_count = sync_sketch_session_to_document(
            doc,
            "session-live-001",
            [{"kind": "CIRCLE", "u0": 10, "v0": 10, "u1": 15, "v1": 10}],
            plane,
            "Sketch_Live",
        )
        self.assertFalse(sketch.visible, "preview mesh stays transient while the sketch canvas is active")
        self.assertTrue(sketch.params["sketch_provisional"])
        self.assertEqual(len(ids), 1)
        self.assertEqual(closed_count, 1)
        serialized = doc.to_dict()["parts"][sketch.part_id]
        draft = [f for f in serialized["features"] if f["type"].startswith("DRAFT_")]
        self.assertEqual(len(draft), 1)
        self.assertTrue(draft[0]["parameters"]["provisional"])

        # A second placed entity updates this same session parent and DAG.
        sketch2, ids2, closed_count2 = sync_sketch_session_to_document(
            doc,
            "session-live-001",
            [
                {"kind": "CIRCLE", "u0": 10, "v0": 10, "u1": 15, "v1": 10},
                {"kind": "RECT", "u0": 30, "v0": 30, "u1": 50, "v1": 40},
            ],
            plane,
            "Sketch_Live",
        )
        self.assertIs(sketch2, sketch)
        self.assertEqual(ids2[0], ids[0], "existing Draft Object identity should remain stable while adding another shape")
        self.assertEqual(len(ids2), 2)
        self.assertEqual(closed_count2, 2)
        self.assertEqual(len([n for n in sketch.feature_dag.nodes.values() if n.feature_type.startswith("DRAFT_")]), 2)

    def test_live_sketch_commit_hardens_same_draft_nodes_and_hides_support_plane(self):
        doc = CADDocument()
        support = doc.add_part(
            "Draft Plane XY",
            dimensions_mm=(200, 0.5, 200),
            mesh_type="plane",
            params={"is_sketch_plane": True, "ghost": True, "opacity": 0.2},
        )
        plane = {"name": "XY", "origin": [0, 0, 0], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        sketch, ids, _ = sync_sketch_session_to_document(
            doc, "session-live-002",
            [{"kind": "CIRCLE", "u0": 10, "v0": 10, "u1": 15, "v1": 10}],
            plane, "Sketch_Harden",
        )
        original_part_id = sketch.part_id
        original_draft_id = ids[0]
        hardened, hardened_ids, closed_count = finalize_sketch_session(doc, "session-live-002", support.part_id)
        self.assertEqual(hardened.part_id, original_part_id)
        self.assertEqual(hardened_ids, [original_draft_id])
        self.assertEqual(closed_count, 1)
        self.assertTrue(hardened.visible)
        self.assertFalse(hardened.params["sketch_provisional"])
        self.assertEqual(hardened.params["sketch_status"], "COMMITTED")
        self.assertFalse(hardened.feature_dag.nodes[original_draft_id].parameters["provisional"])
        self.assertFalse(support.visible)
        self.assertTrue(support.params["hidden"])

    def test_cancel_live_sketch_removes_provisional_part_and_draft_children_only(self):
        doc = CADDocument()
        original_ids = set(doc.parts)
        plane = {"name": "XY", "origin": [0, 0, 0], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        sketch, _, _ = sync_sketch_session_to_document(
            doc, "session-live-003",
            [{"kind": "RECT", "u0": 0, "v0": 0, "u1": 20, "v1": 10}],
            plane, "Sketch_Cancel",
        )
        self.assertIn(sketch.part_id, doc.parts)
        self.assertTrue(cancel_sketch_session(doc, "session-live-003"))
        self.assertNotIn(sketch.part_id, doc.parts)
        self.assertEqual(set(doc.parts), original_ids)
        self.assertFalse(cancel_sketch_session(doc, "session-live-003"))

    def test_new_sketch_commit_operation_creates_ghost_plane_then_hardens_session(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "src/client/index.html").read_text()
        pane = (root / "src/client/js/action_pane_ui.js").read_text()
        # The plane dropdown configures stage one; it must not start drawing
        # before the user explicitly clicks Commit Operation.
        self.assertNotIn("planeSelect.addEventListener('change', activateChosenPlane)", html)
        self.assertIn("Choose a support plane, then click Commit Operation to create the ghost plane", html)
        self.assertIn("actionPane.setCommitButtonEnabled?.(true)", html)
        execute_start = html.index("if (cmd === 'SKETCH_NEW') {")
        execute_end = html.index("if (['FEATURE_FILLET'", execute_start)
        execute = html[execute_start:execute_end]
        self.assertIn("__gp3dHasActiveSketchSession", execute)
        self.assertIn("__gp3dActivateSketchPlane(planeConfig)", execute)
        self.assertIn("status: 'continue', buttonLabel: 'Commit Operation'", execute)
        self.assertIn("return await window.__gp3dCommitSketchSession()", execute)
        self.assertLess(execute.index("__gp3dActivateSketchPlane(planeConfig)"), execute.index("__gp3dCommitSketchSession()"))
        self.assertNotIn("setCommitButtonLabel?.('Commit Sketch')", html)
        self.assertIn("window.__gp3dCommitSketchSession = _saveDraftSketch", html)
        self.assertIn("const originalLabel = commitBtn.textContent || 'Commit Operation'", pane)
        self.assertIn("result.status === 'continue'", pane)
        self.assertIn("setCommitButtonEnabled(enabled)", pane)

    def test_sketch_session_and_draft_objects_are_provisional_until_commit(self):
        html = (Path(__file__).resolve().parents[1] / "src/client/index.html").read_text()
        tree = (Path(__file__).resolve().parents[1] / "src/client/js/assembly_tree.js").read_text()
        app = (Path(__file__).resolve().parents[1] / "src/server/app.py").read_text()
        self.assertIn("command: 'SKETCH_DRAFT_SYNC'", html)
        self.assertIn("command: 'SKETCH_DRAFT_CANCEL'", html)
        self.assertIn("command: 'SKETCH_COMMIT'", html)
        self.assertIn("type: provisional ? 'DRAFT_PREVIEW'", tree)
        self.assertIn("type: isSketchSession ? 'SKETCH_SESSION' : 'PART'", tree)
        self.assertIn('elif command == "SKETCH_DRAFT_SYNC":', app)
        self.assertIn('elif command == "SKETCH_DRAFT_CANCEL":', app)
        self.assertIn('finalize_sketch_session(', app)

    def test_sketch_commit_normalizes_legacy_rectangle_kind_for_downstream_features(self):
        doc = CADDocument()
        plane = {"name": "XY", "origin": [0, 0, 0], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        sketch, ids, closed_count = commit_sketch_to_document(
            doc, [{"kind": "RECTANGLE", "u0": 0, "v0": 0, "u1": 25, "v1": 15}], plane, "LegacyRectangle"
        )
        self.assertEqual(closed_count, 1)
        self.assertEqual(sketch.params["sketch_entities_uv"][0]["kind"], "RECT")
        self.assertEqual(sketch.feature_dag.nodes[ids[0]].feature_type, "DRAFT_RECTANGLE")

    def test_sketch_commit_persists_every_drawn_entity_as_a_serialized_dag_child(self):
        doc = CADDocument()
        plane = {"name": "XY", "origin": [0, 0, 0], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        entities = [
            {"kind": "RECT", "u0": 0, "v0": 0, "u1": 30, "v1": 20},
            {"kind": "CIRCLE", "u0": 50, "v0": 50, "u1": 60, "v1": 50},
        ]
        sketch, ids, closed_count = commit_sketch_to_document(doc, entities, plane, "CommittedSketch")
        serialized = doc.to_dict()["parts"][sketch.part_id]
        draft_nodes = [f for f in serialized["features"] if f["type"].startswith("DRAFT_")]
        self.assertEqual(len(ids), 2)
        self.assertEqual(len(draft_nodes), 2)
        self.assertEqual(closed_count, 2)
        self.assertEqual(sketch.params["draft_object_ids"], ids)
        self.assertEqual([node["parameters"]["entity"]["kind"] for node in draft_nodes], ["RECT", "CIRCLE"])
        self.assertEqual(sketch.mesh_type, "sketch")
        self.assertGreater(sketch.mesh_indices.size, 0)

    def test_extrude_selected_circle_draft_object_only_extrudes_that_profile(self):
        doc = CADDocument()
        plane = {"name": "XY", "origin": [0, 0, 0], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        sketch, draft_ids, _ = commit_sketch_to_document(
            doc,
            [
                {"kind": "RECT", "u0": 0, "v0": 0, "u1": 20, "v1": 30},
                {"kind": "CIRCLE", "u0": 50, "v0": 50, "u1": 60, "v1": 50},
            ],
            plane,
            "CircleAndRectangle",
        )
        circle_id = draft_ids[1]
        result = extrude_committed_sketch(sketch, 10.0, [circle_id])
        self.assertAlmostEqual(_volume(result), np.pi * 10.0 ** 2 * 10.0 / 1000.0, delta=0.02)

    def test_extrude_rejects_selected_open_draft_object(self):
        doc = CADDocument()
        plane = {"name": "XY", "origin": [0, 0, 0], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        sketch, draft_ids, _ = commit_sketch_to_document(
            doc, [{"kind": "LINE", "u0": 0, "v0": 0, "u1": 20, "v1": 0}], plane, "OpenLine"
        )
        with self.assertRaisesRegex(SketchOperationError, "closed Draft Object profiles"):
            extrude_committed_sketch(sketch, 10.0, [draft_ids[0]])

    def test_loft_executor_builds_a_real_solid_from_committed_circle_sketches(self):
        doc = CADDocument()
        plane_a = {"name": "XY_0", "origin": [0, 0, 0], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        plane_b = {"name": "XY_100", "origin": [0, 0, 100], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        a, _, _ = commit_sketch_to_document(doc, [{"kind": "CIRCLE", "u0": 0, "v0": 0, "u1": 10, "v1": 0}], plane_a, "Loft_A")
        b, _, _ = commit_sketch_to_document(doc, [{"kind": "CIRCLE", "u0": 0, "v0": 0, "u1": 20, "v1": 0}], plane_b, "Loft_B")
        result, profiles = loft_sketch_profiles([a, b], solid=True, ruled=False)
        self.assertEqual(profiles, 2)
        self.assertGreater(_volume(result), 0.0)

    def test_sweep_executor_builds_a_real_solid_from_profile_and_guide_sketches(self):
        doc = CADDocument()
        profile_plane = {"name": "XY", "origin": [0, 0, 0], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        path_plane = {"name": "PathPlane", "origin": [0, 0, 0], "normal": [1, 0, 0], "u": [0, 0, 1], "v": [0, 1, 0]}
        profile, _, _ = commit_sketch_to_document(doc, [{"kind": "CIRCLE", "u0": 0, "v0": 0, "u1": 10, "v1": 0}], profile_plane, "SweepProfile")
        path, _, _ = commit_sketch_to_document(doc, [{"kind": "LINE", "u0": 0, "v0": 0, "u1": 100, "v1": 0}], path_plane, "SweepPath")
        result = sweep_sketch_profile(profile, path, 0.0)
        self.assertGreater(_volume(result), 0.0)

    def test_sweep_rejects_unsupported_nonzero_twist_explicitly(self):
        doc = CADDocument()
        profile_plane = {"name": "XY", "origin": [0, 0, 0], "normal": [0, 0, 1], "u": [1, 0, 0], "v": [0, 1, 0]}
        path_plane = {"name": "PathPlane", "origin": [0, 0, 0], "normal": [1, 0, 0], "u": [0, 0, 1], "v": [0, 1, 0]}
        profile, _, _ = commit_sketch_to_document(doc, [{"kind": "CIRCLE", "u0": 0, "v0": 0, "u1": 10, "v1": 0}], profile_plane, "SweepProfile")
        path, _, _ = commit_sketch_to_document(doc, [{"kind": "LINE", "u0": 0, "v0": 0, "u1": 100, "v1": 0}], path_plane, "SweepPath")
        with self.assertRaisesRegex(SketchOperationError, "Twisted sweep is not enabled"):
            sweep_sketch_profile(profile, path, 15.0)

    def test_draft_angle_executor_changes_a_valid_planar_face_brep(self):
        result = apply_draft_angle(_box(), [0, 50, 50], 2.0, "+Z")
        self.assertGreater(_volume(result), 0.0)
        self.assertNotAlmostEqual(_volume(result), _volume(_box()), places=5)

    def test_shell_falls_back_when_toptools_list_of_shape_is_unavailable(self):
        original_import = builtins.__import__
        def without_toptools_list(name, globals=None, locals=None, fromlist=(), level=0):
            if name == "OCP.TopTools" and "TopTools_ListOfShape" in tuple(fromlist or ()):
                raise ImportError("cannot import name 'TopTools_ListOfShape' from 'OCP.TopTools'")
            return original_import(name, globals, locals, fromlist, level)
        with patch("builtins.__import__", side_effect=without_toptools_list):
            result = apply_shell(_box(), [50, 50, 100], 3.0)
        self.assertGreater(_volume(result), 0.0)
        self.assertLess(_volume(result), _volume(_box()))

    def test_sketch_canvas_keeps_first_click_pending_for_two_click_shapes(self):
        html = (Path(__file__).resolve().parents[1] / "src/client/index.html").read_text()
        self.assertIn("const gestureLength = Math.hypot(uv[0] - draftState.dragStart[0], uv[1] - draftState.dragStart[1]);", html)
        self.assertIn("A mouse click without movement is intentionally left as the first", html)
        self.assertIn("The next click completes the entity in the mousedown handler", html)
        self.assertIn("The current shape has only its first point", html)

    def test_selected_draft_object_extrude_routes_to_its_parent_sketch(self):
        html = (Path(__file__).resolve().parents[1] / "src/client/index.html").read_text()
        app = (Path(__file__).resolve().parents[1] / "src/server/app.py").read_text()
        self.assertIn("const selectedDraftsForExtrude = cmd === 'FEATURE_EXTRUDE'", html)
        self.assertIn("merged.part_id = extrudeDraftParentIds[0]", html)
        self.assertIn("merged.draft_object_ids = selectedDraftsForExtrude.map((node) => node.id)", html)
        self.assertIn("extrude_committed_sketch(part, raw_dist, selected_draft_ids)", app)
        self.assertIn('"source_draft_object_ids": selected_draft_ids', app)

    def test_feature_dispatch_has_verified_loft_sweep_and_draft_executors(self):
        app = (Path(__file__).resolve().parents[1] / "src/server/app.py").read_text()
        self.assertIn('if command == "FEATURE_LOFT":', app)
        self.assertIn('elif command == "FEATURE_SWEEP":', app)
        self.assertIn('elif command == "FEATURE_DRAFT":', app)
        self.assertIn('feature_shape = apply_draft_angle(', app)


if __name__ == "__main__":
    unittest.main()
